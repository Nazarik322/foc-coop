"""Verify the owned panel's action bytes and geometry without a game movie."""
from unittest.mock import patch
from struct import unpack_from

from support import VERSION
from avm1 import Asm, fn, op, short
from menu_vm import State, calls, decode
import native_panel as panel
from panel_session import Session, play_path, verify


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

    buttons = {635: (280, 49), 642: (134,30), 646: (112,25), 651: (134,30)}
    for sid, (width,height) in buttons.items():
        cw,ch=sizes[632 if sid==635 else sid-1]
        assert cw<=width and ch+(8 if sid==635 else 4)<=height, sid
    for band in (
        ("enter", "join", "logs", "version", "status", "hint"),
        ("enter", "join", "cancel", "logs", "version", "status", "hint"),
        ("confirm", "join", "cancel", "logs", "version", "status", "hint"),
    ):
        rects = []
        for name in band:
            sid, x, y = actual[name]
            if name == "cancel" and "confirm" in band:
                y = actual["confirm"][2]
            if name == "join" and ("confirm" in band or "cancel" not in band):
                x = panel.SECONDARY_CENTER
            width, height = buttons[sid] if sid in buttons else sizes[sid]
            rect = (x, y, x + width, y + height)
            assert 0 <= x < rect[2] <= 314 and 0 <= y < rect[3] <= 496, name
            for other, (x0, y0, x1, y1) in rects:
                assert x >= x1 or rect[2] <= x0 or y >= y1 or rect[3] <= y0, (name, other)
            rects.append((name, rect))


def verify_transitions(programs, ru):
    cases = []
    def check(ok, symptom):
        if not ok:
            cases.append(symptom)

    def host():
        s = SyntheticSession(programs, ru)
        s.poll(1, count=2, slot=1, nick="Игрок", ready=1, ping=33)
        return s

    s = host()
    s.choose(0)
    s.frame(5)
    s.screen["mapAvailabilityArr"][0] = "locked"
    s.press("confirm")
    check(s.poll(1, 2) == 4100, "locked chapter confirmed")
    s = host()
    s.choose(0)
    s.screen["mapAvailabilityArr"][1] = "locked"
    s.choose(1)
    s.frame(5)
    check(not s.panel["confirm"]["_visible"] and not s.panel["candidate"], "locked selection kept previous chapter")
    s = host()
    s.poll(1, 1)
    s.poll(1, 2)
    check(s.values()["who1"] != "Игрок" and "33" not in s.values()["role1"], "new player inherited a name or latency")
    s.poll(1, 2, slot=1, nick="Друг", ready=1, ping=40)
    s.poll(0)
    s.poll(1, 2)
    check(s.values()["who1"] != "Друг" and "40" not in s.values()["role1"], "new lobby inherited a roster")
    s = host()
    s.poll(1, 2, 1, failed=-4)
    check(not s.panel["slot2"]["_visible"], "completed session still advertises invitations")
    s.press("slot2")
    check(s.poll(1, 2) == 4100, "completed session accepted a hidden command")
    s.frame(2501)
    check(not s.panel["slot1"]["_visible"] and not s.panel["count"]["text"], "unresponsive lobby kept player controls")
    s.poll(8, failed=1)
    check(not s.values()["hint"].rstrip().endswith(":"), "timeout with empty player list")
    s.poll(7, pending=1, slot=2, nick="Имя друга")
    check(s.values()["hint"].endswith("Имя друга"), "inviter missing from confirmation")
    s.poll(7)
    check("Имя друга" not in s.values()["hint"], "stale inviter after expiry")
    s = host()
    s.poll(1, 2, 1)
    button = s.panel["enter"]
    s.invoke(button, "onRollOver", [])
    s.invoke(button, "onSetFocus", [])
    s.invoke(button, "onRollOut", [])
    check(button["glow"]["_alpha"] == 100, "pointer exit hid keyboard focus")
    s.invoke(button, "onRollOver", [])
    s.invoke(button, "onKillFocus", [])
    check(button["glow"]["_alpha"] == 100, "keyboard blur hid pointer hover")
    s.invoke(button, "onRollOver", [])
    s.poll(1, 2, 1, play=0)
    check(not button["enabled"] and not button["glow"]["_alpha"], "disabled play kept its glow")
    slot = s.panel["slot1"]
    if "onSetFocus" in slot and "onKillFocus" in slot:
        s.invoke(slot, "onSetFocus", [])
        check(slot["_alpha"] > 0, "no slot focus indication")
        s.invoke(slot, "onKillFocus", [])
        check(slot["_alpha"] == 0, "stuck slot focus")
    else:
        check(False, "no slot focus handlers")
    s.poll(1, 2, 1, difficulty=3)
    check("3" in s.values()["status"], "fourth difficulty indistinguishable from unknown")
    s.poll(5, 2, 1, slot=1, nick="Игрок")
    check(s.values()["who1"] == "Игрок" and s.values()["count"] == "2 / 4", "loading shows an empty squad")
    s = host()
    s.press("logs")
    s.frame(5)
    s.frame(2501)
    s.poll(1, 2)
    s.press("logs")
    check(s.poll(1, 2) == 4100, "old consent survived a loss of contact")
    s = host()
    s.poll(2, 2, 1, ready=1)
    s.panel["enter"]["caption"]["textWidth"] = 268
    s.frame(50)
    check(80 < s.panel["enter"]["caption"].get("_xscale",100) < 100, "caption overflow")
    s.poll(3, failed=-5)
    check(not s.panel["join"]["_visible"], "leave visible before relay started")
    s.poll(3)
    check(s.panel["join"]["_visible"], "cannot leave during connection")
    s.poll(2, 0, 5)
    s.click()
    check(not s.panel["enter"]["enabled"] and s.poll(2, 0, 5)==4100, "guest ready before getting a slot")
    s = host()
    s.press("logs")
    s.poll(1, 2, share=1)
    s.press("logs")
    check(s.poll(1, 2)==4109, "stats stop ignored")
    s.press("logs")
    check(s.poll(1, 2)==4100, "old confirmation reused after stopping stats")
    for key in ("confirm","logs"):
        s=host()
        s.choose(1)
        s.frame(1)
        b=s.panel[key]
        s.invoke(b, "onSetFocus", [])
        s.invoke(b, "onRollOver", [])
        if key=="confirm":
            s.press(key)
            s.poll(1, 2, 2)
        else:
            s.poll(0)
            s.poll(1, 2)
        s.choose(2)
        s.frame(1)
        check(b["_visible"] and not b["glow"]["_alpha"] and not b["focused"], "hidden "+key+" kept focus")
    s=host()
    s.press("logs")
    s.frame(1)
    for _ in range(5):
        s.frame(1100)
        s.poll(1, 2)
    s.frame(251)
    check(not s.panel["confirmLogs"] and s.panel["logs"]["caption"]["text"]==("Статистика" if ru else "Dev Stats"),
          "confirmation did not expire while connected")
    s.choose(0)
    s.frame(1)
    s.screen["gameDifficulty"]=1
    s.frame(1)
    check(s.values()["status"].endswith("СРЕДНЕ" if ru else "NORMAL"), "difficulty update delayed")
    before=calls["instructions"]
    for tick in range(60):
        if tick%10==0:
            s.poll(1, 2)
        else:
            s.frame(13)
    cost=calls["instructions"]-before
    print("steady chapter panel", "RU" if ru else "EN", cost, "instructions / 60 frames")
    check(cost<48000, "unchanged panel reran expensive rendering")
    return cases


