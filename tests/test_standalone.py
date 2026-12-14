import io
from agent_recall import device_menu as menu
from agent_recall.tui import Term,strip_ansi


def test_native_menu(tmp_path,monkeypatch):
    cfg=tmp_path/"settings.json"
    monkeypatch.setattr(menu,"CONFIG",cfg)
    monkeypatch.setattr(menu.Path,"home",lambda:tmp_path)
    disk=tmp_path/"disk"
    disk.mkdir()
    keys=["enter","enter",*str(disk),"enter","esc"]
    term=Term(keys=keys,out=io.StringIO(),size=(112,35))
    menu.screen(term,None)
    assert menu.folders(menu.json.loads(cfg.read_bytes()))==[str(disk.resolve())]
    assert "disk" in strip_ansi(term.out.getvalue())


def test_menu_from_home(tmp_path,monkeypatch):
    from agent_recall import app
    calls=[]
    monkeypatch.setattr(menu,"screen",lambda t,c:calls.append(1))
    term=Term(keys=["down"]*5+["enter","q"],out=io.StringIO(),size=(112,35))
    from agent_recall.config import load_config
    cfg=load_config(tmp_path/"none.toml")
    cfg["db_path"]=str(tmp_path/"test.db")
    from agent_recall import db
    db.connect(tmp_path/"test.db").close()
    app.App(cfg,term).run()
    assert calls==[1]



def test_choose_one_chat(tmp_path,monkeypatch):
    from agent_recall.config import load_config
    from agent_recall import db
    cfg=load_config(tmp_path/"none.toml")
    cfg["db_path"]=str(tmp_path/"data"/"brain.db")
    cfg["codex"]["dirs"]=[]
    conn=db.connect(cfg["db_path"])
    for tid in ("alpha","beta"):
        db.upsert_items(conn,[dict(id="codex:"+tid+":1",thread_id=tid,source="codex",
            kind="message",body="Example "+tid,author="user",created_at="2026-01-01T10:00:00Z")])
    conn.commit()
    conn.close()
    disk=tmp_path/"disk"
    disk.mkdir()
    monkeypatch.setattr(menu,"CONFIG",tmp_path/"prefs"/"settings.json")
    keys=["enter","enter","down","enter","enter"]
    term=Term(keys=keys,out=io.StringIO(),size=(112,35))
    menu.action(term,cfg,"pick",{"root":str(disk)})
    copies=list((disk/"DAKIR-Relay/v2/codex/main/files").iterdir())
    assert len(copies)==1
    assert "Example" in copies[0].read_text(encoding="utf-8")


def test_confirm_removal(monkeypatch):
    from agent_recall import maintenance as m
    calls=[]
    monkeypatch.setattr(m,"remove",lambda: calls.append(1))
    for keys,expected in [(["enter","esc"],False),(["down","enter"],True)]:
        term=Term(keys=["down","down","enter"]+keys,out=io.StringIO(),size=(112,35))
        assert m.menu(term) is expected
        assert bool(calls) is expected


def test_version_check(monkeypatch):
    from agent_recall import maintenance as m
    monkeypatch.setattr(m.urllib.request,"urlopen",lambda *a,**kw:io.BytesIO(b'{"tag_name":"v9.10.0"}'))
    assert m.latest()==("9.10.0",True)

def test_outgoing_only(tmp_path,monkeypatch):
    from agent_recall import db
    from agent_recall.config import load_config
    cfg=load_config(tmp_path/"none.toml")
    cfg["db_path"]=str(tmp_path/"data"/"brain.db")
    cfg["codex"]["dirs"]=[]
    conn=db.connect(cfg["db_path"])
    db.upsert_items(conn,[dict(id="codex:local:1",thread_id="local",source="codex",kind="message",
                               body="Local",author="user",created_at="2026-01-01T10:00:00Z")])
    conn.commit()
    conn.close()
    disk=tmp_path/"disk"
    root=disk/"DAKIR-Relay/v2/codex/main/files"
    root.mkdir(parents=True)
    (root/"other").write_bytes(b"[]")
    monkeypatch.setattr(menu,"CONFIG",tmp_path/"prefs/settings.json")
    term=Term(keys=["enter","enter","down","enter","enter"],out=io.StringIO(),size=(112,35))
    menu.action(term,cfg,"send",{"root":str(disk)})
    assert (root/"local").exists()
    assert (root/"other").read_bytes()==b"[]"
    conn=db.connect(cfg["db_path"])
    assert conn.execute("select distinct thread_id from items").fetchall()[0][0]=="local"
    conn.close()
