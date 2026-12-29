"""Exercise the real collector and compare exports from distinct local writers."""
from datetime import datetime, timedelta, timezone
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import zipfile
from support import VERSION
from build import compile_manager
from pair_logs import FUSE_OPS, STORY_MAPS, compare, parse, read_export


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
            filename.write_text(row + "\n", encoding="ascii")
            load = (f"waitguest: {mission} load=20 waiting" if is_host else
                    f"sync: guest load confirmed epoch=20 pid=456 map={mission}")
            hud = ("sync: hud_apply epoch=20 seq=1 target=2 obj=-2 markers=-1 "
                   "mirrored=-1 pending=-1 ambiguous=-1 revision=5")
            observation = "" if is_host else f"[ 4 ms t123] {hud}\n"
            (root / "foc_coop.log").write_text(
                f"[ 0 ms t123] partyui: build {header}\n"
                f"[ 1 ms t123] {load}\n"
                f"[ 1 ms t123] waitguest: game replaced load=20 map={mission}\n"
                "[ 1 ms t123] waitguest: controller replaced load=20\n"
                "[ 1 ms t123] waitguest: Steam roster confirmed load=20 members=2\n"
                "[ 1 ms t123] ready: waiting for PlayerID, Steam load ack epoch=20\n"
                "[ 1 ms t123] sync: drop=wrong_map seq=3\n"
                "[ 1 ms t123] activity: inventory event=SeqEvent_PickupStatusChange epoch=20 seq=1 roster=2 crates=1 classReady=1\n"
                "[ 1 ms t123] activity: equipment role=host index=0 epoch=20 seq=2 local=1 pawn=1 weapon=none actions=4 scene=0\n"
                "[ 1 ms t123] hudscan: no local controller\n"
                "[ 1 ms t123] sync: audit=solo_preview seq=77 epoch=0 release=0 obj=-2 markers=-2 "
                "actions=-1 chapter=-1 anim=-1 counts=0,0,0,0,0,0 bytes=128 attemptedMask=0 acceptedMask=0\n"
                "[ 1 ms t123] hudscan: myHUD null\n"
                "[ 1 ms t123] hudscan: myHUD A0B0C0D0 secret\n"
                "[ 1 ms t123] hudscan: +0x40 -> A0B0C0D0 secret (class Movie)\n"
                "[ 1 ms t123] hudscan: tokens secret\n"
                "[ 1 ms t123] autorestart: Enter on the Load Checkpoint confirmation\n"
                "[ 1 ms t123] guard: LookInversionTutorial remote controller has no dialog owner, completing action\n"
                "[ 2 ms t123] guard: do not export a secret\n"
                "[ 2 ms t123] sync: token=secret\n"
                "[ 2 ms t123] sync: player_name=secret\n"
                "[ 2 ms t123] activity: api-key=secret\n"
                "[ 2 ms t123] activity: steam_id=secret\n"
                "[ 2 ms t123] activity: (access_token=secret)\n"
                '[ 2 ms t123] activity: {"password":"secret"}\n'
                "[ 2 ms t123] trace: secret@example.com\n"
                "[ 2 ms t123] sync: objective Cookie: secret\n"
                "[ 2 ms t123] partyui: build invalid secret\n"
                "[ 2 ms t123] lobby: host started name=secret\n"
                "[ 2 ms t123] sync: audit=guest_accepted seq=5 epoch=20 extra=secret\n"
                f"[ 2 ms t123] {hud} extra=secret\n"
                f"[ 2 ms t123] {hud.replace('seq=1', 'seq=0')}\n"
                f"[ 2 ms t123] {hud.replace('revision=5', 'revision=3000000000')}\n"
                f"[ 3 ms t123] sync: audit={tag} seq=1 epoch=20 release=20 "
                "obj=2 markers=2 actions=7 chapter=1 anim=1 counts=0,0,0,0,0,0 bytes=512 attemptedMask=3 acceptedMask=1\n"
                f"{observation}",
                encoding="utf-8",
            )
            output = root / role
            output.mkdir()
            subprocess.run([exe, "--export", root, output], check=True)
            path = next(output.glob("*.zip"))
            files = read_export(path)
            team = files["team.log"].decode("utf-8-sig").splitlines()
            assert team == [row.replace(f" session={writer}", "")], team
            assert b"Team rows: 1" in files["session.txt"]
            assert f"Game variant: {header}".encode() in files["session.txt"]
            assert f"Relay marker: {VERSION}".encode() in files["session.txt"]
            assert b"secret" not in files["game.log"]
            assert b"A0B0C0D0" not in files["game.log"]
            assert files["game.log"].count(b"sync: hud_apply") == int(not is_host)
            assert files["game.log"].count(b"sync: audit=solo_preview") == 1
            with zipfile.ZipFile(path) as archive:
                assert (b"HUD" in archive.read("summary.txt")) == (not is_host)
            exports[role] = parse(files, role)
            if is_host:
                # Whole rows can disappear without producing a partial final line.
                missing = parse({**files, "team.log": b""}, role)
                assert "team_row_count_mismatch" in missing.warnings
                filename.write_text("\n".join((
                    row, row.replace(f"player={player}", "player=3"), row.replace(run, "bad"),
                    row.replace(f"part={player}", "part=7"), row + " extra",
                    row + " epoch=0 seq=1 release=1 obj=1 markers=2 actions=7 flags=1",
                    row + " epoch=20 seq=2147483648 release=1 obj=1 markers=2 actions=7 flags=1",
                    row + " epoch=20 seq=1 release=1 obj=200 markers=2 actions=7 flags=1",
                    row + " epoch=20 seq=1 release=1 obj=1 markers=65 actions=7 flags=1",
                    row + " epoch=20 seq=1 release=1 obj=1 markers=2 actions=256 flags=1",
                    row.replace("tx=42", "tx=4294967296"),
                )) + "\n", encoding="ascii")
                damaged = root / "malformed"
                damaged.mkdir()
                subprocess.run([exe, "--export", root, damaged], check=True, timeout=60)
                partial = read_export(next(damaged.glob("*.zip")))
                assert partial["team.log"] == files["team.log"]
                assert "team_samples_incomplete" in parse(partial, role).warnings
            filename.unlink()
        report = compare(exports["host"], exports["guest"], 1)
        assert report["correlation"] == "shared_session" and run not in str(report)
        assert compare(parse(partial, "host"), exports["guest"], 1)["correlation"] == "candidate"
        assert report["epochs"][0]["status"] == "confirmed_key"
        assert report["builds"] == {"host": [header], "guest": [header]}
        assert report["epochs"][0]["equal"] == 1
        applied = report["epochs"][0]["guest_hud_apply"]
        assert applied["with_logged_accept"] == 1 and applied["objective_unknown"] == 1
        assert applied["objective_matches"] == 0 and applied["objective_differences"] == 0
        assert report["events"]["host"]["counts"]["tutorial_crash_guard"] == 1
        assert report["epochs"][0]["event_observations"]["host"]["same_map_game_replaced"] == 1
        assert report["epochs"][0]["event_observations"]["host"]["controller_replaced"] == 1
        assert report["events"]["host"]["counts"]["checkpoint_input"] == 1
        recent = report["events"]["host"]["recent_by_type"]
        assert report["events"]["host"]["counts"]["hud"] == 4
        assert recent["load_roster"][0]["members"] == 2 and recent["load_wait_player_id"][0]["epoch"] == 20
        assert recent["wrong_map"][0]["seq"] == 3 and recent["wrong_map"][0]["epoch"] is None
        assert recent["inventory"][0]["crates"] == 1 and recent["equipment"][0]["actions"] == 4
        assert "checkpoint_restart" not in report["events"]["host"]["counts"]
        print("PASS: host + local0 export, shared run, private field filtering and paired report")

        # Only known labels should survive the raw-to-ZIP and ZIP-to-report boundary.
        # Exercise scalar rows, projected rows with real name-bearing fields and
        # a partial final write. Never use a real player, log or installation.
        output = root / "projection"
        output.mkdir()
        valid = [
            "partyui: build 1.0.9 Dev Campaign",
            "lobby: created (private, max 4, no password)",
            "sync: markers mirrored=1 pending=2 total=3 revision=4",
            "sync: markers mirrored=1 pending=2 total=3 revision=4 actor=1 type=0 ambiguous=1",
            "activity: fuse mode=guest epoch=21 seq=3 index=0 local=1 pawn=1 carried=1 fields=1",
            "activity: fuse_scan mode=host epoch=21 boxes=2 hidden=1 instances=1 at_limit=0",
            f"waitguest: full party respawn, renewing checkpoint barrier load=21 map={mission}",
            "waitguest: host released load=21 ready=1/1",
            "waitguest: abort load=21 ready=0/1 peers=1 controllers=1 missing=2,-1,-1 (unknown=-1)",
            "title: guest shows chapter 2 (seq 3)",
            "title: guest requested chapter 2 on active HUD (seq 3)",
            "rally: recovered slot index=1",
            "sync: objective -> 7",
        ] + [f"waitguest: {m} load=21 waiting for 1 guests (max 30 s)" for m in STORY_MAPS] + [
            f"activity: fuse_op mode=host epoch=21 seq=3 baseline=0 op={op} count=2 watch=1"
            for op in sorted(FUSE_OPS)]
        project = {
            f"sync: guest load confirmed epoch=21 pid=456 map={mission}":
                f"sync: guest load confirmed epoch=21 map={mission}",
            "sync: objective -> 8 'NickObjective'": "sync: objective -> 8",
            "activity: equipment role=host index=0 epoch=21 seq=3 local=1 pawn=1 weapon=NickWeapon actions=4 scene=0":
                "activity: equipment role=host index=0 epoch=21 seq=3 local=1 pawn=1 weapon=present actions=4 scene=0",
            "trace-chg: remote pc=NickController pawn=NickPawn(idle) at 1,2,3 vel 4,5,6 rot 7,8 view 9,10 "
            "-> NickView hp=9 downed=1 hidden=0 cine=1 matanim=-1 desync=0":
                "trace-chg: remote at 1,2,3 vel 4,5,6 rot 7,8 view 9,10 hp=9 downed=1 hidden=0 cine=1 matanim=-1 desync=0",
            "EXCEPTION c0000005 at 01234567 in D:\\NickPath\\NickFile.dll (base ABCDEF01)":
                "exception c0000005 other",
            f"lobby: host started (1|{mission}) -> open 127.0.0.1:7777?Name=NickCommand":
                f"lobby: host started (1|{mission})",
            "kmirror: host op=NickOp input=1 attemptedMask=2 acceptedMask=2":
                "kmirror: host input=1 attemptedMask=2 acceptedMask=2",
            "rescue: pawn ABCDEF01 fell 4 s, 1000 uu below ABCDEF02": "rescue: fell 4 s",
            "tp: rescue guest ABCDEF01 (1,2,3) -> (4,5,6), host ABCDEF02 (1,2,3) dist 100 OK":
                "tp: rescue dist 100 OK",
        }
        rejected = ["lobby: peer nickname=NickName", "lobby: created (private, max 4) NickFreeform",
                    "sync: player=NickPlayer", "activity: fuse_op epoch=21 seq=3 user=NickUser",
                    "activity: fuse_op epoch=21 seq=3 op=SeqAct_GiveInventory_100 NickSuffix",
                    "activity: fuse_op mode=host epoch=21 seq=3 baseline=0 op=SeqAct_GiveInventory_Nick count=2 watch=1",
                    "sync: guest load confirmed epoch=21 pid=1 map=L01_NickLoad",
                    "lobby: host started (1|L01_NickName)", "waitguest: L01_NickWait load=21 waiting",
                    "sync: objective NickObj", "lobby: state=hosting: NickState",
                    "trace: remote NickTrace", "sync: drop=wrong_map seq=3\rNickOverwrite",
                    "lobby: mission acknowledged 1|L01_NickMission"]
        rows = valid + list(project) + rejected + [row+" NickSuffix" for row in valid]
        content = "".join(f"[ {n} ms t1] {line}\n" for n, line in enumerate(rows))
        content += "[ 99999999999999999 ms t1] sync: drop=wrong_map seq=1\n[ 99 ms t1] sync: objective -> 999"
        (root / "foc_coop.log").write_bytes(content.encode("utf-8"))
        subprocess.run([exe, "--export", root, output], check=True, timeout=60)
        path = next(output.glob("*.zip"))
        with zipfile.ZipFile(path) as archive:
            all_data = b"\n".join(archive.read(k) for k in archive.namelist())
            for secret in (b"Nick", b"127.0.0.1", b"pid=", b"ABCDEF", b"99999999999999999"):
                assert secret not in all_data, secret
            lines = archive.read("game.log").decode("utf-8").splitlines()
            assert lines[-1] == "incomplete final line"
            assert [line.split("ms ", 1)[1] for line in lines[:-1]] == valid + list(project.values())
        print("PASS: fixed story/fuse labels, legacy rows, projected telemetry, suffix and partial-write privacy")

        # A long run should retain its last complete event and build marker.
        # Never turn a write in progress into a valid event or a shared label.
        output = root / "long"
        output.mkdir()
        writer = "20261229-110000-12"
        now = datetime.now(timezone.utc)
        future = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        local = now.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        (current / "relay.log").write_text(f"==== {local} FoCRelay join\nstate: creating lobby\n"
                                           f"mission published: 1|{mission} port 7800\n"
                                           "mission published: 2|L01_NickInMap port 7801\n"
                                           "mission: peer socket error 99999999999999999\n"
                                           f"==== {future} FoCRelay join\nstate: Steam offline\n")
        sample = (f" session={writer} run={run} player=1 part=1 tx=23 rx=17 steamDrops=1 "
                  "localDrops=0 chapter=1 mission=2 loaded=1 epoch=109 seq={seq} "
                  "release=1 obj=-1 markers=2 actions=7 flags=3")
        team = [stamp.strftime("%Y-%m-%dT%H:%M:%SZ") + sample.format(seq=seq)
                for stamp, seq in [(now, 21), (now-timedelta(seconds=1), 20), (now, 22)]]
        (current / f"FoC-{writer}-slot1-1.log").write_bytes("\r\n".join(team).encode("ascii"))
        # A successor can take the same slot within one UTC second. Parts
        # sort lexically as 10, 9. Two local writers cannot be ordered by part.
        other = "20261229-110000-13"
        for slot, owner, part, seq in [(2, writer, 10, 42), (2, writer, 9, 41),
                                       (3, writer, 1, 51), (3, other, 2, 52)]:
            path = current / f"FoC-{owner}-slot{slot}-{part}.log"
            row = (team[0].replace(writer, owner).replace("player=1", f"player={slot}")
                   .replace("part=1", f"part={part}").replace("seq=21", f"seq={seq}"))
            path.write_text(row + "\n", encoding="ascii")
        with (root / "foc_coop.log").open("wb") as stream:
            stream.write(f"[ 0 ms t123] partyui: build {VERSION}\r\n".encode("ascii"))
            stream.write(b"[ 0 ms t123] lobby: created\n")
            row = b"[ 1 ms t123] trace: " + b"box "*980 + b"\r\n"
            for _ in range(4520):
                stream.write(row)
            stream.write(b"[ 3 ms t123] activity: fuse_op mode=host epoch=109 seq=23 baseline=0 op=SeqAct_Gate_7412 count=1 watch=1\n"
                         b"[ 4 ms t123] activity: fuse_op mode=host epoch=109 seq=24 baseline=0 op=SeqAct_Gate_7412 count=2 watch=1")
        os.utime(root / "foc_coop.log", (now.timestamp(), now.timestamp()))
        subprocess.run([exe, "--export", root, output], check=True, timeout=60)
        path = next(output.glob("*.zip"))
        files = read_export(path)
        host = parse(files, "host")
        assert host.builds == {VERSION}
        assert "event_count_mismatch" not in host.warnings
        assert {"collector_limit_reached", "unterminated_final_line", "team_samples_incomplete"} <= set(host.warnings)
        assert b"seq=23" in files["game.log"] and b"seq=24" not in files["game.log"]
        assert b"seq=22" not in files["team.log"] and b"session=" not in files["team.log"]
        with zipfile.ZipFile(path) as archive:
            summary = archive.read("summary.txt")
            assert b"109/21" in summary and b"109/20" not in summary
            assert b"109/42" in summary and b"109/41" not in summary
            assert b"109/51" not in summary and b"109/52" not in summary
            assert b"ambiguous last sample" in summary or "последний замер неоднозначен".encode() in summary
            assert writer.encode() not in summary and other.encode() not in summary
            network = archive.read("network.log")
            assert b"creating lobby" in network and b"Steam offline" not in network
            assert f"mission published: 1|{mission} port 7800".encode() in network
            assert b"NickInMap" not in network and b"99999999999999999" not in network
        print("PASS: bounded tail, incomplete capture warning, latest slot sample and relay window")


if __name__ == "__main__":
    test_logs_build(*sys.argv[1:])
