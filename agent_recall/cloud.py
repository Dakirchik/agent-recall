"""Portable Codex text transcripts. No native state databases or tool payloads."""
import json
import logging
import os
import re
import shutil
import uuid
from contextlib import closing
from pathlib import Path
from . import codex_bridge as bridge, db, relay
from .collectors import codex
from .config import expand
from .projects import assign_projects
from .sync import Lock


def register(sub):
    p = sub.add_parser("cloud", help="sync Codex text conversations across devices")
    relay.options(p)
    p.add_argument("--upload-only",action="store_true",help="Только отправить из местного архива")
    p.add_argument("--thread", action="append", help="Ограничить обмен выбранным ID")
    p.add_argument("--list", action="store_true", help="Локальные диалоги Agent Recall")
    p.add_argument("--open", metavar="ID", help="Создать продолжение в Codex из локальной истории")
    p.add_argument("--project", type=Path, help="Папка проекта на этом ПК")
    p.add_argument("--codex", default=shutil.which("codex"))
    p.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser())
    p.set_defaults(fn=command)


class Chats:
    def __init__(self, conn, path, threads):
        self.conn, self.root, self.threads = conn, path.parent, threads

    def allowed(self, name):
        return bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,120}", name)) and (not self.threads or name in self.threads)

    def rows(self, name):
        rows = self.conn.execute("""SELECT id,author,body,created_at,cwd FROM items
            WHERE source='codex' AND kind='message' AND deleted_at IS NULL
            AND author IN ('assistant','user') AND thread_id=? ORDER BY created_at,rid""", (name,))
        return [dict(row) for row in rows]

    def read(self, name):
        rows = self.rows(name)
        return json.dumps(rows, ensure_ascii=False).encode() if rows else None

    def scan(self):
        for row in self.conn.execute("SELECT DISTINCT thread_id FROM items WHERE source='codex' AND kind='message'"):
            name = row[0]
            if name and self.allowed(name) and (data := self.read(name)):
                yield name, relay.digest(data)

    def label(self, name):
        row = self.conn.execute("SELECT body FROM items WHERE source='codex' AND kind='message' AND thread_id=? ORDER BY created_at,rid LIMIT 1",(name,)).fetchone()
        return (" ".join(row[0].split())[:75]+" · "+name[:8]) if row and row[0] else name

    def put(self, name, data, *, commit=True):
        rows = json.loads(data)
        if not isinstance(rows,list) or not rows or any(not isinstance(r,dict) or
                not {"author","id","body","created_at","cwd"}.issubset(r) or
                not isinstance(r["id"],str) for r in rows):
            raise ValueError(f"Не удалось прочитать диалог {name}")
        existing = self.rows(name)
        if rows[:len(existing)] != existing:
            raise ValueError(f"Ветка {name} разошлась. Локальные сообщения сохранены.")
        items = []
        for r in rows[len(existing):]:
            if (r["author"] not in ("user", "assistant") or not isinstance(r["body"], str)
                    or not re.fullmatch("codex:"+re.escape(name)+r":\d+", r["id"])):
                raise ValueError("Недопустимое сообщение")
            items.append(dict(id=r["id"], source="codex", kind="message", thread_id=name,
                              title=r["author"]+": "+r["body"][:100], author=r["author"], body=r["body"],
                              created_at=r["created_at"], cwd=r["cwd"], meta={"relay": True}))
        db.upsert_items(self.conn, items)
        if self.read(name) != data:
            raise ValueError("Проверка импортированных сообщений не прошла")
        if commit:
            self.conn.commit()


def open_chat(a, chats):
    if not a.project or not a.project.is_dir() or not a.codex or not chats.allowed(a.open):
        raise ValueError("Укажите ID, --project и доступный --codex")
    data = chats.read(a.open)
    if not data:
        raise ValueError("Сначала синхронизируйте этот диалог")
    rows = json.loads(data)
    print("Копия диалога", a.open, "· сообщений", len(rows), "→", a.project)
    if not a.apply:
        return
    folder = a.state/"continuations"/thread_id(a.open,data,a.project)
    folder.mkdir(parents=True, exist_ok=True)
    thread = prepare_thread(folder, a.open, data, a.project)
    manifest = folder/"manifest.json"
    relay.atomic(manifest, json.dumps({"threads": [thread]}).encode())
    a.codex_home.mkdir(parents=True, exist_ok=True)
    bridge.install(manifest, a.codex, a.codex_home)
    print(thread["thread_id"], bridge.verify(manifest, a.codex, a.codex_home))


def thread_id(name, data, project):
    return str(uuid.uuid5(bridge.NAMESPACE, "relay:"+name+relay.digest(data)+str(project.resolve())))


def prepare_thread(folder, name, data, project):
    rows = json.loads(data)
    tid = thread_id(name,data,project)
    date = rows[0]["created_at"]
    conversation = {"created_at": date, "chat_messages": [
        {"sender": "human" if m["author"] == "user" else "assistant",
         "text": m["body"], "created_at": m["created_at"]} for m in rows]}
    events = bridge.rollout(conversation, project, tid)
    events[0]["payload"]["originator"] = "agent-recall Codex Relay"
    dest = folder/f"rollout-{bridge._date(date):%Y-%m-%dT%H-%M-%S}-{tid}.jsonl"
    content = "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in events).encode()
    relay.atomic(dest, content)
    return {"thread_id": tid, "title": "[Relay] "+" ".join(rows[0]["body"].split())[:75],
            "rollout": str(dest.resolve()), "created_at": date, "messages": len(rows),
            "sha256": relay.digest(content)}


def command(cfg, a):
    path = expand(cfg["db_path"]).resolve()

    def cycle():
        path.parent.mkdir(parents=True, exist_ok=True)
        with Lock(path.with_name("brain.lock")) as lock:
            if not lock.acquired:
                raise ValueError("Agent Recall уже выполняет синхронизацию")
            with closing(db.connect(path)) as conn:
                chats = Chats(conn, path, a.thread)
                if a.open:
                    return open_chat(a, chats)
                if cfg["codex"]["enabled"]:
                    codex.sync(conn, cfg, logging.getLogger("agent_recall"))
                if a.list:
                    for name, _ in chats.scan():
                        rows = chats.rows(name)
                        print(name, rows[-1]["created_at"], " ".join(rows[0]["body"].split())[:90])
                    return
                result = relay.exchange(a, chats, "codex")
                if a.apply:
                    assign_projects(conn, cfg)
                return result
    if a.list or a.open:
        try:
            return cycle()
        except (ValueError, RuntimeError, OSError) as exc:
            print("Ошибка", exc)
            return 2
    return relay.run(a, cycle)
