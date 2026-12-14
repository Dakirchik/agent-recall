import io
from agent_recall import tui
from agent_recall import device_menu as menu


def test_action_explanations():
    for width in (72,120):
        out = io.StringIO()
        term = tui.Term(keys=["down","esc"],out=out,size=(width,28))
        menu.device_choice(term,["."],None)
        text = tui.strip_ansi(out.getvalue())
        assert "→" in text
        assert ("│" in text) == (width==120)
        assert term.frames == 2 and len(set(out.getvalue().split("\x1b[H")[1:])) == 2

def test_choices_have_descriptions():
    groups = menu.groups()
    assert len(groups)>=3
    notes = [desc for _,options in groups for _,_,desc in options]
    assert all(notes) and len(notes)==len(set(notes))
