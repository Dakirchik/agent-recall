"""Plain files with per-device ancestry and conflict detection."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path


def options(p):
    storage = p.add_mutually_exclusive_group()
    storage.add_argument("--store", type=Path, help="Существующая папка Яндекс Диска, USB или сети")
    storage.add_argument("--git", type=Path, help="Отдельный клон приватного репозитория с upstream")
    p.add_argument("--mirror", type=Path, action="append", default=[], help="Повторите для каждой дополнительной папки")
    p.add_argument("--channel", default="main", help="Отдельная коллекция")
    p.add_argument("--apply", action="store_true", help="Применить изменения, по умолчанию только план")
    p.add_argument("--watch", type=int, metavar="SECONDS", help="Повторять до Ctrl+C, минимум 30 с")
    p.add_argument("--keep-local", action="append", default=[], metavar="PATH", help="Выбрать локальную версию при конфликте")
    p.add_argument("--state", type=Path, default=Path.home()/".dakir-relay", help="Локальные данные и резервные копии")


def safe(name):
    for part in name.split("/"):
        if (not part or part.endswith((" ", ".")) or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part)
                or part.lower() in {".git", ".trash", ".venv", "__pycache__", "node_modules", ".ssh"}
                or part.lower().startswith((".env", ".relay-"))):
            return False
    return True


def checked(root, name):
    if not safe(name):
        raise ValueError(f"Недопустимый путь {name!r}")
    p = root
    for part in name.split("/"):
        p = p / part
        if p.is_symlink() or (p.exists() and getattr(p.lstat(), "st_file_attributes", 0) & 1024):
            raise ValueError(f"Ссылка или точка повторной обработки {p}")
    return p


def extended(path):
    if os.name == "nt" and path.is_absolute() and not str(path).startswith("\\\\?\\"):
        raw = str(path)
        return Path("\\\\?\\UNC\\" + raw[2:] if raw.startswith("\\\\") else "\\\\?\\" + raw)
    return path


def atomic(path, data):
    path = extended(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".relay-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Files:
    def __init__(self, root, allowed):
        self.root, self.allowed = root.resolve(), allowed

    def scan(self):
        def fail(exc):
            raise exc
        if not self.root.exists():
            return
        for base, dirs, files in os.walk(self.root, onerror=fail):
            prefix = Path(base).relative_to(self.root).parts
            for part in dirs.copy():
                name = "/".join((*prefix, part))
                if not safe(name):
                    dirs.remove(part)
                else:
                    checked(self.root, name)
            for part in files:
                name = "/".join((*prefix, part))
                if safe(name) and self.allowed(name):
                    p = checked(self.root, name)
                    if p.is_file():
                        yield name, digest(p.read_bytes())

    def read(self, name):
        p = checked(self.root, name)
        return p.read_bytes() if p.exists() else None

    def put(self, name, data):
        atomic(checked(self.root, name), data)


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false", *args],
                          check=True, stdout=subprocess.PIPE, text=True, timeout=180).stdout.strip()


def locations(a, root):
    main = (a.git or a.store or Path.home()/"Yandex.Disk").expanduser().resolve()
    roots = [main] + [p.expanduser().resolve() for p in a.mirror]
    paths = [root, a.state.expanduser().resolve(), *roots]
    for i, x in enumerate(paths):
        for y in paths[:i]:
            if x.is_relative_to(y) or y.is_relative_to(x):
                raise ValueError(f"Выберите непересекающиеся папки {x}, {y}")
    online = [r for r in roots if r.is_dir()]
    for path in set(roots)-set(online):
        print("Недоступно", path)
    if not online or not re.fullmatch("[a-zA-Z0-9_-]{1,48}", a.channel):
        raise ValueError("Проверьте хранилища и имя канала")
    if a.git and main in online:
        if Path(git(main,"rev-parse","--show-toplevel")).resolve()!=main or git(main,"status","--porcelain"):
            raise ValueError("Нужен чистый отдельный клон Git")
        if git(main,"rev-parse","--abbrev-ref","@{u}") != "origin/"+git(main,"branch","--show-current"):
            raise ValueError("Укажите одноимённую ветку origin как upstream")
        if a.apply:
            git(main, "var", "GIT_AUTHOR_IDENT")
            git(main, "var", "GIT_COMMITTER_IDENT")
            git(main, "pull", "--no-rebase", "--no-edit")
    return online, len(online)==len(roots)


def load_index(file):
    if not file.exists():
        return {}
    index = json.loads(file.read_bytes())
    if not isinstance(index, dict):
        raise ValueError(f"Повреждён список версий {file}")
    for name, row in index.items():
        if (not safe(name) or not isinstance(row, list) or len(row) < 2
                or not re.fullmatch("[0-9a-f]{64}", str(row[0]))
                or not all(isinstance(x, str) and re.fullmatch("[0-9a-f]{32}", x) for x in row[1:])):
            raise ValueError(f"Некорректная запись в {file}")
    return index


def revision(sha, old):
    if not sha:
        return None
    if old and old[0] == sha:
        return old
    # Stable identity for an edit until the next successful exchange.
    parent = old[1:] if old else []
    return [sha, digest((sha+"".join(parent)).encode())[:32], *parent]


def exchange(a, source, kind):
    online, _ = locations(a, source.root)
    rel = f"DAKIR-Relay/v2/{kind}/{a.channel}"
    folders = [checked(r, rel) for r in online]
    local = a.state.expanduser().resolve()/"v2"/kind/a.channel/digest(str(source.root).encode())[:16]
    print("Синхронизация" if a.apply else "Пробный запуск", *folders, sep="\n  ")
    stores = [source]+[Files(checked(f,"files"),source.allowed) for f in folders]
    paths = [local/"index.json"]+[checked(f,"index.json") for f in folders]
    indexes = [load_index(p) for p in paths]
    scanned = [dict(s.scan()) for s in stores]
    changes = [dict() for _ in stores]
    names = sorted(set().union(*scanned))
    if len({k.casefold() for k in names}) != len(names):
        raise ValueError("Есть пути, отличающиеся только регистром")
    conflicts, upload, download, copies = 0, 0, 0, 0
    run_id = uuid.uuid4().hex
    for name in names:
        label = source.label(name) if hasattr(source, "label") else name
        rows = [revision(scan.get(name), idx.get(name)) for scan,idx in zip(scanned,indexes)]
        active = [r for r in rows if r]
        ancestors = {rev for row in active for rev in row[2:]}
        heads = [r for r in active if r[1] not in ancestors]
        if not heads:
            raise ValueError("Повреждена история версий")
        different = len({r[0] for r in heads}) > 1
        if getattr(a,"upload_only",False):
            if not rows[0]:
                continue
            if different or rows[0] not in heads:
                print("Пропущено · на диске другая версия",label)
                conflicts += 1
                continue
        if different and not (name in a.keep_local and rows[0]):
            print("Конфликт · обе версии сохранены",label)
            conflicts += 1
            if a.apply:
                for i,row in enumerate(rows):
                    if i and row:
                        content = stores[i].read(name)
                        if content is not None and digest(content)==row[0]:
                            atomic(checked(local/"conflicts"/run_id/str(i),name),content)
            continue
        winner = rows[0] if different else heads[0]
        if len({r[1] for r in heads}) > 1:
            parents = sorted({rev for r in active for rev in r[1:]})
            merged = revision(winner[0],["",*parents])
        else:
            merged = winner
        origin = rows.index(winner)
        # A local deletion is never propagated or silently undone.
        recipients = [i for i,row in enumerate(rows)
                      if (row is None or row[0]!=winner[0])
                      and not (i==0 and row is None and name in indexes[0])]
        if 0 in recipients:
            print("Получить на ПК",label)
            download += 1
        if any(i for i in recipients):
            if origin==0:
                print("Отправить с ПК",label)
                upload += 1
            else:
                print("Обновить копии",label)
                copies += 1
        if not a.apply:
            continue
        if recipients:
            data = stores[origin].read(name)
            if data is None or digest(data)!=winner[0]:
                raise ValueError(f"Файл изменился. Повторите обмен. {name}")
            for i in recipients:
                old = stores[i].read(name)
                if (digest(old) if old is not None else None)!=scanned[i].get(name):
                    raise ValueError(f"Файл изменился. Повторите обмен. {name}")
                if old is not None:
                    atomic(checked(local/"backups"/run_id/str(i),name),old)
                stores[i].put(name,data)
        for i,row in enumerate(rows):
            if (row or i in recipients) and indexes[i].get(name)!=merged:
                changes[i][name]=merged
    print(f"Отправить {upload} · получить {download} · обновить на дисках {copies} · конфликтов {conflicts}")
    if not a.apply:
        return conflicts
    for p,idx,updates in zip(paths,indexes,changes):
        if updates:
            if load_index(p)!=idx:
                raise ValueError(f"Параллельное изменение {p}. Повторите обмен.")
            atomic(p,json.dumps({**idx,**updates},sort_keys=True,ensure_ascii=False).encode())
    if conflicts:
        print("Копии для сравнения",local/"conflicts"/run_id)
    if a.git and a.git.expanduser().resolve() in online:
        repo = online[0]
        if folders[0].exists():
            attributes = checked(folders[0],".gitattributes")
            if not attributes.exists():
                atomic(attributes,b"* -text\n")
            git(repo,"add","--",rel)
            if git(repo,"diff","--cached","--name-only","--",rel):
                git(repo,"commit","-m","DAKIR device sync","--",rel)
        if git(repo,"rev-list","--count","@{u}..HEAD")!="0":
            git(repo,"push","origin","HEAD")
    return conflicts


def run(a, cycle):
    try:
        if a.watch is not None and (a.watch < 30 or not a.apply or a.keep_local):
            raise ValueError("--watch требует --apply, минимум 30 с, без --keep-local")
        print("Обычные файлы без шифрования. Используйте только доверенные папки.")
        while True:
            result = cycle()
            if result or not a.watch:
                return 1 if result else 0
            time.sleep(a.watch)
    except (OSError, ValueError, EOFError, RuntimeError, subprocess.SubprocessError) as e:
        print("Ошибка", e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
