"""Run all public offline checks in one checkout, without game files or Steam."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from support import ROOT, PRODUCT
from build import compile_manager, compiler_environment, compiler_tool, native, package

NATIVE = (
    "hotpath", "restart_level", "campaign", "movement", "netqueue", "story_session", "activity",
    "gfx", "stream", "kismet", "ready", "party", "relay_ipc", "command_race",
    "panel_visual", "transport", "invite",
)


def run(name, *args):
    print(f"\n[{name}]", flush=True)
    subprocess.run([sys.executable, ROOT/"tests"/f"test_{name}.py", *args],
                   cwd=ROOT, timeout=180, check=True)


def check_sdk_lookup():
    # Reproduce a mixed-case Path and an SDK whose bin directory is off PATH.
    # The empty file only tests resolution and is never executed.
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "Проверка SDK"
        rc = root / "SDK/x86/rc.exe"
        rc.parent.mkdir(parents=True)
        rc.touch()
        script = root / "mock tools.bat"
        script.write_text('@echo off\nset "PATH="\nset "Path=%~dp0Compiler"\n'
                          'set "WindowsSdkVerBinPath=%~dp0SDK"\n', encoding="ascii")
        env = compiler_environment(script)
        assert Path(env["PATH"]) == root / "Compiler" and "Path" not in env
        assert compiler_tool("rc.exe", env) == rc


def main(api=None):
    if not __debug__:
        raise RuntimeError("Run without -O")
    check_sdk_lookup()
    dll, relay = native(mock=True)
    with tempfile.TemporaryDirectory() as work:
        manager = package(dll, relay, api) if api else compile_manager(Path(work))
        mock = (ROOT / "relay/build/mock/steam_api.dll").read_bytes()
        if mock in manager.read_bytes():
            raise RuntimeError("Mock API included in a manager")
        run("panel_package", manager, dll, relay)
        run("manager_ui", manager)
        run("logs_build", manager)
        run("pair_logs")
        for name in NATIVE:
            run(name, ROOT)
    print(f"\nPASS: {PRODUCT}, {len(NATIVE)+4} offline suites")
    if api is None:
        print("No redistributable supplied. The temporary test manager cannot install the mod.")
    print("Private install fixtures, Steam and gameplay are separate checks.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--api", type=Path, help="Also assemble the local manager with the pinned redistributable")
    main(**vars(cli.parse_args()))
