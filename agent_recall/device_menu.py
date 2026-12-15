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


def choose(t, title, choices, lines=(), *, start=None):
    help_text = {
        "add":T("Select a local folder, a network share or an external drive.","Укажите местную папку, сетевую папку или внешний диск."),
        "yandex":T("Use the Yandex Disk folder on this PC.","Использовать папку Яндекс Диска на этом ПК."),
        "git":T("Use a dedicated private clone. Exchange pulls and pushes commits.","Выберите отдельный приватный клон. При обмене Git получает и отправляет коммиты."),
        "no":T("Go back without writing.","Вернуться без записи."),
        "manual":T("Enter a folder path.","Введите путь к папке."),
        "auto":T("Match paths in your home folder.","Ищем существующие папки в вашем профиле."),
        "one":T("Choose a shared destination for the selected chats.","Выберите один проект для всех отмеченных чатов."),
        "db":T("Keep the text in the local archive only.","Сохранить текст только в местном архиве."),
        "global":T("Available in every project.","Будут доступны во всех проектах."),
        "project":T("Choose one project folder.","Укажите папку одного проекта."),
        "library":T("Save privately without activating skills.","Сохранить без подключения к проектам."),
        "all":T("Select every item for preview.","Включить всё в предварительный список."),
        "some":T("Use Space to mark individual items.","Отметьте нужные строки пробелом."),
        "files":T("Inspect paths without writing.","Посмотреть пути без записи."),
        "back":T("Return to the list and change the check marks.","Вернуться к списку и изменить отметки."),
    }
    def detail(it):
        desc = help_text.get(it.key,it.label)
        return [(desc,GREEN),("", ""),*lines]
    result = select(t, [Item(key, text) for key,text in choices], title=title,details=detail,start=start)
    return None if result.back or not result.keys else result.keys[0]


def show(t, title, lines):
    view(t, list(lines), title=title)


def existing_folder(path):
    if not path or not path.strip():
        return None
    p=Path(path.strip().strip('"')).expanduser()
    if not p.is_dir():
        raise ValueError(T("Folder not found","Папка не найдена")+" · "+str(p))
    return str(p.resolve())


def ask_path(t, label):
    return existing_folder(ask_text(t, label, title=T("Choose a folder","Выберите папку"), back_on_empty=True))


def browse_project_folder():
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None

    try:
        window = tk.Tk()
        try:
            window.withdraw()
            return filedialog.askdirectory(
                parent=window, initialdir=str(Path.home()), mustexist=True,
                title=T("Choose a Codex working folder", "Выберите рабочую папку Codex"),
            )
        finally:
            window.destroy()
    except tk.TclError:
        return None


def restore_folder(t, title, default=None, previous=None):
    notice = []
    last = None
    while True:
        options = [("browse", T("Browse for a folder", "Выбрать папку в Проводнике")),
                   ("manual", T("Enter a path", "Ввести путь вручную"))]
        if default is not None:
            options.insert(0, ("default", T("Use the restore folder", "Использовать папку для восстановленных чатов")))
        if previous is not None and previous != default:
            options.insert(0, ("previous", T("Use the selected folder", "Использовать выбранную папку") + " · " + str(previous)))
        details = notice + ([(str(default), DIM)] if default is not None else [])
        choice = choose(t, title, options, details, start=last)
        if choice == "default":
            return default
        if choice == "previous":
            return previous
        if not choice:
            return None
        last = choice
        try:
            if choice == "manual":
                path = ask_path(t, T("Local working folder", "Рабочая папка на этом ПК"))
            else:
                picked = browse_project_folder()
                path = existing_folder(picked)
                if picked is None:
                    notice = [(T("Folder picker unavailable. Enter the path manually.",
                                 "Диалог выбора недоступен. Введите путь вручную."), YELLOW)]
        except ValueError as exc:
            notice = [(str(exc), RED)]
            continue
        if path:
            return Path(path)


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
                   [(T("Disconnecting keeps all files.","При отключении все файлы сохранятся."),DIM)]+[(p,GREEN if Path(p).is_dir() else RED) for p in paths])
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