def main(native=None):
    blob = panel.compile_panel()
    magic, count, layout, extra, size, badge = unpack_from('<4s5I', blob)
    assert magic == b'FCP1' and len(blob) == 24 + layout + extra + size + badge
    assert blob[24:24+layout] == panel.layout()
    assert blob[-badge:] == panel.badge() and VERSION.encode() in blob[-badge:]
    offset = 24 + layout
    # Reserve the exact inherited indices with synthetic strings. Execute the
    # actual packaged action bytes, including long constant references.
    pool = short(count) + b"x\0" * panel.CHAPTER_CONSTANTS + blob[offset:offset+extra]
    body = op(136, pool) + blob[offset+extra:offset+extra+size]
    programs = (
        stub_functions("onCoopSelected", "invokeCoop", "openCoop"),
        stub_functions("launchMap", "invokeLoadCampaign", "initiateLoadCampaignWaitForLogin"),
        decode(body, 0, len(body)),
    )
    verify_layout()
    problems=[]
    for ru in (False, True):
        problems += verify_transitions(programs,ru)
        verify(programs, ru, session=SyntheticSession)
        session = SyntheticSession(programs, ru)
        session.poll(1, count=2, slot=1, nick="СверхдлинныйНик!")
        assert session.values()["who1"] == "СверхдлинныйНик!"
        assert session.values()["version"] == "FoC Co-op  "+VERSION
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
    for problem in sorted(set(problems)):
        print("FAIL:",problem)
    assert not problems, len(problems)
    print("PASS: RU/EN panel, roster transitions, locks, consent, Cyrillic, independent focus and geometry")
    if native is not None:
        play_path(programs, native, session=SyntheticSession)


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
