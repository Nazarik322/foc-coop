"""Exercise the real collector with a stale relay marker and a newer trace."""
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
from pair_logs import compare, parse, read_export


def test_logs_build():
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework/v4.0.30319/csc.exe"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        exe = root / "FoCLogs.exe"
        subprocess.run([compiler, "/nologo", "/codepage:65001", "/r:System.IO.Compression.dll",
                        "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
                        f"/out:{exe}", Path(__file__).with_name("FoCLogs.cs")], check=True)
        subprocess.run([exe, "--self-test"], check=True)
        relay = root / "foc_relay"
        relay.mkdir()
        (relay / "dev-1.0.8.txt").touch()
        for header, expected in [("1.0.9 Dev Trace", "1.0.9 Dev"), ("invalid", "1.0.8 Dev")]:
            (root / "foc_coop.log").write_text(f"[ 0 ms t123] partyui: build {header}\n")
            output = root / header
            output.mkdir()
            subprocess.run([exe, "--export", root, output], check=True)
            with zipfile.ZipFile(next(output.glob("*.zip"))) as archive:
                lines = archive.read("session.txt").decode("utf-8-sig").splitlines()
            assert f"Mod marker: {expected}" in lines, lines
            assert "Relay marker: 1.0.8 Dev" in lines
            assert ("Game build: unknown" if header == "invalid" else "Game build: 1.0.9 Dev") in lines
        header = "1.0.9 Dev Team Restart-Fuse Test 2"
        exports = {}
        for role, tag in (("host", "host"), ("guest", "guest_accepted")):
            (root / "foc_coop.log").write_text(
                f"[ 0 ms t123] partyui: build {header}\n"
                "[ 1 ms t123] guard: LookInversionTutorial remote controller has no dialog owner, completing action\n"
                "[ 2 ms t123] guard: do not export a secret\n"
                f"[ 3 ms t123] sync: audit={tag} seq=1 epoch=20 release=20 "
                "obj=2 markers=2 actions=7 chapter=1 anim=1 counts=0,0,0,0,0\n",
                encoding="utf-8",
            )
            output = root / role
            output.mkdir()
            subprocess.run([exe, "--export", root, output], check=True)
            files = read_export(next(output.glob("*.zip")))
            assert f"Game variant: {header}".encode() in files["session.txt"]
            assert b"secret" not in files["game.log"]
            exports[role] = parse(files, role)
        report = compare(exports["host"], exports["guest"], 1)
        assert report["builds"] == {"host": [header], "guest": [header]}
        assert report["epochs"][0]["equal"] == 1
        assert report["events"]["host"]["counts"]["tutorial_crash_guard"] == 1
        print("PASS: collector -> paired report, exact Test 2 build and allowlisted guard")


if __name__ == "__main__":
    test_logs_build()