def pick_copy(t, cfg, previous=None):
    from . import restore as r
    heading = T("1/4 · Source","1/4 · Откуда восстановить")
    sources = r.discover([*folders(cfg), *r.drives()])
    if previous is not None and previous.path not in sources:
        sources.append(previous.path)

    def source_menu(paths, start=None):
        options = [Item(str(i),r.clean(p.name+" · "+str(p.parents[3]))) for i,p in enumerate(paths)]
        options.append(Item("manual",T("Enter a folder containing DAKIR-Relay","Указать папку с DAKIR-Relay")))
        def details(it):
            path = paths[int(it.key)] if it.key.isdigit() else None
            return [(r.clean(path) if path else T("Select the parent of DAKIR-Relay.",
                                                  "Укажите папку, где лежит DAKIR-Relay."),GREEN),
                    (T("One-way restore. Use only a trusted copy.",
                       "Копия на диске не изменится. Выберите доверенный источник."),YELLOW)]
        result = select(t, options, title=heading, details=details, start=start)
        return None if result.back or not result.keys else result.keys[0]

    start = str(sources.index(previous.path)) if previous is not None else None
    while True:
        key = source_menu(sources, start)
        if key is None:
            return None
        if key != "manual":
            return r.Copy(sources[int(key)])
        start = "manual"
        path = restore_folder(t, T("Folder containing DAKIR-Relay", "Папка с DAKIR-Relay"))
        if not path:
            continue
        found = r.discover([path], manual=True)
        if not found:
            show(t, heading, [(T("No matching copy. Check the folder and download status.",
                                 "Копия не найдена. Проверьте папку и загрузку файлов."), RED)])
            continue
        key = "0" if len(found) == 1 else source_menu(found)
        if key is not None:
            return r.Copy(found[int(key)])


def pick_items(t, items, details, mode=None, selected=()):
    if not items:
        raise ValueError(T("No items in this copy","В этой копии нет данных для восстановления"))
    while True:
        if mode is None:
            mode = choose(t, T("2/4 · What to restore", "2/4 · Что восстановить"),
                          [("some", T("Choose from list", "Выбрать из списка")),
                           ("all", T("Restore all", "Восстановить всё") + " · " + str(len(items)))])
        if mode is None:
            return None, selected
        if mode == "all":
            return mode, [item.key for item in items]
        result = select(t, items, multi=True, details=details, empty_means_cursor=False,
                        selected=selected, title=T("2/4 · Mark items", "2/4 · Отметьте нужное"))
        if not result.back:
            return mode, result.keys
        selected = result.marked
        mode = None


def confirm_plan(t, copy, lines, count):
    from .restore import clean
    preview = [(clean(copy.path),DIM), *lines]
    while True:
        action = choose(t,T("4/4 · Review","4/4 · Проверка"),
                        [("no",T("Back","Назад")),("list",T("Show full plan","Весь список и пути")),
                         ("yes",T("Restore","Восстановить")+" · "+str(count))],preview)
        if action!="list":
            return action=="yes"
        show(t,T("Preview · no writes","План · без записи"),preview)



