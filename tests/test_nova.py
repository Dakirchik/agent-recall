from agent_recall.tui import header, nova, strip_ansi, width


def test_nova_header_and_selection(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert "48;2;255;176;32" in nova("item", "current")
    for cols in (18, 36, 90):
        row = strip_ansi(header("Title", "Поиск", cols)[0])
        assert width(row) == cols
        assert ("Built by DAKIR" in row) == (cols == 90)
    monkeypatch.setenv("NO_COLOR", "1")
    assert "48;2" not in nova("item", "current")
    assert strip_ansi(nova("item", "current")) == "item"

def test_brand_profiles(monkeypatch):
    from io import StringIO
    import webbrowser
    from agent_recall.app import Term, dakir_profiles
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url) or True)
    for keys in (["esc"], ["enter"], ["down", "enter"], ["down", "down", "enter"]):
        dakir_profiles(Term(keys, out=StringIO(), size=(88, 24)))
    assert opened == ["https://github.com/Dakirchik", "https://habr.com/ru/users/Dakirchik/"]


def test_canvas_themes(monkeypatch):
    from io import StringIO
    from agent_recall.tui import Term, style, GREEN
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLORTERM", "truecolor")
    for mode, bg, success in [("dark", "16;14;24", "116;223;188"), ("light", "252;251;255", "0;103;72")]:
        monkeypatch.setenv("DAKIR_THEME", mode)
        out = StringIO()
        Term([], out, (36, 2)).draw([style("OK", GREEN)])
        assert "48;2;" + bg in out.getvalue()
        assert "38;2;" + success in out.getvalue()
    monkeypatch.setenv("NO_COLOR", "")
    assert "38;2" not in style("OK", GREEN)

def test_home_shortcuts(monkeypatch):
    from io import StringIO
    from agent_recall.tui import Item, Term, select
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("DAKIR_THEME", "dark")
    t = Term(["t", "d"], StringIO(), (48, 16))
    assert select(t, [Item("other", "Other"), Item("dakir", "About")]).keys == ["dakir"]
    assert "48;2;252;251;255" in t.out.getvalue()
    assert "D · DAKIR" in t.out.getvalue()
