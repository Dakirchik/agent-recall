"""Device exchange inside the product's regular terminal UI."""
import argparse
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from . import cloud, relay
from .i18n import T
from .tui import Item, select, ask_text, view, DIM, YELLOW, RED, GREEN

CONFIG = Path.home()/".dakir-relay"/"agent-recall.json"


def choose(t, title, choices, lines=()):
    result = select(t, [Item(key, text) for key,text in choices], title=title,
                    details=lambda _:list(lines), right_enters=True)
    return None if result.back or not result.keys else result.keys[0]


def show(t, title, lines):
    view(t, list(lines), title=title)


def ask_path(t, label):
    path = ask_text(t, label, title=T("Choose a folder","Выберите папку"))
    if not path or not path.strip():
        return None
    p=Path(path.strip().strip('"')).expanduser()
    if not p.is_dir():
        raise ValueError(T("Folder not found","Папка не найдена")+" · "+str(p))
    return str(p.resolve())


def folders(config):
    return [p for p in [config.get("root"),*config.get("extra",[])] if p]


def setup(t, config):
    while True:
        paths=folders(config)
        choices=[("add",T("Add a drive or folder","Добавить диск или папку"))]
        disk=Path.home()/"Yandex.Disk"
        if disk.is_dir() and str(disk) not in paths:
            choices.insert(0,("yandex",T("Use Yandex Disk","Подключить Яндекс Диск")))
        if config.get("kind")!="2":
            choices.append(("git",T("Use a private Git clone","Подключить приватный Git-репозиторий")))
        for i,path in enumerate(paths):
            choices.append((str(i),T("Disconnect","Отключить")+" · "+path))
        key=choose(t,T("Storage folders","Папки для обмена"),choices,
                   [(T("Disconnecting keeps all files.","При отключении все файлы сохранятся."),DIM)])
        if not key:
            return
        if key.isdigit():
            if choose(t,paths[int(key)],[("no",T("Cancel","Отмена")),("yes",T("Disconnect folder","Отключить папку"))])!="yes":
                continue
            paths.pop(int(key))
            if key=="0":
                config["kind"]="1"
        else:
            path=str(disk) if key=="yandex" else ask_path(t,T("Local folder path","Путь к папке на этом ПК"))
            if not path or path in paths:
                continue
            if key=="git":
                if not (Path(path)/".git").exists():
                    raise ValueError(T("Select a dedicated Git clone","Выберите отдельную папку с локальной копией Git"))
                paths.insert(0,path)
                config["kind"]="2"
            else:
                paths.append(path)
        config.update(root=(paths or [""])[0],extra=paths[1:])
        relay.atomic(CONFIG,json.dumps(config,ensure_ascii=False,indent=2).encode())
        return


def storage_args(config):
    paths=folders(config)
    args=["--channel",config.get("channel","main"),"--state",str(CONFIG.parent)]
    if paths:
        args.extend(["--git" if config.get("kind")=="2" else "--store",paths[0]])
        for p in paths[1:]:
            args.extend(["--mirror",p])
    return args


def execute(context, args):
    parser=argparse.ArgumentParser()
    cloud.register(parser.add_subparsers())
    a=parser.parse_args(["cloud",*args])
    buf=io.StringIO()
    with redirect_stdout(buf),redirect_stderr(buf):
        code=cloud.command(context,a)
    return code, [("".join(c for c in line if c.isprintable()),"") for line in buf.getvalue().splitlines()]


def exchange(t, context, args, warning):
    code,lines=execute(context,args)
    show(t,T("Preview","Пробный запуск"),lines or [(T("No changes","Нет изменений"),DIM)])
    if code not in (0,1):
        return
    key=choose(t,T("Apply these changes?","Применить изменения?"),
               [("no",T("Cancel","Отмена")),("yes",T("Apply","Применить"))],
               [(warning,YELLOW)]+[(s,"") for s in args if Path(s).is_absolute()])
    if key=="yes":
        code,lines=execute(context,args+["--apply"])
        show(t,{0:T("Done","Готово"),1:T("Conflicts","Есть конфликты")}.get(code,T("Error","Ошибка")),lines)


