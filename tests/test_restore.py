import json
from pathlib import Path
import pytest
from agent_recall import restore as r


def storage(root, files):
    path = root/"DAKIR-Relay/v2/codex/main"
    for name,data in files.items():
        dest = path/"files"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    index = {name:r.relay.revision(r.relay.digest(data),None) for name,data in files.items()}
    (path/"index.json").write_text(json.dumps(index),encoding="utf8")
    return path


def test_discovery(tmp_path):
    a,b = tmp_path/"Yandex.Disk",tmp_path/"usb"
    paths = [storage(root,{"demo":b"x"}) for root in (a,b)]
    assert r.discover([a,a/"DAKIR-Relay",tmp_path/"offline",b])==paths
    copy = r.Copy(paths[0])
    (paths[0]/"files/demo").write_bytes(b"edited")
    with pytest.raises(ValueError):
        copy.read("demo")
    with pytest.raises(ValueError):
        copy.separate(paths[0]/"files")


from agent_recall import device_menu as menu, environment
from agent_recall.tui import Term
import io
import os


def data(tid):
    return json.dumps([dict(id=f"codex:{tid}:1",author="user",body="Hello "+tid,
                            created_at=r.db.to_iso("2026-10-10T12:00:00Z"),
                            cwd="C:/Users/old/Documents/site")],ensure_ascii=False).encode()


def test_restore_archive(tmp_path,monkeypatch):
    path=tmp_path/"db/brain.db"
    disk=tmp_path/"usb"
    storage(disk,{k:data(k) for k in ("alpha","beta")})
    project=tmp_path/"Documents/site"
    project.mkdir(parents=True)
    monkeypatch.setattr(Path,"home",lambda:tmp_path)
    assert r.local_project("C:/Users/old/Documents/site")==project
    assert not r.local_project("C:/Users/old/../other")
    monkeypatch.setattr(menu,"CONFIG",tmp_path/"prefs/config.json")
    monkeypatch.setattr(environment,"detect_codex",lambda:None)
    monkeypatch.setattr(r,"drives",lambda:[disk])
    for end in [
        ["enter", "left", "backspace", "esc"],
        ["backspace", "left", "down", "enter", "enter", "down", "down", "enter", "enter"],
    ]:
        term=Term(keys=["enter","down","enter","enter"]+end,out=io.StringIO(),size=(100,32))
        menu.restore_here(term,{"db_path":str(path)},{})
        if end[0] == "enter":
            assert not path.exists()
    with r.closing(r.db.connect(path)) as conn:
        assert len(list(r.cloud.Chats(conn,path,None).scan()))==2
        conn.execute("UPDATE items SET body='different' WHERE thread_id='beta'")
        conn.commit()
    run,skipped=r.restore_chats(r.Copy(r.discover([disk])[0]),["beta"],path,tmp_path/"state",{},None,None)
    assert skipped==["beta"] and (run/"brain.db").is_file()


def test_batch(tmp_path,monkeypatch):
    ids=["alpha","beta"]
    copy=r.Copy(storage(tmp_path/"usb",{k:data(k) for k in ids}))
    exe=os.environ.get("TEST_CODEX")
    if not exe:
        monkeypatch.setattr(r.cloud.bridge,"install",lambda *a:None)
        monkeypatch.setattr(r.cloud.bridge,"verify",lambda *a:None)
    for _ in range(2):
        run, skipped=r.restore_chats(copy,ids,tmp_path/"db/brain.db",tmp_path/"state",
                                     dict.fromkeys(ids,tmp_path),exe or "codex",tmp_path/"codex")
        assert not skipped
        assert len(json.loads((run/"manifest.json").read_bytes())["threads"])==2
    if exe:
        assert len(list((tmp_path/"codex/sessions").rglob("rollout-*.jsonl")))==2


def test_default_codex_workspace(tmp_path, monkeypatch):
    disk = tmp_path / "usb"
    storage(disk, {"alpha": data("alpha")})
    path = tmp_path / "archive" / "brain.db"
    workspace = tmp_path / "Codex Restored Chats"
    home = tmp_path / "codex"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(home))
    monkeypatch.setattr(menu, "CONFIG", tmp_path / "prefs" / "config.json")
    monkeypatch.setattr(environment, "detect_codex", lambda: "codex")
    monkeypatch.setattr(r, "drives", lambda: [disk])
    installed = []

    def install(manifest, exe, target):
        thread = json.loads(manifest.read_bytes())["threads"][0]
        meta = json.loads(Path(thread["rollout"]).read_text(encoding="utf-8").splitlines()[0])
        installed.append((meta["payload"]["cwd"], target))

    monkeypatch.setattr(r.cloud.bridge, "install", install)
    monkeypatch.setattr(r.cloud.bridge, "verify", lambda *args: None)

    start = ["enter", "down", "enter", "enter"]
    term = Term(keys=start + ["enter", "left", "backspace", "esc"], out=io.StringIO(), size=(100, 32))
    menu.restore_here(term, {"db_path": str(path)}, {})
    assert not workspace.exists()
    assert not path.exists()

    term = Term(keys=start + ["down", "down", "enter", "enter"], out=io.StringIO(), size=(100, 32))
    menu.restore_here(term, {"db_path": str(path)}, {})
    assert workspace.is_dir()
    assert installed == [(str(workspace), home)]
