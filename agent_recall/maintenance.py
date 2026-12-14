"""Manual GitHub release check and confirmed package removal."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import webbrowser
from . import __version__

REPO = "agent-recall"
LATEST = "https://github.com/Dakirchik/" + REPO + "/releases/latest"


def latest():
    request = urllib.request.Request(
        "https://api.github.com/repos/Dakirchik/" + REPO + "/releases/latest",
        headers={"User-Agent": "DAKIR-" + REPO, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        tag = json.load(response)["tag_name"]
    if not isinstance(tag, str) or not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid version")
    version = tag.lstrip("v")
    return version, tuple(map(int,version.split("."))) > tuple(map(int,__version__.split(".")))


def open_page():
    return webbrowser.open(LATEST)


from .tui import Item, select, view, DIM, YELLOW
from .i18n import T

CTL = "brainctl"


def remove():
    # Use the product's own controller. Never purge the user's database or library.
    if os.name == "nt":
        app = Path(os.environ["LOCALAPPDATA"])/REPO
        if not (app/"bin"/(CTL+".cmd")).is_file():
            raise FileNotFoundError(CTL)
        script = app/"brainctl.ps1" if CTL=="brainctl" else Path(__file__).resolve().parents[1]/"pantryctl.ps1"
        if not script.is_file():
            raise FileNotFoundError(str(script))
        shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        # Let Python exit first so its Windows executable can be removed.
        command = """$p=Get-Process -Id ([int]$env:DAKIR_WAIT_PID) -ErrorAction SilentlyContinue
if ($p -and !$p.WaitForExit(20000)) { throw 'Close the application first' }
& $env:DAKIR_CTL uninstall -Yes
Read-Host 'Enter'"""
        subprocess.Popen([str(shell),"-NoProfile","-ExecutionPolicy","Bypass","-Command",command],
                         env=dict(os.environ,DAKIR_WAIT_PID=str(os.getpid()),DAKIR_CTL=str(script)),
                         cwd=Path.home(),creationflags=subprocess.CREATE_NEW_CONSOLE)
    else:
        script=shutil.which(CTL)
        if not script:
            raise FileNotFoundError(CTL)
        subprocess.run([script,"uninstall","--yes"],check=True)


def menu(t):
    label=REPO+" "+__version__
    while True:
        items=[Item("check",T("Check for updates (internet required)","Проверить обновления (нужен интернет)")),
               Item("page",T("Open releases on GitHub","Открыть выпуски на GitHub")),
               Item("remove",T("Uninstall","Удалить программу")+"…"),
               Item("back",T("Back","Назад"))]
        choice=select(t,items,title=label,details=lambda it:[
            (T("Only checks GitHub on request. No personal files are sent.",
               "Проверка по запросу. Личные файлы на GitHub не отправляются."),DIM),
            (T("Uninstall keeps personal data, projects and copies.",
               "При удалении личные данные, проекты и копии сохранятся."),DIM)])
        if choice.back or not choice.keys or choice.keys[0]=="back":
            return False
        key=choice.keys[0]
        if key=="check":
            try:
                version,new=latest()
            except (OSError,ValueError,TypeError,KeyError):
                view(t,[(T("Cannot reach GitHub. Check your connection or open releases manually.",
                           "GitHub недоступен. Проверьте интернет или откройте выпуски вручную."),YELLOW)],title=label)
                continue
            if not new:
                view(t,[(T("No newer release.","Новых версий нет."),"")],title=label)
                continue
            choice=select(t,[Item("page",T("Open download page","Открыть страницу загрузки")),
                             Item("back",T("Back","Назад"))],title=T("Available","Доступна версия")+" "+version)
            if choice.back or choice.keys!=["page"]:
                continue
            key="page"
        if key=="page":
            if not open_page():
                view(t,[(LATEST,"")],title=label)
        elif key=="remove":
            note = (T("Removes commands, scheduler and MCP integrations. Keeps your database and chats.",
                      "Будут удалены команды, задание планировщика и подключения MCP. База и чаты останутся.")
                    if CTL=="brainctl" else
                    T("Removes commands from PATH. Keeps skills, projects and the library.",
                      "Команды будут убраны из PATH. Скиллы, проекты и библиотека останутся."))
            choice=select(t,[Item("cancel",T("Cancel","Отмена")),Item("yes",T("Uninstall","Удалить")+" "+REPO)],
                          title=T("Uninstall","Удалить")+" "+REPO+"?",details=lambda it:[(note,YELLOW)])
            if not choice.back and choice.keys==["yes"]:
                try:
                    remove()
                    return True
                except (OSError,subprocess.SubprocessError) as exc:
                    view(t,[(str(exc),YELLOW),(T("Check the removal instructions in README. For a pip installation use",
                         "Проверьте раздел удаления в README. Для установки через pip используйте"),""),
                         ("python -m pip uninstall "+REPO,DIM)],title=label)
