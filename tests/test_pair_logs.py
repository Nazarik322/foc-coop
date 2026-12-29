"""Verify pair reports with synthetic exports. No live logs are needed."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

from support import VERSION
from pair_logs import FUSE_OPS, STORY_MAPS, compare, main, parse, read_export


BUILD = VERSION
SESSION = "20261227-201400-42"
RUN = "a" * 32
MAP = "L01_TheExodus_BASE_m"


def snapshot(role, seq, markers=2):
    return (f"sync: audit={role} seq={seq} epoch=20 release=20 obj=2 markers={markers} "
            "actions=255 chapter=1 anim=1 counts=1,0,0,0,0,1 bytes=200 acceptedMask=1\n")


def team(run=RUN, writer=None, mission=1, epoch=20):
    local = f" session={writer}" if writer else ""
    return (f"2026-12-29T11:00:00Z{local} run={run} player=0 part=0 tx=1 rx=2 "
            f"steamDrops=0 localDrops=0 chapter=1 mission={mission} loaded=1 "
            f"epoch={epoch} seq=10 release=1 obj=1 markers=2 actions=7 flags=0\n").encode()


def export(game, session=RUN, build=BUILD):
    return {"game.log": (f"[ 0 ms t123] partyui: build {build}\n" + game).encode(),
            "team.log": team(session) if session else b""}


class PairLogs(unittest.TestCase):
    def test_confirmed_pair_and_gaps(self):
        host = parse(export(f"waitguest: {MAP} load=20 waiting\n"
                            + snapshot("host", 9) + snapshot("host", 10)
                            + snapshot("host", 11) + snapshot("host", 12)
                            + "activity: fuse mode=host epoch=20 seq=11 local=1 carried=1\n"
                            + "trace: private 99999999999999999\n"), "host")
        guest = parse(export(f"sync: guest load confirmed epoch=20 pid=456 map={MAP}\n"
                             + snapshot("guest_accepted", 10) + snapshot("guest_wait", 11)
                             + snapshot("guest_accepted", 12, 3)), "guest")
        report = compare(host, guest, 10)
        row = report["epochs"][0]
        self.assertEqual(row["status"], "confirmed_key")
        self.assertEqual((row["equal"], row["different"], row["only_host"]), (1, 1, 2))
        self.assertEqual(row["differences"], [{"seq": 12, "fields": {"markers": [2, 3]}}])
        self.assertEqual(row["host_only_inside_guest_seq_window"], 1)
        self.assertEqual(row["host_only_seen_waiting"], 1)
        self.assertEqual(row["event_observations"]["host"]["fuse"], 1)
        report_text = json.dumps(report)
        for secret in (SESSION, RUN, "99999999999999999", "pid=456", "t123"):
            self.assertNotIn(secret, report_text)

    def test_conflicts_and_unproven_pairs(self):
        host = parse(export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 10)), "host")
        different = parse(export(snapshot("guest_accepted", 10), "b"*32), "guest")
        self.assertEqual(compare(host, different, 0)["correlation"], "blocked")
        guest = parse(export(snapshot("guest_accepted", 10), None, "1.0.9 Dev Trace"), "guest")
        report = compare(host, guest, 0)
        self.assertEqual(report["correlation"], "candidate")
        self.assertIn("different_builds", report["warnings"]["pair"])
        self.assertEqual(report["epochs"][0]["status"], "candidate_key")
        guest = parse(export("sync: guest load confirmed epoch=20 pid=1 map=L02a_DefendTheArk_BASE_m\n"
                             + snapshot("guest_accepted", 10)), "guest")
        self.assertEqual(compare(host, guest, 0)["epochs"][0]["status"], "mission_conflict")

    def test_writer_ids_are_local_and_conflicting_run_tags_block(self):
        def with_team(role, writer, labels):
            data = export(snapshot("host" if role == "host" else "guest_accepted", 1), None)
            data["team.log"] = b"".join(team(label, writer) for label in labels)
            return parse(data, role)

        writer2 = "20261227-201405-43"
        host = with_team("host", SESSION, ["invalid"])
        for writer in (SESSION, writer2):
            guest = with_team("guest", writer, ["invalid"])
            self.assertEqual(compare(host, guest, 0)["correlation"], "candidate")
        host = with_team("host", SESSION, ["a"*32])
        for tags, warning in [(["b"*32], "different_sessions"), (["a"*32, "b"*32], "multiple_sessions")]:
            report = compare(host, with_team("guest", writer2, tags), 0)
            self.assertEqual(report["correlation"], "blocked")
            self.assertIn(warning, report["warnings"]["pair"])
            self.assertNotIn("a"*32, json.dumps(report))

    def test_complete_pairs_need_a_shared_anonymous_label_and_same_build(self):
        def result(writer, tags, build=BUILD):
            left = export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 10), tags)
            right = export(f"sync: guest load confirmed epoch=20 map={MAP}\n" +
                           snapshot("guest_accepted", 10), tags, build)
            if writer:
                left["session.txt"] = f"session={SESSION}\n".encode()
                right["session.txt"] = f"session={writer}\n".encode()
            return compare(parse(left, "host"), parse(right, "guest"), 1)

        for writer in (None, SESSION, "20261227-201405-43"):
            untagged = result(writer, None)
            self.assertEqual(untagged["correlation"], "candidate")
            self.assertEqual(untagged["epochs"][0]["status"], "candidate_key")
            self.assertEqual(untagged["epochs"][0]["equal"], 1)
            self.assertEqual(result(writer, RUN)["epochs"][0]["status"], "confirmed_key")
        mismatch = result(None, RUN, "1.0.9")
        self.assertIn("different_builds", mismatch["warnings"]["pair"])
        self.assertEqual(mismatch["epochs"][0]["status"], "candidate_key")

    def test_invalid_relay_progress_or_mixed_build_cannot_confirm_a_run(self):
        guest_data = export(f"sync: guest load confirmed epoch=20 map={MAP}\n" +
                            snapshot("guest_accepted", 10))
        host = parse(export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 10)), "host")
        for field in (b"epoch=0", b"epoch=2147483648", b"seq=0", b"seq=9999999999", b"obj=200",
                      b"obj=-3", b"markers=65", b"markers=-2", b"actions=256", b"actions=-2",
                      b"mission=0", b"tx=4294967296", b"steamDrops=9999999999"):
            key = field.split(b"=")[0]
            row = b" ".join(field if token.startswith(key+b"=") else token for token in team().split(b" "))
            guest = parse({**guest_data, "team.log": row}, "guest")
            self.assertIn("malformed_run_metadata", guest.warnings, field)
            self.assertEqual(compare(host, guest, 1)["epochs"][0]["status"], "candidate_key", field)
        full = (team().replace(b"epoch=20", b"epoch=2147483647").replace(b"seq=10", b"seq=2147483647")
                .replace(b"obj=1", b"obj=199").replace(b"markers=2", b"markers=64")
                .replace(b"actions=7", b"actions=255").replace(b"tx=1", b"tx=4294967295"))
        guest = parse({**guest_data, "team.log": full}, "guest")
        self.assertNotIn("malformed_run_metadata", guest.warnings)
        guest = parse({**guest_data, "session.txt": b"Relay marker: 1.0.9 Dev\n"}, "guest")
        self.assertIn("game_relay_build_mismatch", guest.warnings)
        self.assertEqual(compare(host, guest, 1)["epochs"][0]["status"], "candidate_key")
        old = export(snapshot("guest_accepted", 10), RUN, "1.0.9 Dev Team")
        old["session.txt"] = b"Relay marker: 1.0.9 Dev\n"
        self.assertNotIn("game_relay_build_mismatch", parse(old, "guest").warnings)

    def test_restart_mission_numbers_do_not_cross_load_boundaries(self):
        host, guest = {}, {}
        for files, role in ((host, "host"), (guest, "guest_accepted")):
            load = f"waitguest: {MAP} load=20 waiting" if role == "host" else (
                f"sync: guest load confirmed epoch=20 map={MAP}")
            chunk = load + "\n" + snapshot(role, 10)
            files.update(export(chunk + chunk.replace("load=20", "load=21").replace("epoch=20", "epoch=21")))
        host["team.log"] = team(mission=1) + team(mission=2, epoch=21)
        guest["team.log"] = team(mission=1) + team(mission=3, epoch=21)
        result = compare(parse(host, "host"), parse(guest, "guest"), 1)
        self.assertEqual([row["status"] for row in result["epochs"]], ["confirmed_key", "mission_conflict"])
        self.assertIn("different_mission_numbers", result["warnings"]["pair"])
        self.assertNotIn("equal", result["epochs"][1])
        guest["team.log"] = host["team.log"]
        guest["game.log"] += snapshot("host", 1).encode()
        mixed = compare(parse(host, "host"), parse(guest, "guest"), 1)
        self.assertIn("mixed_snapshot_roles", mixed["warnings"]["guest"])
        self.assertEqual(mixed["epochs"][0]["status"], "candidate_key")

    def test_guest_hud_observations_do_not_imply_delivery_or_rendering(self):
        def hud(epoch, seq, obj, pending=0, ambiguous=0):
            return (f"sync: hud_apply epoch={epoch} seq={seq} target=2 obj={obj} markers=4 "
                    f"mirrored=3 pending={pending} ambiguous={ambiguous} revision=8\n")

        guest_data = (snapshot("guest_accepted", 10) + snapshot("guest_accepted", 11)
                      + snapshot("guest_accepted", 11, 3) + hud(20, 10, 1, 2, 1)
                      + hud(20, 10, 2) + hud(20, 11, -1) + hud(21, 10, -2, -1, -1))
        guest = parse(export(guest_data), "guest")
        host = parse(export(snapshot("host", 10) + snapshot("host", 11)), "host")
        report = compare(host, guest, 1)
        first, restarted = report["epochs"]
        self.assertEqual((first["equal"], first["incomplete_or_ambiguous"]), (1, 1))
        self.assertEqual(first["guest_hud_apply"], {
            "observations": 3, "with_logged_accept": 2, "without_logged_accept": 0,
            "ambiguous_accept": 1, "objective_matches": 1, "objective_differences": 2,
            "objective_unknown": 0, "with_pending_markers": 1, "with_ambiguous_markers": 1,
        })
        self.assertEqual(restarted["status"], "no_shared_sequence")
        self.assertEqual(restarted["guest_hud_apply"]["without_logged_accept"], 1)
        self.assertEqual(restarted["guest_hud_apply"]["objective_unknown"], 1)
        recent = report["events"]["guest"]["recent_by_type"]["hud_apply"]
        self.assertEqual(len(recent), 1)
        self.assertEqual((recent[0]["epoch"], recent[0]["obj"], recent[0]["revision"]), (21, -2, 8))
        self.assertNotIn("render", json.dumps(report))
        invalid = (hud(0, 10, 1) + hud(20, 0, 1) + hud(20, 10, -3) + hud(20, 10, 2147483648)
                   + hud(20, 10, 1).replace("pending=0", "pending=0 pending=1")
                   + hud(20, 10, 1).replace("revision=8", "revision=8 private"))
        malformed = parse(export(invalid), "guest")
        self.assertEqual(malformed.totals["hud_apply"], 0)
        self.assertEqual(malformed.warnings.count("malformed_hud_apply"), 1)

    def test_match_requires_a_common_snapshot_and_a_compatible_build(self):
        host = parse(export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 9)), "host")
        for seq, build, expected in [(10, BUILD, "no_shared_sequence"), (9, "1.0.9", "candidate_key")]:
            guest = parse(export(f"sync: guest load confirmed epoch=20 map={MAP}\n" +
                                 snapshot("guest_accepted", seq), build=build), "guest")
            report = compare(host, guest, 1)
            self.assertEqual(report["epochs"][0]["status"], expected)

    def test_fuse_evidence_and_short_counter_list(self):
        events = ("activity: fuse_op mode=host epoch=20 seq=0 op=SeqAct_GiveInventory_3285 watch=4\n"
                  "activity: fuse mode=host epoch=20 seq=10 index=1 fields=0 carried=-1\n"
                  "activity: fuse_op epoch=20 seq=10 op=SeqAct_GiveInventory_76561198000000000 "
                  "map=L01_76561198000000000\n"
                  "waitguest: L1private@example.com load=20 waiting\n")
        host = parse(export(events+snapshot("host", 10)), "host")
        guest = parse(export(snapshot("guest_accepted", 10).replace("1,0,0,0,0,1", "1,0,0,0,0")), "guest")
        report = compare(host, guest, 5)
        recent = report["events"]["host"]["recent_by_type"]
        self.assertIsNone(recent["fuse_op"][0]["seq"])
        self.assertEqual(recent["fuse_op"][0]["watch"], 4)
        self.assertEqual(recent["fuse"][0]["fields"], 0)
        self.assertEqual(recent["fuse"][0]["carried"], -1)
        self.assertNotIn("private@", json.dumps(report))
        self.assertNotIn("76561198000000000", json.dumps(report))
        self.assertEqual(report["epochs"][0]["incomplete_or_ambiguous"], 1)

    def test_only_known_labels_from_their_actual_events(self):
        events = ("activity: fuse_op epoch=20 seq=3 op=SeqAct_GiveInventory_NickInOp map=L01_NickInMap\n"
                  "waitguest: L01_NickWait load=20 waiting\n"
                  "sync: guest load confirmed epoch=20 pid=1 map=L01_NickLoad\n"
                  f"activity: fuse_op epoch=20 seq=4 op=SeqAct_Gate_7412 map={MAP} NickSuffix\n"
                  f"waitguest: {MAP} load=20 waiting\n")
        audit = snapshot("host", 10).rstrip()+" map=L01_NickAudit\n"
        host = parse(export(events+audit+"activity: fuse_op op=SeqAct_Interp_60"), "host")
        guest = parse(export(f"sync: guest load confirmed epoch=20 map={MAP}\n"+
                             snapshot("guest_accepted", 10)), "guest")
        report = compare(host, guest, 10)
        self.assertNotIn("Nick", json.dumps(report))
        self.assertIn("unterminated_final_line", host.warnings)
        self.assertIn("unrecognized_mission", host.warnings)
        self.assertEqual(report["epochs"][0]["status"], "candidate_key")
        self.assertEqual(report["epochs"][0]["host_missions"], [MAP.lower()])
        ops = report["events"]["host"]["recent_by_type"]["fuse_op"]
        self.assertEqual(len(ops), 2)
        self.assertNotIn("op", ops[0])
        self.assertNotIn("mission", ops[1])
        self.assertEqual(ops[1]["op"], "SeqAct_Gate_7412")
        for mission in STORY_MAPS:
            data = parse(export(f"waitguest: {mission.upper()} load=3 waiting\n"), "host")
            self.assertEqual(data.events["load_wait"][0]["mission"], mission)
        for op in FUSE_OPS:
            data = parse(export(f"activity: fuse_op epoch=3 seq=1 op={op}\n"), "host")
            self.assertEqual(data.events["fuse_op"][0]["op"], op)

    def test_line_fragments_cannot_inject_events_or_run_labels(self):
        for separator in ("\r", "\u2028", "\x00", "\x85"):
            source = export("NickFragment"+separator+snapshot("host", 10)+
                            "activity: fuse_op seq=11\r\nactivity: fuse_op seq=12")
            source["team.log"] = ("NickFragment"+separator).encode()+team(RUN)
            host = parse(source, "host")
            self.assertFalse(host.sessions)
            self.assertFalse(host.snapshots)
            self.assertEqual(host.totals["fuse_op"], 1)
            self.assertIn("malformed_game_record", host.warnings)
            self.assertIn("unterminated_final_line", host.warnings)
            self.assertIn("malformed_team_metadata", host.warnings)
            self.assertNotIn("NickFragment", json.dumps(compare(host, parse(export(""), "guest"), 4)))

    def test_truncation_and_duplicate_snapshot(self):
        host = parse(export(snapshot("host", 10) + snapshot("host", 10, 4)
                            + snapshot("host", 11).rstrip()), "host")
        guest = parse(export(snapshot("guest_accepted", 10)), "guest")
        row = compare(host, guest, 0)["epochs"][0]
        self.assertEqual(row["incomplete_or_ambiguous"], 1)
        self.assertEqual(row["host_logged"], 1)
        self.assertIn("unterminated_final_line", host.warnings)

    def test_partial_or_malformed_run_evidence_does_not_confirm_a_pair(self):
        run = "b" * 32
        line = team(run)
        left = export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 9), None)
        left["team.log"] = line
        host = parse(left, "host")
        for data, metadata in [(line.rstrip(), b""), (f"notes run={run}\n".encode(), b""),
                               (line.rstrip() + b"\r", b""), (line.partition(b"tx=")[0]+b"tx=\n", b""),
                               (line.replace(b"-12-29T", b"-99-29T"), b""),
                               (line + b"bad run=abc\n", b""), (line.rstrip() + b" run=bad\n", b""),
                               (line, b"Game events: 99 / elapsed ms: 8\n"),
                               (line, b"Game events: 1 / elapsed ms:\n"),
                               (line, b"Team rows: 2\n"), (line, b"Team rows: 1\nTeam rows: 1\n"),
                               (line, b"Team rows: unknown\n"),
                               (line, b"Team samples: incomplete\n"), (line, b"Game variant: 1.0.9\n")]:
            right = export(f"sync: guest load confirmed epoch=20 map={MAP}\n" +
                           snapshot("guest_accepted", 9), None)
            right.update({"team.log": data, "session.txt": metadata})
            report = compare(host, parse(right, "guest"), 1)
            self.assertNotEqual(report["epochs"][0]["status"], "confirmed_key")
            self.assertTrue(report["warnings"]["guest"] or report["warnings"]["pair"])
            self.assertNotIn(run, json.dumps(report))

    def test_collector_count_detects_missing_whole_records(self):
        game = b"partyui: build 1.1.1\nactivity: fuse_op seq=2\n"
        markers = (b"limit reached\nincomplete final line\n" * 100)
        metadata = b"Game events: 2 / elapsed ms: 4\nNetwork log: incomplete\n"
        files = {"game.log": game + markers, "session.txt": metadata}
        trace = parse(files, "host")
        self.assertIn("network_log_incomplete", trace.warnings)
        self.assertEqual(trace.warnings.count("collector_limit_reached"), 1)
        self.assertEqual(trace.warnings.count("unterminated_final_line"), 1)
        self.assertNotIn("event_count_mismatch", trace.warnings)
        files["game.log"] = game.splitlines(keepends=True)[0]
        self.assertIn("event_count_mismatch", parse(files, "host").warnings)

    def test_duplicate_fields_and_bounded_event_history(self):
        count = 501
        events = "".join(f"activity: fuse_op mode=host epoch=20 seq={j+1} watch={j+1}\n"
                         for j in range(count))
        invalid = snapshot("host", 9).replace("markers=2", "markers=2 markers=4")
        host = parse(export(events + invalid), "host")
        guest = parse(export(snapshot("guest_accepted", 9)), "guest")
        report = compare(host, guest, 3)
        self.assertEqual(report["epochs"][0]["equal"], 0)
        self.assertEqual(report["epochs"][0]["incomplete_or_ambiguous"], 1)
        self.assertEqual(report["events"]["host"]["counts"]["fuse_op"], count)
        self.assertEqual(report["epochs"][0]["event_observations"]["host"]["fuse_op"], count)
        self.assertEqual([x["watch"] for x in report["events"]["host"]["recent_by_type"]["fuse_op"]],
                         [499, 500, 501])
        self.assertEqual(len(compare(host, guest, 200)["events"]["host"]["recent_by_type"]["fuse_op"]), 200)

    def test_duplicate_members_and_size_budget(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "host.zip"
            with warnings.catch_warnings(), zipfile.ZipFile(path, "w") as archive:
                warnings.simplefilter("ignore", UserWarning)
                archive.writestr("game.log", b"first")
                archive.writestr("game.log", b"second")
            with self.assertRaisesRegex(ValueError, "duplicate_zip_member"):
                read_export(path)
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("game.log", b" " * (16 * 1024 * 1024))
                archive.writestr("team.log", b"1")
            with self.assertRaisesRegex(ValueError, "input_too_large"):
                read_export(path)

    def test_cli_mixed_zip_and_raw_then_corrupt_zip(self):
        with tempfile.TemporaryDirectory() as work:
            host = Path(work) / "host.zip"
            guest = Path(work) / "guest.log"
            with zipfile.ZipFile(host, "w") as archive:
                for member, data in export(snapshot("host", 10)).items():
                    archive.writestr(member, data)
                archive.writestr("../never-read.txt", b"private")
            guest.write_bytes(export(snapshot("guest_accepted", 10))["game.log"])
            output = StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(host), str(guest)]), 0)
            self.assertEqual(json.loads(output.getvalue())["epochs"][0]["equal"], 1)
            host.write_bytes(b"PK damaged")
            output = StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(host), str(guest)]), 2)
            self.assertEqual(json.loads(output.getvalue())["role"], "host")

    def test_bad_compressed_stream_returns_anonymous_cli_error(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "private-filename.zip"
            for codec in (zipfile.ZIP_LZMA, zipfile.ZIP_DEFLATED):
                with zipfile.ZipFile(path, "w", compression=codec) as archive:
                    archive.writestr("game.log", b"activity: fuse_op seq=2\n" * 50)
                data = bytearray(path.read_bytes())
                # First data byte after the local header, name and ZIP-LZMA properties.
                data[30 + len("game.log") + (9 if codec == zipfile.ZIP_LZMA else 0)] ^= 0x77
                path.write_bytes(data)
                output = StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main([str(path), str(path)]), 2)
                self.assertEqual(json.loads(output.getvalue()),
                                 {"error": "unreadable_or_unsupported_export", "role": "host"})


if __name__ == "__main__":
    unittest.main()
