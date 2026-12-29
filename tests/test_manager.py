"""Run the manager only inside throwaway copies of explicit, private fixtures."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

from support import VERSION, vcvars

DRIVER=r"""
using System;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
using System.Diagnostics;
class Driver {
    [STAThread] static int Main(string[] args) {
        string root=Path.GetFullPath(args[1]);
        if(Path.GetFileName(root)!="Mock FoC" || !File.Exists(Path.Combine(root,"test.fixture"))) return 3;
        var assembly=Assembly.LoadFrom(Path.GetFullPath(args[0]));
        var t=assembly.GetType("PlaytestSetup",true);
        using(var form=(Form)Activator.CreateInstance(t,BindingFlags.NonPublic|BindingFlags.Instance,null,new object[]{root},null)) {
            var flags=BindingFlags.Instance|BindingFlags.NonPublic;
            var folder=(TextBox)t.GetField("folder",flags).GetValue(form);
            var status=(Label)t.GetField("status",flags).GetValue(form);
            var button=(Button)t.GetField(args[2],flags).GetValue(form);
            form.ShowInTaskbar=false;
            form.Opacity=0;
            if(folder.Text!=root || !form.Text.EndsWith(args[3])) return 6;
            foreach(Control first in form.Controls) {
                if(!form.ClientRectangle.Contains(first.Bounds))return 7;
                foreach(Control other in form.Controls)
                    if(first!=other && first.Bounds.IntersectsWith(other.Bounds)) return 8;
            }
            form.Show();
            if(folder.Text!=root || !button.Enabled) return 4;
            button.PerformClick();
            var timer=Stopwatch.StartNew();
            while(!form.Enabled && timer.ElapsedMilliseconds<90000) {
                Application.DoEvents();
                System.Threading.Thread.Sleep(15);
            }
            if(!form.Enabled || !true.Equals(status.Tag)) {
                Console.WriteLine(status.Text);return 5;
            }
        }
        return 0;
    }
}
"""


MENUS = ("UI_FrontEnd_m.xxx", "UI_Lobby_m.xxx", "UI_Lobby_ESC_m.xxx")
BASELINE_110 = "6e2a2eaf698546209a1618754812fa370fd6ceab4b727fcfdc759b56847d4654"
PREVIOUS_111 = "52fb1832bc4c4ee3461d152d34463c5e6b1b788df076336b6a9592885693b5b4"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tree(path):
    return {p.relative_to(path): digest(p) for p in path.rglob("*") if p.is_file()}


def test(manager, game_exe, originals, previous=None, baseline_manager=None, previous_manager=None):
    manager = manager.resolve()
    controls = {}
    for version, path, expected in (("1.1.0", baseline_manager, BASELINE_110),
                                    ("1.1.1", previous_manager, PREVIOUS_111)):
        if path is not None:
            path = path.resolve()
            if digest(path) != expected:
                raise ValueError(f"Provide the original verified {version} manager")
            controls[version] = path
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        (tmp / "Click.cs").write_text(DRIVER, encoding="utf-8")
        driver = tmp / "Click.exe"
        compiler = vcvars().parents[3] / "MSBuild/Current/Bin/Roslyn/csc.exe"
        subprocess.run([compiler, "/nologo", "/platform:x86", "/r:System.Windows.Forms.dll",
                        "/r:System.Drawing.dll", "/out:Click.exe", "Click.cs"], cwd=tmp, check=True)

        def exercise(case, source, baseline=None):
            root = tmp / case / "Mock FoC"
            bin_dir = root / "Binaries"
            menu = root / "TransGame/CookedPC"
            bin_dir.mkdir(parents=True)
            menu.mkdir(parents=True)
            (root / "test.fixture").touch()
            shutil.copyfile(game_exe, bin_dir / "TFOC.exe")
            clean = [digest(originals / name) for name in MENUS]
            for name in MENUS:
                path = source / "TransGame/CookedPC" if source else originals
                shutil.copyfile(path / name, menu / name)
                if source:
                    backup = name+".foc-dev109.previous"
                    shutil.copyfile(path / backup, menu / backup)
            if source:
                for name in ("dinput8.dll", "foc_relay_109/dev-1.0.9.txt",
                             "foc_relay_109/FoCRelay.exe", "foc_relay_109/steam_api.dll"):
                    (bin_dir / name).parent.mkdir(exist_ok=True)
                    shutil.copyfile(source / "Binaries" / name, bin_dir / name)
            relay = bin_dir / "foc_coop"
            proxy = bin_dir / "dinput8.dll"
            legacy = tree(bin_dir / "foc_relay_109")
            (bin_dir / "steam_api.dll").write_bytes(b"untouched fixture")

            def command(action, success=True, tool=manager):
                result = subprocess.run([tool, "--"+action, root], cwd=tmp, timeout=100,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                assert result.returncode == (0 if success else 1), (case, action, result.returncode)

            def click(button):
                subprocess.run([driver, manager, root, button, VERSION], cwd=tmp, check=True,
                               timeout=110, creationflags=subprocess.CREATE_NO_WINDOW)

            def reject(action):
                before = tree(root)
                command(action, False)
                assert tree(root) == before, f"{case}: failed {action} changed files"

            if baseline:
                # Only launch the control manager after verifying its exact digest.
                command("install", tool=controls[baseline])
                (relay / "retained.log").write_bytes(b"private")
                (bin_dir / "custom-settings.ini").write_bytes(b"user preferences")
                original_proxy = proxy.read_bytes()
                old_manifest = relay / "manifest.txt"
                old_files = tree(root)
                assert old_manifest.read_text().splitlines()[0] == "FoC Co-op "+baseline
                for path in (proxy, relay/"FoCRelay.exe", relay/"steam_api.dll", old_manifest,
                             menu/MENUS[0], menu/MENUS[1], menu/(MENUS[0]+".foc-coop.previous")):
                    saved = path.read_bytes()
                    path.write_bytes(b"unknown content")
                    reject("install")
                    reject("remove")
                    path.write_bytes(saved)
                # A manifest edited to agree with the locally modified file
                # must not authorize replacement or removal of that file.
                manifest = old_manifest.read_bytes()
                proxy.write_bytes(b"unrecognized proxy")
                old_manifest.write_bytes(manifest.replace(hashlib.sha256(original_proxy).hexdigest().encode(),
                                                          digest(proxy).encode()))
                assert manifest != old_manifest.read_bytes()
                reject("install")
                reject("remove")
                proxy.write_bytes(original_proxy)
                old_manifest.write_bytes(manifest)
                (relay / "FoCRelay.exe").unlink()
                reject("install")
                reject("remove")
                command("install", tool=controls[baseline])
                # Fail at the last replacement after updating the front menu.
                with old_manifest.open("rb"):
                    reject("install")
                    reject("remove")
                assert tree(root) == old_files
                command("remove")
                assert [digest(menu / name) for name in MENUS] == clean
                assert not proxy.exists() and not old_manifest.exists()
                assert (relay / "retained.log").read_bytes() == b"private"
                command("install", tool=controls[baseline])
                assert tree(root) == old_files
                print(f"PASS: verified {baseline}, tampering rejected, upgrade/remove rolled back, direct removal")
            elif source:
                original_proxy = proxy.read_bytes()
                proxy.write_bytes(b"foreign proxy")
                reject("install")
                proxy.write_bytes(original_proxy)
            else:
                proxy.write_bytes(b"foreign proxy")
                reject("install")
                proxy.unlink()
                with (menu / MENUS[0]).open("rb"):
                    reject("install")

            click("install")
            hashes = [digest(menu / name) for name in MENUS]
            assert hashes[0] != clean[0] and hashes[1:] == clean[1:]
            assert [digest(menu / (name+".foc-coop.previous")) for name in MENUS] == clean
            assert VERSION.encode()+b"\0" in proxy.read_bytes()
            assert proxy.read_bytes() in manager.read_bytes()
            assert (relay / "FoCRelay.exe").read_bytes() in manager.read_bytes()
            assert (relay / "manifest.txt").read_text().splitlines()[0] == "FoC Co-op "+VERSION
            if source or baseline:
                assert any(f.read_bytes()==original_proxy for f in bin_dir.glob("FoC-backup-*/*dinput8.dll.bak"))
            if baseline:
                assert (relay / "retained.log").read_bytes() == b"private"
                assert (bin_dir / "custom-settings.ini").read_bytes() == b"user preferences"
                assert hashes[0] != old_files[Path("TransGame/CookedPC")/MENUS[0]]
            before = tree(root)
            click("install")
            assert tree(root) == before
            (relay / "FoCRelay.exe").unlink()
            command("install")
            assert tree(root) == before

            if not source and not baseline:
                # The last locked payload forces rollback after menu and proxy changes.
                with (relay / "steam_api.dll").open("rb"):
                    reject("remove")
                for path in (proxy, relay/"manifest.txt", menu/MENUS[0], menu/(MENUS[0]+".foc-coop.previous")):
                    saved = path.read_bytes()
                    path.write_bytes(b"unknown content")
                    reject("install")
                    reject("remove")
                    path.write_bytes(saved)
                assert tree(root) == before
                print("PASS: foreign files rejected, late failure rolled back, missing relay repaired")
                # Restoration must work from a saved copy even if Steam has
                # removed one of the unchanged lobby files.
                (menu / MENUS[1]).unlink()
                command("install")
                assert tree(root) == before

            (relay / "retained.log").write_bytes(b"private")
            click("remove")
            command("remove")
            assert not proxy.exists()
            assert [digest(menu / name) for name in MENUS] == clean
            assert not list(menu.glob("*.foc-coop.previous"))
            assert list(relay.iterdir()) == [relay/"retained.log"]
            assert (relay / "retained.log").read_bytes() == b"private"
            if baseline:
                assert (bin_dir / "custom-settings.ini").read_bytes() == b"user preferences"
            assert tree(bin_dir / "foc_relay_109") == legacy
            assert (bin_dir / "steam_api.dll").read_bytes() == b"untouched fixture"
            assert digest(bin_dir / "TFOC.exe") == digest(game_exe)
            command("install")
            assert [digest(menu / name) for name in MENUS] == hashes
            command("remove")
            assert [digest(menu / name) for name in MENUS] == clean
            print(f"PASS: {case}, hidden WinForms buttons, repeat install/remove and stock menu hashes")
            return hashes

        installed = exercise("clean", None)
        if previous is not None:
            assert installed == exercise("upgrade from 1.0.9", previous)
            print("PASS: clean install and migration produce identical menus")
        for version in controls:
            assert installed == exercise("upgrade from "+version, None, version)
            print(f"PASS: {version} upgrade and clean install produce identical menus")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manager", type=Path)
    cli.add_argument("game_exe", type=Path)
    cli.add_argument("originals", type=Path)
    cli.add_argument("--previous", type=Path, help="Local 1.0.9 fixture with Binaries and TransGame")
    cli.add_argument("--baseline-manager", type=Path, help="Pinned 1.1.0 manager for the isolated upgrade test")
    cli.add_argument("--previous-manager", type=Path, help="Published 1.1.1 manager for the isolated upgrade test")
    test(**vars(cli.parse_args()))