def screen(t, context):
    cfg=json.loads(CONFIG.read_bytes()) if CONFIG.exists() else {}
    while True:
        paths=folders(cfg)
        summary=[(warning,YELLOW),("", "")]+[(path,GREEN if Path(path).is_dir() else RED) for path in paths]
        if not paths:
            summary.append((T("First choose a shared folder.","Сначала добавьте папку для обмена."),DIM))
        choices=list(actions)
        choices.insert(len(choices) if paths else 0,("folders",T("Drives and folders","Диски и папки")))
        choices.append(("remove",T("How to uninstall","Как удалить программу")))
        key=choose(t,title,choices,summary)
        if not key:
            return
        try:
            if key=="remove":
                show(t,T("How to uninstall","Как удалить программу"),[(uninstall,""),("", ""), (str(CONFIG),DIM)])
            elif key=="folders":
                setup(t,cfg)
            else:
                action(t,context,key,cfg)
        except (ValueError,OSError,RuntimeError,sqlite3.Error) as exc:
            show(t,T("Could not complete the action","Не удалось выполнить действие"),[(str(exc),RED)])


import sqlite3

title=T("Codex chats across PCs","Чаты Codex между ПК")
warning=T("Messages and paths are readable by anyone with folder access. Use a private folder.",
          "Тексты чатов и пути проектов видны всем, у кого есть доступ к папке. Выбирайте личную папку.")
actions=[("pick",T("Choose chats to sync","Выбрать чаты для обмена")),
         ("all",T("Sync all Codex chats","Синхронизировать все чаты Codex")),
         ("open",T("Continue a chat in Codex","Продолжить чат в Codex"))]
uninstall=T("Run brainctl uninstall to remove the program, schedule and MCP connections. The database and shared copies remain. Delete this settings file to reset sync.",
            "Выполните brainctl uninstall для удаления программы, задания и подключений MCP. База и копии останутся. Для сброса настроек удалите файл ниже.")


def action(t,cfg,key,data):
    if key!="open" and not folders(data):
        setup(t,data)
        if not folders(data):
            return
    args=storage_args(data)
    if key=="all":
        exchange(t,cfg,args,warning)
        return
    code,lines=execute(cfg,["--list"])
    if code:
        show(t,title,lines)
        return
    labels={}
    for text,_ in lines:
        parts=text.split(" ",2)
        if len(parts)==3 and cloud.re.fullmatch("[a-zA-Z0-9_-]{1,120}",parts[0]):
            labels[parts[0]]=(parts[2][:100],parts[1][:10])
    labels=dict(sorted(labels.items(),key=lambda row:row[1][1],reverse=True))
    local=set(labels)
    if key=="pick":
        channel=data.get("channel","main")
        if not cloud.re.fullmatch("[a-zA-Z0-9_-]{1,48}",channel):
            raise ValueError("Invalid collection")
        for p in folders(data):
            root=relay.checked(Path(p).resolve(),"DAKIR-Relay/v2/codex/"+channel+"/files")
            for file in sorted(root.glob("*")):
                if file.name in labels or not cloud.re.fullmatch("[a-zA-Z0-9_-]{1,120}",file.name):
                    continue
                rows=json.loads(relay.checked(root,file.name).read_bytes())
                if isinstance(rows,list) and rows and isinstance(rows[0],dict):
                    text=str(rows[0].get("body",""))
                    labels[file.name]=("".join(c for c in text if c.isprintable())[:100],T("On disk","На диске"))
    if not labels:
        show(t,title,[(T("No chats yet. Sync from the first PC.","Чатов пока нет. Выполните обмен на первом ПК."),DIM)])
        return
    result=select(t,[Item(tid,text or tid,date,DIM) for tid,(text,date) in labels.items()],
                  multi=key=="pick",title=T("Choose a chat","Выберите чат"),
                  details=lambda it:[(it.label,""),(it.key,DIM),
                      (T("On this PC","На этом ПК") if it.key in local else T("On disk","На диске"),GREEN)])
    if result.back or not result.keys:
        return
    if key=="pick":
        for tid in result.keys:
            args+=["--thread",tid]
        exchange(t,cfg,args,warning)
    else:
        path=ask_path(t,T("Local project folder","Папка проекта на этом ПК"))
        if path and choose(t,T("Create a new Codex branch?","Создать отдельную ветку в Codex?"),
                           [("no",T("Cancel","Отмена")),("yes",T("Continue","Продолжить"))],
                           [(labels[result.keys[0]][0],""),(path,DIM)])=="yes":
            code,lines=execute(cfg,["--open",result.keys[0],"--project",path,"--apply"])
            show(t,T("Could not import","Ошибка переноса") if code else T("Chat copied","Чат перенесён"),lines)
