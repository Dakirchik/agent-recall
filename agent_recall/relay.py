"""DAKIR Relay. Authenticated immutable objects, revision graph per logical path."""
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from collections import defaultdict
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


class Archive:
    def __init__(self, folders, rel, password, local, complete, apply):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.folders, self.rel, self.objects = folders, rel, {}
        for folder in folders:
            for ext in ("salt","idx","bin"):
                for path in folder.glob("*."+ext):
                    if not re.fullmatch("[0-9a-f]{32}", path.stem):
                        raise ValueError(f"Неизвестный объект {path}")
                    checked(folder, path.name)
                    old = self.objects.setdefault(path.name, path)
                    if old != path and old.read_bytes()!=path.read_bytes():
                        raise ValueError(f"Разные данные для {path.name}")
        salts = [p.stem for p in self.objects.values() if p.suffix==".salt"]
        if len(salts)>1:
            raise ValueError("Независимые архивы. Разведите их по разным каналам.")
        if not salts and (self.objects or not complete or list(local.glob("*.json"))):
            raise ValueError("Для первого запуска подключите все папки. Для повтора нужен исходный архив.")
        salt = salts[0] if salts else os.urandom(16).hex()
        self.base = local/(salt+".json")
        if list(local.glob("*.json")) and not self.base.exists():
            raise ValueError("Канал связан с другим архивом. Проверьте носитель.")
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=2, dklen=32, maxmem=128*1024**2)
        self.aes = AESGCM(key)
        if salts:
            self.read(salt+".salt")
        elif apply:
            self.write(salt+".salt", b"DAKIR")

    def read(self, name):
        from cryptography.exceptions import InvalidTag
        if name not in self.objects:
            raise ValueError(f"Не загружен объект {name}")
        data = self.objects[name].read_bytes()
        try:
            return self.aes.decrypt(data[:12], data[12:], (self.rel+"/"+name).encode())
        except InvalidTag:
            raise ValueError("Неверная парольная фраза или повреждённый архив") from None

    def write(self, name, data):
        nonce = os.urandom(12)
        blob = nonce+self.aes.encrypt(nonce, data, (self.rel+"/"+name).encode())
        for folder in self.folders:
            atomic(folder/name, blob)
        self.objects[name] = self.folders[0]/name

    def replicate(self, apply):
        for folder in self.folders:
            missing = [k for k in self.objects if not (folder/k).exists()]
            if missing:
                print(f"Дослать {len(missing)} объектов → {folder}")
            if apply:
                for k in sorted(missing, key=lambda x:x.endswith(".idx")):
                    self.read(k)
                    atomic(folder/k, self.objects[k].read_bytes())

    def history(self):
        versions, parents = defaultdict(dict), defaultdict(set)
        for obj in self.objects:
            if obj.endswith(".idx"):
                for name, rev, old, sha in json.loads(self.read(obj)):
                    if not safe(name) or not re.fullmatch("[0-9a-f]{32}",rev) or rev+".bin" not in self.objects:
                        raise ValueError("Неполный архив. Дождитесь загрузки всех файлов.")
                    versions[name][rev] = sha
                    parents[name].update(old)
        return versions, parents


def exchange(a, source, kind, password):
    online, complete = locations(a, source.root)
    rel = f"DAKIR-Relay/v1/{kind}/{a.channel}"
    folders = [checked(r, rel) for r in online]
    local = a.state.expanduser().resolve()/kind/a.channel/digest(str(source.root).encode())[:16]
    print(kind, *folders, "запись" if a.apply else "план", sep=" · ")
    archive = Archive(folders, rel, password, local, complete, a.apply)
    previous = json.loads(archive.base.read_bytes()) if archive.base.exists() else {}
    versions, parents = archive.history()
    current = dict(source.scan())
    names = sorted(set(current) | {k for k in versions if source.allowed(k)})
    if len({k.casefold() for k in names}) != len(names):
        raise ValueError("Есть пути, отличающиеся только регистром")
    batch, downloads, conflicts = [], [], []
    for name in names:
        here, before = current.get(name), previous.get(name)
        heads = sorted(versions[name].keys() - parents[name])
        hashes = {versions[name][h] for h in heads}
        if parents[name] - versions[name].keys() or (before and before not in versions[name].values()):
            raise ValueError("Неполная история. Подключите актуальное хранилище.")
        if hashes == {here}:
            previous[name] = here
        elif here is None and before:
            print("Удалено локально, пропуск", name)
        elif here and (not heads or hashes == {before} or name in a.keep_local):
            print("Отправить", name)
            batch.append([name, uuid.uuid4().hex, heads, here])
        elif len(hashes) == 1 and (here is None or here == before):
            print("Получить", name)
            downloads.append((name, heads[0], here))
        else:
            print("Конфликт", name, *heads)
            conflicts.append((name,heads))
    print(f"Отправить {len(batch)} · получить {len(downloads)} · конфликтов {len(conflicts)}")
    archive.replicate(a.apply)
    if not a.apply:
        return len(conflicts)
    for name, heads in conflicts:
        for h in heads:
            atomic(checked(local/"conflicts"/h, name), archive.read(h+".bin"))
    if conflicts:
        print("Копии для сравнения", local/"conflicts")
    for name, h, here in downloads:
        if digest(archive.read(h+".bin")) != versions[name][h]:
            raise ValueError("Ошибка проверки файла")
    for name, rev, _, sha in batch:
        data = source.read(name)
        if data is None or digest(data) != sha:
            raise ValueError(f"Файл изменился {name}")
        archive.write(rev+".bin", data)
        previous[name] = sha
    if batch:
        archive.write(uuid.uuid4().hex+".idx", json.dumps(batch).encode())
    for name, h, here in downloads:
        data = archive.read(h+".bin")
        old = source.read(name)
        if (digest(old) if old is not None else None) != here:
            raise ValueError(f"Файл изменился {name}")
        if old is not None:
            atomic(checked(local/"backups"/h, name), old)
        source.put(name, data)
        previous[name] = versions[name][h]
    atomic(archive.base, json.dumps(previous).encode())
    if a.git and a.git.expanduser().resolve() in online:
        repo = online[0]
        attributes = folders[0]/".gitattributes"
        if not attributes.exists():
            atomic(attributes, b"*.bin binary\n*.idx binary\n*.salt binary\n")
        git(repo, "add", "--", rel)
        if git(repo, "diff", "--cached", "--name-only", "--", rel):
            git(repo, "commit", "-m", "DAKIR encrypted sync", "--", rel)
        if git(repo, "rev-list", "--count", "@{u}..HEAD") != "0":
            git(repo, "push", "origin", "HEAD")
    return len(conflicts)


def run(a, cycle):
    try:
        if a.watch is not None and (a.watch < 30 or not a.apply or a.keep_local):
            raise ValueError("--watch требует --apply, минимум 30 с, без --keep-local")
        password = os.environ.get("DAKIR_RELAY_PASSWORD") or getpass.getpass("Парольная фраза (от 12 символов): ")
        if len(password) < 12:
            raise ValueError("Слишком короткая парольная фраза")
        if a.apply and not os.environ.get("DAKIR_RELAY_PASSWORD") and getpass.getpass("Повторите парольную фразу: ") != password:
            raise ValueError("Пароли не совпадают")
        while True:
            result = cycle(password)
            if result or not a.watch:
                return 1 if result else 0
            time.sleep(a.watch)
    except ImportError as e:
        print(e, "Установите cryptography через python -m pip install cryptography", file=sys.stderr)
        return 2
    except (OSError, ValueError, EOFError, RuntimeError, subprocess.SubprocessError) as e:
        print("Ошибка", e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
