"""Read-only discovery and verification of this product's v2 copies."""
import json
import os
from pathlib import Path
import re
from . import relay


def drives():
    home = Path.home()
    yield home / "Yandex.Disk"
    yield home / "Яндекс.Диск"
    yield home / "OneDrive"
    if os.getenv("OneDrive"):
        yield Path(os.environ["OneDrive"])
    if os.name == "nt":
        import ctypes
        api = ctypes.windll.kernel32
        mask = api.GetLogicalDrives()
        for i in range(26):
            path = chr(i+65) + ":\\"
            if mask & (1 << i) and api.GetDriveTypeW(path) in (2, 3):
                yield Path(path)
    else:
        for folder in (Path("/Volumes"), Path("/media") / home.name, Path("/run/media") / home.name):
            try:
                yield from folder.iterdir()
            except OSError:
                continue


def candidates(roots):
    # Bounded search, including one folder below a drive (e.g. USB/Backup).
    for path in dict.fromkeys(map(Path, roots)):
        yield path
        if path.name=="DAKIR-Relay" or not path.is_dir():
            continue
        try:
            for child in path.iterdir():
                if child.name.startswith((".", "$")) or child.name=="DAKIR-Relay":
                    continue
                try:
                    if relay.checked(path,child.name+"/DAKIR-Relay").is_dir():
                        yield child
                except (OSError,ValueError):
                    continue
        except OSError:
            continue


def discover(roots, manual=False):
    found = []
    for path in candidates(roots):
        try:
            path = path.expanduser().resolve()
            if path.name == "DAKIR-Relay":
                path = path.parent
            root = relay.checked(path, "DAKIR-Relay/v2/codex")
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if not re.fullmatch("[a-zA-Z0-9_-]{1,48}", folder.name):
                    continue
                folder = relay.checked(root, folder.name)
                if (relay.checked(folder, "files").is_dir()
                        and relay.checked(folder, "index.json").is_file() and folder not in found):
                    found.append(folder)
        except (ValueError, OSError, RuntimeError):
            if manual:
                raise
    return found


def clean(text):
    return "".join(c for c in str(text) if c.isprintable())


class Copy:
    def __init__(self, path):
        self.path = path
        self.index = relay.load_index(relay.checked(path, "index.json"))
        if len({k.casefold() for k in self.index}) != len(self.index):
            raise ValueError("Duplicate paths / Повторяющиеся пути")

    def read(self, name):
        data = relay.checked(self.path, "files/" + name).read_bytes()
        if relay.digest(data) != self.index[name][0]:
            raise ValueError("Incomplete or changed copy / Дождитесь загрузки копии · " + clean(name))
        return data

    def separate(self, dest):
        root = self.path.parents[2]
        dest = dest.resolve()
        if dest.is_relative_to(root) or root.is_relative_to(dest):
            raise ValueError("Choose a separate destination / Выберите отдельную папку назначения")


from contextlib import closing
from pathlib import PureWindowsPath
import sqlite3
import uuid
from . import cloud, db
from .i18n import T


def transcript(copy, tid):
    rows = json.loads(copy.read(tid))
    if (not isinstance(rows, list) or not rows or any(
            not isinstance(m,dict) or not {"id","author","body","created_at","cwd"} <= m.keys()
            or not isinstance(m["id"],str) or not re.fullmatch("codex:"+re.escape(tid)+r":\d+",m["id"])
            or m["author"] not in ("assistant","user") or not isinstance(m["body"],str)
            or not isinstance(m["created_at"],(str,type(None))) or not isinstance(m["cwd"],(str,type(None)))
            for m in rows)):
        raise ValueError(T("Invalid chat","Повреждён диалог")+" · "+clean(tid))
    return rows


def local_project(cwd):
    # Never follow network paths or create directories from a foreign transcript.
    if cwd and cwd.startswith("\\\\?\\") and re.match(r"[a-zA-Z]:[\\/]",cwd[4:]):
        cwd = cwd[4:]
    if not cwd or cwd.startswith(("//","\\\\")):
        return None
    parts = PureWindowsPath(cwd).parts
    if not parts or ".." in parts:
        return None
    home = Path.home().resolve()
    candidates = []
    if len(parts)>=3 and parts[1].lower() in ("users","home"):
        candidates.append(home.joinpath(*parts[3:]))
    path = Path(cwd)
    if path.is_absolute() and path.is_relative_to(home):
        candidates.append(path)
    for p in candidates:
        try:
            if p.resolve().is_relative_to(home) and p.is_dir():
                return p.resolve()
        except (OSError,ValueError,RuntimeError):
            pass
    return None


def labels(copy):
    result = {}
    for tid in copy.index:
        if re.fullmatch("[a-zA-Z0-9_-]{1,120}",tid):
            rows = transcript(copy,tid)
            result[tid] = (clean(rows[0]["body"])[:100] or tid, clean(rows[-1]["created_at"] or "")[:10],
                           next((m["cwd"] for m in rows if m["cwd"]), ""))
    return dict(sorted(result.items(),key=lambda x:x[1][1],reverse=True))


def restore_chats(copy, ids, path, state, projects, executable, home, *, default_workspace=None):
    copy.separate(path)
    copy.separate(state)
    if projects:
        copy.separate(home)
        if not executable or any(projects[k] != default_workspace and not projects[k].is_dir() for k in ids):
            raise ValueError(T("Check Codex and project folders","Проверьте Codex и папки проектов"))
        if default_workspace is not None:
            copy.separate(default_workspace)
    path.parent.mkdir(parents=True,exist_ok=True)
    with cloud.Lock(path.with_name("brain.lock")) as lock:
        if not lock.acquired:
            raise ValueError(T("Sync in progress","Идёт синхронизация"))
        if default_workspace is not None:
            default_workspace.mkdir(exist_ok=True)
        run = state/"restore"/"codex"/uuid.uuid4().hex
        run.mkdir(parents=True,exist_ok=False)
        if path.exists():
            with closing(db.connect(path, readonly=True)) as src, closing(sqlite3.connect(run/"brain.db")) as dst:
                src.backup(dst)
        threads = []
        conflicts = []
        with closing(db.connect(path)) as conn, conn:
            chats = cloud.Chats(conn,path,None)
            for tid in ids:
                rows = transcript(copy,tid)
                existing = chats.rows(tid)
                if existing != rows[:len(existing)]:
                    conflicts.append(tid)
                    continue
                if rows != existing:
                    chats.put(tid,copy.read(tid),commit=False)
                if projects:
                    threads.append(cloud.prepare_thread(run,tid,copy.read(tid),projects[tid]))
        if threads:
            manifest = run/"manifest.json"
            relay.atomic(manifest,json.dumps({"threads":threads}).encode())
            home.mkdir(parents=True,exist_ok=True)
            try:
                cloud.bridge.install(manifest, executable, home)
                cloud.bridge.verify(manifest, executable, home)
            except (OSError,RuntimeError,ValueError,KeyError,TimeoutError) as exc:
                raise RuntimeError(T("Saved in Agent Recall. Codex import incomplete. Retry with the same folders.",
                                     "В Agent Recall сохранено. Импорт в Codex не завершён. Повторите с теми же папками.")
                                   + " · "+str(run)+" · "+clean(exc)) from exc
        return run, conflicts
