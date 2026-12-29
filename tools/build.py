"""Build the native components. Add --api for the one-file Windows manager."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from native_panel import compile_panel
from project import NAME, PRODUCT, ROOT, VERSION, vcvars, version_source

API_HASH = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da"
DIST = ROOT / "dist"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_build_paths(data, name):
    """Reject absolute checkout paths in the files that could reach players."""
    folded = data.lower()
    for path in (str(ROOT), ROOT.as_posix()):
        if any(path.encode(codec).lower() in folded for codec in ("utf-8", "utf-16le")):
            raise ValueError(f"{name} contains a local build path")


def compiler_environment(vc):
    # cmd can emit "Path" on a hosted runner and "PATH" on a developer PC.
    # Keep one Windows key and preserve non-ASCII SDK and user directories.
    raw = subprocess.check_output(f'cmd.exe /d /u /c call "{vc}" >nul && set', encoding="utf-16le")
    env = dict(os.environ)
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if sep and key:
            env[key.upper()] = value
    return env


def compiler_tool(name, env):
    if name == "rc.exe" and env.get("WINDOWSSDKVERBINPATH"):
        compiler = Path(env["WINDOWSSDKVERBINPATH"]) / "x86" / name
        if compiler.is_file():
            return compiler
    program = shutil.which(name, path=env["PATH"])
    if not program:
        raise RuntimeError(f"Missing build tool {name}. Check Visual Studio x86 tools and Windows SDK.")
    return Path(program)


def native(mock=False):
    env = compiler_environment(vcvars())
    proxy = ROOT / "build"
    relay = ROOT / "relay/build"
    for directory in (proxy, relay):
        directory.mkdir(parents=True, exist_ok=True)

    def run(folder, *cmd):
        program = compiler_tool(cmd[0], env)
        subprocess.run([program, *cmd[1:]], cwd=folder, env=env, check=True, timeout=240)

    def metadata(folder, kind, notice=False):
        numeric = VERSION.replace(".", ",") + ",0"
        extra = '101 RCDATA "imgui-license.txt"\n' if notice else ""
        (folder / "version.rc").write_text(
            f'1 VERSIONINFO\nFILEVERSION {numeric}\nPRODUCTVERSION {numeric}\nFILETYPE {kind}\n'
            'BEGIN\n BLOCK "StringFileInfo"\n BEGIN\n  BLOCK "040904b0"\n  BEGIN\n'
            f'   VALUE "ProductName", "{PRODUCT}"\n   VALUE "FileVersion", "{VERSION}"\n'
            f'   VALUE "ProductVersion", "{VERSION}"\n  END\n END\n'
            ' BLOCK "VarFileInfo"\n BEGIN\n  VALUE "Translation", 0x409, 1200\n END\nEND\n' + extra,
            encoding="ascii",
        )
        run(folder, "rc.exe", "/nologo", "version.rc")

    # Keep the upstream notice inside the component that links Dear ImGui.
    # Normalize line endings for byte-identical builds across Git checkouts.
    notice = (ROOT / "third_party/imgui/LICENSE.txt").read_text(encoding="utf-8").encode("utf-8")
    (proxy / "imgui-license.txt").write_bytes(notice)
    metadata(proxy, 2, notice=True)
    metadata(relay, 1)
    common = ["cl.exe", "/nologo", "/utf-8", "/O2", "/MT", "/W3"]
    imgui = "../third_party/imgui"
    src = "../src/proxy_dinput8"
    # MSVC's debug assertions embed absolute paths to ImGui headers. Release
    # settings apply to the proxy only. The standalone harnesses keep asserts.
    run(proxy, *common, "/DNDEBUG", "/EHsc", "/LD", "/I"+imgui, "/I"+src, src+"/dinput8.cpp",
        *(imgui+"/"+file+".cpp" for file in ("imgui", "imgui_draw", "imgui_tables", "imgui_widgets",
                                             "backends/imgui_impl_dx9")),
        "version.res", "/Fe:dinput8.dll", "/link", "/Brepro", "/MAP", "/DEF:"+src+"/dinput8.def",
        "ws2_32.lib", "user32.lib", "d3d9.lib", "advapi32.lib", "shell32.lib")
    run(relay, *common, "/D_CRT_SECURE_NO_WARNINGS", "../focrelay.c", "version.res",
        "/Fe:FoCRelay.exe", "/link", "/Brepro", "ws2_32.lib", "advapi32.lib")
    if mock:
        (relay / "mock").mkdir(exist_ok=True)
        run(relay / "mock", *common, "/LD", "/D_CRT_SECURE_NO_WARNINGS",
            "../../mock/mock_steam_api.c", "/Fe:steam_api.dll", "/link", "/Brepro", "ws2_32.lib")
    dll = (proxy / "dinput8.dll").read_bytes()
    if not notice or notice not in dll:
        raise ValueError("Dear ImGui license missing from the proxy")
    check_build_paths(dll, "dinput8.dll")
    check_build_paths((relay / "FoCRelay.exe").read_bytes(), "FoCRelay.exe")
    if (VERSION.encode()+b"\0" not in dll or "foc_coop".encode("utf-16le") not in dll
            or b"solo_preview" not in dll or any(key in dll for key in
            (b"fakelogin", b"Spacewar", b"##storyEntry", "SteamAppId".encode("utf-16le")))):
        raise ValueError("Unexpected DLL version, entry point or identity override")
    return proxy / "dinput8.dll", relay / "FoCRelay.exe"


def compile_manager(folder, payload=None):
    """Compile the real manager. Offline CI omits all runtime resources except the panel."""
    source = ROOT / "installer"
    compiler = vcvars().parents[3] / "MSBuild/Current/Bin/Roslyn/csc.exe"
    if not compiler.is_file():
        raise RuntimeError("Visual Studio Roslyn compiler required")
    target = folder / NAME
    panel = compile_panel()
    (folder / "panel.bin").write_bytes(panel)
    items = {"panel.bin": panel}
    if payload is not None:
        if sha(payload["steam_api.dll"]) != API_HASH:
            raise ValueError("Refusing unverified or mock Steam library")
        items.update(payload)
        for name, content in payload.items():
            (folder / name).write_bytes(content)
    subprocess.run(
        [compiler, "/nologo", "/target:winexe", "/platform:x86", "/deterministic+", "/optimize+",
         "/codepage:65001", "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
         "/r:System.IO.Compression.dll", "/out:"+NAME, *[f"/resource:{k},{k}" for k in items],
         version_source(folder), source/"PlaytestSetup.cs", source/"PartyPatch.cs",
         source/"Panel.cs", source/"FoCLogs.cs", source/"Ui.cs"],
        cwd=folder, check=True, timeout=90,
    )
    data = target.read_bytes()
    check_build_paths(data, NAME)
    if any(content not in data for content in items.values()):
        raise RuntimeError("Incomplete manager payload")
    subprocess.run([target, "--self-test"], cwd=folder, check=True, timeout=60)
    return target


def package(dll, relay, api):
    payload = {"dinput8.dll": dll.read_bytes(), "FoCRelay.exe": relay.read_bytes(),
               "steam_api.dll": api.read_bytes()}
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DIST) as temp:
        target = compile_manager(Path(temp), payload)
        digest = sha(target.read_bytes())
        stamp = Path(temp) / (NAME+".sha256")
        stamp.write_text(f"{digest}  {NAME}\n", encoding="ascii")
        target.replace(DIST / NAME)
        stamp.replace(DIST / stamp.name)
    print(f"{NAME}  {digest}")
    return DIST / NAME


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--api", type=Path, help="Local Steamworks.NET 2025.164.1 Windows x86 redistributable")
    args = cli.parse_args()
    if args.api is not None and sha(args.api.read_bytes()) != API_HASH:
        cli.error("Supply the pinned Windows x86 Steamworks.NET redistributable")
    dll, relay = native()
    if args.api is not None:
        package(dll, relay, args.api)
    else:
        print(PRODUCT, "native components built")
