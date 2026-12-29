"""Exercise the real collector and compare exports from distinct local writers."""
from datetime import datetime, timezone
import sys
from pathlib import Path
import subprocess
import tempfile
import zipfile
from support import VERSION
from build import compile_manager
from pair_logs import compare, parse, read_export


def test_logs_build(manager=None):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        exe = Path(manager).resolve() if manager else compile_manager(root)
        subprocess.run([exe, "--self-test"], check=True, timeout=60)
        relay = root / "foc_relay"
        relay.mkdir()
        (relay / "dev-1.0.9.txt").touch()
        for header, expected in [(VERSION, VERSION), ("invalid", "1.0.9 Dev")]:
            (root / "foc_coop.log").write_text(f"[ 0 ms t123] partyui: build {header}\n")
            output = root / header
            output.mkdir()
            subprocess.run([exe, "--export", root, output], check=True)
            with zipfile.ZipFile(next(output.glob("*.zip"))) as archive:
                lines = archive.read("session.txt").decode("utf-8-sig").splitlines()
            assert f"Mod marker: {expected}" in lines, lines
            assert "Relay marker: 1.0.9 Dev" in lines
            assert ("Game build: unknown" if header == "invalid" else f"Game build: {VERSION}") in lines
        header = VERSION
        current = root / "foc_coop"
        current.mkdir()
        (current / "manifest.txt").write_text(f"FoC Co-op {VERSION}\n", encoding="ascii")
        exports = {}
        run = "a" * 32
        mission = "L01_TheExodus_BASE_m"
        for role, tag in (("host", "host"), ("guest", "guest_accepted")):
            is_host = role == "host"
            writer = "20261229-110000-12" if is_host else "20261229-110003-43"
            slot, player = ("slot1", 1) if is_host else ("local0", 0)
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            row = (f"{stamp} session={writer} run={run} player={player} part={player} "
                   "tx=42 rx=13 steamDrops=0 localDrops=0 chapter=1 mission=2 loaded=1")
            filename = current / f"FoC-{writer}-{slot}-{player}.log"
            filename.write_text("\n".join((
                row, row.replace(f"player={player}", "player=3"), row.replace(run, "bad"),
                row.replace(f"part={player}", "part=7"), row + " extra",
            )) + "\n", encoding="ascii")
            load = (f"waitguest: {mission} load=20 waiting" if is_host else
                    f"sync: guest load confirmed epoch=20 pid=456 map={mission}")
            (root / "foc_coop.log").write_text(
                f"[ 0 ms t123] partyui: build {header}\n"
                f"[ 1 ms t123] {load}\n"
                f"[ 1 ms t123] waitguest: game replaced load=20 map={mission}\n"
                "[ 1 ms t123] autorestart: Enter on the Load Checkpoint confirmation\n"
                "[ 1 ms t123] guard: LookInversionTutorial remote controller has no dialog owner, completing action\n"
                "[ 2 ms t123] guard: do not export a secret\n"
                "[ 2 ms t123] sync: token=secret\n"
                "[ 2 ms t123] sync: objective Cookie: secret\n"
                "[ 2 ms t123] partyui: build invalid secret\n"
                "[ 2 ms t123] lobby: host started name=secret\n"
                f"[ 3 ms t123] sync: audit={tag} seq=1 epoch=20 release=20 "
                "obj=2 markers=2 actions=7 chapter=1 anim=1 counts=0,0,0,0,0,0\n",
                encoding="utf-8",
            )
            output = root / role
            output.mkdir()
            subprocess.run([exe, "--export", root, output], check=True)
            files = read_export(next(output.glob("*.zip")))
            filename.unlink()
            team = files["team.log"].decode("utf-8-sig").splitlines()
            assert team == [row.replace(f" session={writer}", "")], team
            assert f"Game variant: {header}".encode() in files["session.txt"]
            assert f"Relay marker: {VERSION}".encode() in files["session.txt"]
            assert b"secret" not in files["game.log"]
            exports[role] = parse(files, role)
        report = compare(exports["host"], exports["guest"], 1)
        assert report["correlation"] == "shared_session" and run not in str(report)
        assert report["epochs"][0]["status"] == "confirmed_key"
        assert report["builds"] == {"host": [header], "guest": [header]}
        assert report["epochs"][0]["equal"] == 1
        assert report["events"]["host"]["counts"]["tutorial_crash_guard"] == 1
        assert report["epochs"][0]["event_observations"]["host"]["same_map_game_replaced"] == 1
        assert report["events"]["host"]["counts"]["checkpoint_input"] == 1
        assert "checkpoint_restart" not in report["events"]["host"]["counts"]
        print("PASS: host + local0 export, shared run, private field filtering and paired report")


if __name__ == "__main__":
    test_logs_build(*sys.argv[1:])
