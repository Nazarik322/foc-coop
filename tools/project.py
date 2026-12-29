"""Shared release identity and Windows build tools."""
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
HEADER = (ROOT / "src/version.h").read_text(encoding="ascii")
VERSION, = re.findall(r'^#define FOC_VERSION "(\d+\.\d+\.\d+)"$', HEADER, re.M)
PRODUCT = f"FoC Co-op {VERSION}"
NAME = f"FoCCoop-{VERSION}.exe"


def version_source(directory):
    source = Path(directory) / "BuildInfo.cs"
    source.write_text(
        'using System.Reflection;\n'
        f'[assembly: AssemblyVersion("{VERSION}.0")]\n'
        f'[assembly: AssemblyFileVersion("{VERSION}.0")]\n'
        f'[assembly: AssemblyInformationalVersion("{VERSION}")]\n'
        f'[assembly: AssemblyProduct("{PRODUCT}")]\n'
        'internal static class BuildInfo {\n'
        f'    internal const string Version = "{VERSION}";\n'
        f'    internal const string Product = "{PRODUCT}";\n'
        '}\n',
        encoding="ascii",
    )
    return source


def vcvars():
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    path = subprocess.check_output(
        [vswhere, "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-find",
         r"VC\Auxiliary\Build\vcvars32.bat"], text=True
    ).strip()
    if not Path(path).is_file():
        raise RuntimeError("Visual C++ x86 build tools required")
    return Path(path)
