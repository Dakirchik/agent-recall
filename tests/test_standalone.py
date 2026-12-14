import importlib.util
import pytest
pytest.importorskip('cryptography')
from pathlib import Path


def test_standalone_launcher(tmp_path, monkeypatch, capsys):
    file = Path(__file__).resolve().parents[1] / "StartRelay.py"
    spec = importlib.util.spec_from_file_location("launcher", file)
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    assert app.CONFIG.name == "agent-recall.json"
    app.CONFIG = tmp_path / "settings.json"
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setenv("DAKIR_RELAY_PASSWORD", "test-local-passphrase")
    monkeypatch.setenv("AGENT_RECALL_HOME", str(tmp_path / "brain"))
    monkeypatch.setenv("SKILLPANTRY_HOME", str(tmp_path / "skills"))
    monkeypatch.setenv("BRAIN_CONFIG", str(tmp_path / "test.toml"))
    (tmp_path / "test.toml").write_text('db_path="' + (tmp_path / "db/brain.db").as_posix() + '"\n[codex]\ndirs=[]\n', encoding="utf-8")
    answers = iter(["1", str(store), "-", "main", "t", "1", "1", "", "1", "0"])
    (tmp_path / "vault").mkdir()
    monkeypatch.setattr("builtins.input", lambda label: next(answers))
    app.start()
    text = capsys.readouterr().out
    assert "Agent Recall" in text and "Готово" in text
    assert not list(store.iterdir())
