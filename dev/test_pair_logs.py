"""Verify pair reports with synthetic exports. No live logs are needed."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from pair_logs import compare, main, parse


BUILD = "1.0.9 Dev Team Restart-Fuse Test 2"
SESSION = "20261227-201400-42"
MAP = "L01_TheExodus_BASE_m"


def snapshot(role, seq, markers=2):
    return (f"sync: audit={role} seq={seq} epoch=20 release=20 obj=2 markers={markers} "
            "actions=255 chapter=1 anim=1 counts=0,0,0,0,0 bytes=200 acceptedMask=1\n")


def export(game, session=SESSION, build=BUILD):
    return {"game.log": (f"[ 0 ms t123] partyui: build {build}\n" + game).encode(),
            "team.log": f"session={session}\n".encode() if session else b""}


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
        for secret in (SESSION, "99999999999999999", "pid=456", "t123"):
            self.assertNotIn(secret, report_text)

    def test_conflicts_and_unproven_pairs(self):
        host = parse(export(f"waitguest: {MAP} load=20 waiting\n" + snapshot("host", 10)), "host")
        different = parse(export(snapshot("guest_accepted", 10), "20261227-201400-43"), "guest")
        self.assertEqual(compare(host, different, 0)["correlation"], "blocked")
        guest = parse(export(snapshot("guest_accepted", 10), None, "1.0.9 Dev Trace"), "guest")
        report = compare(host, guest, 0)
        self.assertEqual(report["correlation"], "candidate")
        self.assertIn("different_builds", report["warnings"]["pair"])
        self.assertEqual(report["epochs"][0]["status"], "candidate_key")
        guest = parse(export("sync: guest load confirmed epoch=20 pid=1 map=L02_Other\n"
                             + snapshot("guest_accepted", 10)), "guest")
        self.assertEqual(compare(host, guest, 0)["epochs"][0]["status"], "mission_conflict")

    def test_truncation_and_duplicate_snapshot(self):
        host = parse(export(snapshot("host", 10) + snapshot("host", 10, 4)
                            + snapshot("host", 11).rstrip()), "host")
        guest = parse(export(snapshot("guest_accepted", 10)), "guest")
        row = compare(host, guest, 0)["epochs"][0]
        self.assertEqual(row["incomplete_or_ambiguous"], 1)
        self.assertEqual(row["host_logged"], 1)
        self.assertIn("unterminated_final_line", host.warnings)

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


if __name__ == "__main__":
    unittest.main()