def restore_here(t, context, cfg):
    from . import restore as r
    from .environment import detect_codex
    exe = detect_codex()
    home = Path(r.os.getenv("CODEX_HOME") or "~/.codex").expanduser().resolve()
    path = cloud.expand(context["db_path"]).resolve()
    choices = [("db",T("Agent Recall only","Только в Agent Recall"))]
    workspace = Path.home() / "Codex Restored Chats"
    if exe:
        choices[:0] = [("default", T("Codex · restore folder", "Codex · папка для восстановленных чатов")),
                       ("auto",T("Codex · match project folders","Codex · найти папки проектов")),
                       ("one",T("Codex · choose one folder","Codex · одна папка для всех"))]
    copy = None
    step = "source"
    mode, chosen, destination = None, [], None
    picked_folders = {}
    while True:
        if step == "source":
            previous = copy
            copy = pick_copy(t, cfg, previous)
            if copy is None:
                return
            if previous is None or copy.path != previous.path:
                mode, chosen, destination = None, [], None
                picked_folders.clear()
            labels = r.labels(copy)
            items = [Item(k, v[0], v[1], DIM) for k, v in labels.items()]

            def detail(it):
                return [(it.label, ""), (r.clean(labels[it.key][2]), DIM), (it.key, DIM)]
            step = "items"
        if step == "items":
            mode, chosen = pick_items(t, items, detail, mode, chosen)
            if mode is None:
                step = "source"
                continue
            step = "destination"
        key = choose(t,T("3/4 · Destination","3/4 · Куда восстановить"),choices,
                     [(T("Codex creates [Relay] copies. Only text is transferred.",
                         "Codex создаст копии [Relay]. Переносится только текст.") if exe else
                       T("Codex CLI not found. Import into the archive now and continue later.",
                         "Codex CLI не найден. Можно сохранить в архив и продолжить позже."),YELLOW),
                      *([("Codex [Relay] → " + str(home / "sessions"), DIM),
                         (T("Default working folder", "Рабочая папка по умолчанию") + " · " + str(workspace), DIM)] if exe else []),
                      ("Agent Recall → " + str(path),DIM)], start=destination)
        if key is None:
            if mode == "all":
                mode = None
            step = "items"
            continue
        destination = key
        projects = {}
        if key == "default":
            projects = dict.fromkeys(chosen, workspace)
        elif key != "db":
            for tid in chosen:
                projects[tid] = r.local_project(labels[tid][2]) if key=="auto" else None
            missing = [k for k,v in projects.items() if not v]
            if missing:
                heading = (T("Projects not found", "Не найдены папки проектов") if key == "auto" else
                           T("Choose a working folder", "Выберите рабочую папку"))
                fallback = restore_folder(t, heading + " · " + str(len(missing)),
                                          default=workspace if key == "auto" else None,
                                          previous=picked_folders.get(key))
                if not fallback:
                    continue
                picked_folders[key] = fallback
                for tid in missing:
                    projects[tid] = fallback
        lines = [("Agent Recall → "+str(path),GREEN)]
        if projects:
            lines += [("Codex [Relay] → "+str(home / "sessions"),GREEN),
                      (T("Only text. Project files and attachments stay on the original PC.",
                         "Только текст. Файлы проектов и вложения перенесите отдельно."),YELLOW)]
        lines += [(T("Divergent chats are skipped. Backup","Расходящиеся чаты пропускаются. Резервная копия")
                   +" · "+str(CONFIG.parent/"restore/codex"),DIM)]
        lines += [(labels[k][0]+" · "+k[:8]+(" → "+str(projects[k]) if projects else ""),"") for k in chosen]
        if confirm_plan(t,copy,lines,len(chosen)):
            default_workspace = workspace if workspace in projects.values() else None
            run, skipped = r.restore_chats(copy, chosen, path, CONFIG.parent, projects, exe, home,
                                           default_workspace=default_workspace)
            show(t,T("Restore results","Итоги восстановления"),
                 [(T("Processed","Обработано")+" · "+str(len(chosen)-len(skipped)),GREEN),
                  (T("Skipped","Пропущено")+" · "+str(len(skipped)),YELLOW),
                  (str(run),DIM)]+[(labels[k][0],YELLOW) for k in skipped])
            return



def device_choice(t,paths,last):
    items,notes = [],{}
    for heading,options in groups():
        items.append(Item("#"+heading,heading,header=True))
        for key,label,description in options:
            items.append(Item(key,label))
            notes[key] = description
    def details(it):
        result = [(it.label,GREEN),("", ""),(notes[it.key],""),("", "")]
        if it.key in ("remove","open","project"):
            return result
        result += [(T("Connected folders","Папки для обмена"),DIM)]
        result += [(path,GREEN) if Path(path).is_dir() else
                   (T("Offline · ","Недоступна · ")+path,RED) for path in paths]
        if not paths:
            result.append((T("Choose Drives and folders to connect storage.",
                             "Добавьте хранилище в «Диски и папки»."),DIM))
        return result + [("", ""),(warning,YELLOW)]
    result = select(t,items,title=title,crumbs=T("Transfer","Перенос"),details=details,
                    start=last or ("folders" if not paths else None))
    return None if result.back or not result.keys else result.keys[0]


