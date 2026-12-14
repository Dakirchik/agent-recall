from pathlib import Path
import os, subprocess, json, shutil, uuid
import pytest
pytest.importorskip("cryptography")
from agent_recall.cli import main as brain

@pytest.fixture(autouse=True)
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv("DAKIR_RELAY_PASSWORD","temporarytest012345")
    monkeypatch.setenv("SKILLPANTRY_HOME",str(tmp_path/"pantry"))
    for name in "a b disk usb".split():
        (tmp_path/name).mkdir()

def test_chat(tmp_path):
    p=tmp_path
    tid=str(uuid.uuid4())
    def sync(pc,*args):
        cfg=p/pc/"config.toml"
        cfg.write_text(f'db_path="{(p/pc/"brain.db").as_posix()}"\n[codex]\ndirs=["{(p/pc/"sessions").as_posix()}"]')
        return brain(["--config",str(cfg),"cloud","--store",str(p/"disk"),"--state",str(p/"state"),"--apply",*args])
    f=p/"a/sessions/rollout-demo.jsonl"
    f.parent.mkdir()
    def append(typ,payload):
        with f.open("a") as out:
            print(json.dumps(dict(type=typ,payload=payload,timestamp="2026-10-10T12:00:00Z")),file=out)
    append("session_meta",dict(id=tid,cwd=str(p/"a")))
    append("response_item",dict(type="message",role="user",content="DAKIR test"))
    append("response_item",dict(type="function_call_output",output="private"))
    append("response_item",dict(type="message",role="assistant",content="Hello there"))
    for pc in ["a","b","b"]:
        assert sync(pc)==0
    append("response_item",dict(type="message",role="user",content="Another question"))
    assert sync("a")==sync("b")==0
    import sqlite3
    with sqlite3.connect(p/"b/brain.db") as db:
        assert db.execute("select body from items order by rid").fetchall()==[("DAKIR test",),("Hello there",),("Another question",)]
    if os.getenv("TEST_CODEX"):
        assert sync("b","--open",tid,"--project",str(p/"b"),"--codex-home",str(p/"empty-codex"),"--codex",os.environ["TEST_CODEX"])==0
