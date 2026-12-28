"""Verify the owned panel's action bytes and geometry without a game movie."""
from unittest.mock import patch

from foc_panel import Asm, fn, op, short
from menu_vm import State, decode
import native_panel as panel
from test_native_panel import Session, play_path, verify


def decode_actions(assembler, actions):
    pool = op(136, assembler.bytes())
    return decode(pool + actions, 0, len(pool + actions))


def stub_functions(*names):
    assembler = Asm(op(136, short(0)), 0)
    return decode_actions(assembler, b"".join(assembler.p(name) + fn(assembler.p(None) + op(62)) for name in names))


class SyntheticSession(Session):
    def __init__(self, programs, ru, coop=True):
        State.__init__(self, ru, coop, *programs)
        self.screen["chapterInfo"] = "chapterInfo"
        self.me["String"] = "String"
        self.preview = []
        self.attach_panel()

    def choose(self, index, stale=False):
        self.screen["mapList_mc"]["selectedIndex"] = index
        if not stale:
            self.invoke(self.panel, "selectChapter", [])


def verify_layout():
    actual = {}
    sizes = {}
    original_place, original_edit = panel.place, panel.edit

    def place(sid, depth, x, y, name=""):
        if name:
            actual[name] = (sid, x, y)
        return original_place(sid, depth, x, y, name)

    def edit(sid, width, height, *args):
        sizes[sid] = (width, height)
        return original_edit(sid, width, height, *args)

    with patch.object(panel, "place", place), patch.object(panel, "edit", edit):
        panel.layout()

    buttons = {635: (280, 49), 642: sizes[641], 646: sizes[645], 651: sizes[650]}
    for band in (
        ("enter", "join", "cancel", "logs", "version", "status", "hint"),
        ("confirm", "join", "cancel", "logs", "version", "status", "hint"),
    ):
        rects = []
        for name in band:
            sid, x, y = actual[name]
            if name == "cancel" and "confirm" in band:
                y = actual["confirm"][2]
            width, height = buttons[sid] if sid in buttons else sizes[sid]
            rect = (x, y, x + width, y + height)
            assert 0 <= x < rect[2] <= 314 and 0 <= y < rect[3] <= 496, name
            for other, (x0, y0, x1, y1) in rects:
                assert x >= x1 or rect[2] <= x0 or y >= y1 or rect[3] <= y0, (name, other)
            rects.append((name, rect))


def main(native=None):
    assembler = Asm(op(136, short(0)), 0)
    body = panel.panel_actions(assembler)
    programs = (
        stub_functions("onCoopSelected", "invokeCoop", "openCoop"),
        stub_functions("launchMap", "invokeLoadCampaign", "initiateLoadCampaignWaitForLogin"),
        decode(body, 0, len(body)),
    )
    verify_layout()
    for ru in (False, True):
        verify(programs, ru, session=SyntheticSession)
        session = SyntheticSession(programs, ru)
        session.poll(1, count=2, slot=1, nick="СверхдлинныйНик!")
        assert session.values()["who1"] == "СверхдлинныйНик!"
        field = session.panel["who1"]
        field["textWidth"] = 260
        session.frame(50)
        assert 80 < field["_xscale"] < 100
        field["textWidth"] = 120
        session.frame(50)
        assert field["_xscale"] == 100
        session.screen["gameDifficulty"] = 2
        session.choose(0)
        session.frame(50)
        assert session.values()["status"] == ("ГЛАВА 1  ТЯЖЕЛО" if ru else "CHAPTER 1  HARD")
        assert session.panel["cancel"]["_y"] == 377
        for name in ("confirm", "cancel", "join", "logs"):
            session.invoke(session.panel[name], "onSetFocus", [])
            assert session.panel[name]["caption"]["textColor"] == 0xBBFFFF
            session.invoke(session.panel[name], "onKillFocus", [])
            assert session.panel[name]["glow"]["_alpha"] == 0
    print("PASS: RU/EN panel commands, difficulty, Cyrillic, focus and non-overlapping panel controls")
    if native is not None:
        play_path(programs, native, session=SyntheticSession)


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