def common_actions():
    return (T("Settings and help","Настройки и помощь"),[
        ("folders",T("Drives and folders","Диски и папки"),
         T("Connect Yandex Disk, a private Git clone or several USB drives. Disconnecting leaves copies intact.",
           "Добавьте Яндекс Диск, локальный клон приватного Git или несколько внешних дисков. Отключение сохранит копии.")),
        ("remove",T("Removal instructions","Как удалить программу"),
         T("See what is kept. To uninstall, use Updates and removal on the home screen.",
           "Здесь только инструкция. Для удаления откройте «Обновление и удаление» в главном меню."))])


def screen(t, context):
    cfg=json.loads(CONFIG.read_bytes()) if CONFIG.exists() else {}
    key = None
    while True:
        key = device_choice(t,folders(cfg),key)

        if not key:
            return
        try:
            if key=="remove":
                show(t,T("How to uninstall","Как удалить программу"),[(uninstall,""),("", ""), (str(CONFIG),DIM)])
            elif key=="restore":
                restore_here(t,context,cfg)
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
def groups():
    return [
        (T("Transfer","Перенос между ПК"),[
            ("send",T("Save chats to drives","Сохранить чаты на диски"),
             T("This PC → drives. Choose conversations from the local archive. Reads Codex first if enabled. No incoming changes.",
               "Этот ПК → диски. Выберите чаты из местного архива. Если сбор из Codex включён, сначала обновим архив. Обратно с дисков ничего не загрузится.")),
            ("restore",T("Restore chats from disk","Восстановить чаты с диска"),
             T("Drive → this PC. Pick chats to save in Agent Recall or create [Relay] branches in Codex. Project files are not included.",
               "Диск → этот ПК. Выберите чаты. Сохраните их в Agent Recall или создайте ветки [Relay] в Codex. Файлы проекта перенесите отдельно."))]),
        (T("Local chats","Чаты на этом ПК"),[
            ("open",T("Create a copy in Codex","Создать копию чата в Codex"),
             T("Local archive → Codex. Select one chat and its project. Creates a [Relay] branch without changing the original.",
               "Архив на ПК → Codex. Выберите один чат и папку проекта. Создастся отдельная ветка [Relay]. Исходный чат останется."))]),
        (T("Two-way exchange","Обмен в обе стороны"),[
            ("pick",T("Exchange selected chats","Обменять выбранные чаты"),
             T("Archive ↔ drives. Mark the chats to send or receive. Review the directions before applying. No Codex branches are created.",
               "Архив ↔ диски. Отметьте чаты для отправки или получения. Направление видно в плане. Ветки в Codex не создаются.")),
            ("all",T("Exchange the entire archive","Обменять весь архив Codex"),
             T("Archive ↔ drives. Includes all Codex chats, even archived ones. Review the plan before applying.",
               "Архив ↔ диски. В обмен попадут все чаты Codex, включая архивные. Проверьте план перед записью."))]),
        common_actions()]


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
                  multi=key!="open",title=T("Save to drives · Space to select","На диски · Пробел для выбора") if key=="send" else T("Choose a chat","Выберите чат"),
                  details=lambda it:[(it.label,""),(it.key,DIM),
                      (T("On this PC","На этом ПК") if it.key in local else T("On disk","На диске"),GREEN)])
    if result.back or not result.keys:
        return
    if key in ("pick","send"):
        if key=="send":
            args.append("--upload-only")
        for tid in result.keys:
            args+=["--thread",tid]
        exchange(t,cfg,args,warning)
    else:
        path=ask_path(t,T("Local project folder","Папка проекта на этом ПК"))
        if path and choose(t,T("Create a new Codex branch?","Создать отдельную ветку в Codex?"),
                           [("no",T("Cancel","Отмена")),("yes",T("Continue","Продолжить"))],
                           [(labels[result.keys[0]][0],""),(path,DIM)])=="yes":
            from .environment import detect_codex
            exe = detect_codex()
            if not exe:
                show(t,title,[(T("Codex CLI not found","Codex CLI не найден"),RED)])
                return
            code,lines=execute(cfg,["--open",result.keys[0],"--project",path,"--codex",str(exe),"--apply"])
            show(t,T("Could not import","Ошибка переноса") if code else T("Chat copied","Чат перенесён"),lines)
