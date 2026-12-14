"""DAKIR · Windows launcher. Keep only device-local choices, never passwords."""
import json
import sys
import os
import shutil
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME/".dakir-relay"/"agent-recall.json"


THEME = os.environ.get("DAKIR_THEME", "dark")
TOKENS = json.loads((HERE/"nova"/"tokens"/"nova.json").read_bytes())


def rgb(token):
    value = TOKENS[THEME][token]
    if value.startswith("$"):
        value = TOKENS["brand"][value[1:]]
    return ";".join(str(n) for n in bytes.fromhex(value[1:]))


def show(label, fg="ink", bg="bg"):
    width = max(16, min(76,shutil.get_terminal_size().columns-1))
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and THEME in {"dark","light"}
    for line in textwrap.wrap(str(label), width-4) or [""]:
        text = f"  {line}".ljust(width)
        if color:
            text = f"\033[38;2;{rgb(fg)};48;2;{rgb(bg)}m{text}\033[0m"
        print(text.rstrip())


def ask(label, default=""):
    show(label, "accent","surface")
    return input(f"  › [{default}]  ").strip().strip('"') or str(default)


def dashboard(data):
    print()
    show("Agent Recall  /  0.6.0     ·     "+data["channel"], "accent","raised")
    for pos, path in enumerate([data["root"], *data["extra"]]):
        kind = "Git" if pos==0 and data["kind"]=="2" else "Папка"
        active = Path(path).is_dir()
        show(f"{kind}  ·  {'подключено' if active else 'недоступно'}  ·  {path}", "success" if active else "danger")
    show("1   Синхронизация","onAction","action")
    show("4   Хранилища и настройки")
    show("T   Тема    D   О DAKIR    0   Выход","muted")


def setup(old):
    show("Agent Recall  /  Хранилища", "onAction","action")
    show("1  Папка Яндекс Диска, USB или сети")
    show("2  Отдельный клон GitHub")
    kind = ask("Основное хранилище", old.get("kind","1"))
    root = ask("Папка", old.get("root", HOME/"Yandex.Disk"))
    previous = ";".join(old.get("extra",[]))
    extra = [x.strip().strip('"') for x in ask("Другие папки через точку с запятой. Минус отключает", previous or "-").split(";") if x.strip() not in ("","-")]
    channel = ask("Коллекция (латиница, цифры, дефис)", old.get("channel","main"))
    if kind not in {"1","2"} or not Path(root).is_absolute() or any(not Path(x).is_absolute() for x in extra):
        raise ValueError("Укажите тип и полные пути")
    data = dict(kind=kind, root=root, extra=extra, channel=channel)
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2),encoding="utf-8")
    return data


def start():
    global THEME
    if os.name=="nt" and sys.stdout.isatty():
        os.system("")
    data = json.loads(CONFIG.read_bytes()) if CONFIG.exists() else setup({})
    while True:
        dashboard(data)
        key = input("  › ").strip().lower()
        if key=="t":
            THEME = "light" if THEME=="dark" else "dark"
            continue
        if key=="d":
            show("DAKIR — Инженерия повседневности.","accent","surface")
            show("Dakirchik · github.com/Dakirchik")
            continue
        if key=="0":
            return
        if key=="4":
            data = setup(data)
            continue
        if key!="1":
            continue
        args = ["--git" if data["kind"]=="2" else "--store", data["root"], "--channel",data["channel"]]
        for path in data["extra"]:
            args += ["--mirror",path]
        from agent_recall.cli import main
        choice = ask("1 Обмен чатами   2 Список   3 Продолжить в Codex","1")
        if choice=="2":
            main(["cloud","--list"])
            continue
        if choice=="3":
            thread = ask("ID диалога")
            project = ask("Локальная папка проекта")
            if not thread or not project:
                continue
            args = ["cloud","--open",thread,"--project",project]
        elif choice=="1":
            args = ["cloud",*args]
            thread = ask("ID диалога или Enter для всех, включая архив")
            if thread:
                args += ["--thread",thread]
        else:
            continue
        repeat = not any(flag in args for flag in ["--collect","--project","--open"])
        mode = ask("1 План   2 Применить"+("   3 Каждые 5 минут до Ctrl+C" if repeat else ""),"1")
        if mode=="2":
            args.append("--apply")
        elif mode=="3" and repeat:
            args.extend(["--apply","--watch","300"])
        elif mode!="1":
            continue
        code = main(args)
        print({0:"Готово",1:"Обнаружены конфликты",130:"Остановлено"}.get(code,"Проверьте сообщения выше"))


if __name__=="__main__":
    try:
        start()
    except (KeyboardInterrupt,EOFError):
        pass
    except (ValueError,OSError) as exc:
        print("Ошибка",exc)
