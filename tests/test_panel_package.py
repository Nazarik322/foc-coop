"""Verify the embedded UI against a synthetic carrier, with no game bytes."""
from pathlib import Path
from struct import pack_into, unpack_from
import subprocess
import sys
import tempfile

from support import ROOT, VERSION, vcvars
from native_panel import CHAPTER_CONSTANTS, badge, compile_panel, layout

DRIVER = r"""
using System;
using System.IO;
using System.Reflection;
using System.Diagnostics;
class Driver {
    static int Main(string[] args) {
        var asm=Assembly.LoadFrom(args[1]);
        for (int i=1;i<args.Length;i++) {
            string path=args[i];
            var file=FileVersionInfo.GetVersionInfo(path);
            if(file.ProductVersion!=args[0] || file.FileVersion!=args[0]) {
                Console.Error.WriteLine("Version mismatch: "+Path.GetFileName(path)+
                    " product="+file.ProductVersion+" file="+file.FileVersion);
                return 2;
            }
        }
        var compose=asm.GetType("Panel",true).GetMethod("Compose",BindingFlags.Static|BindingFlags.NonPublic);
        byte[] source=File.ReadAllBytes("mock.bin");
        byte[] output=(byte[])compose.Invoke(null,new object[]{source});
        File.WriteAllBytes("output.bin",output);
        source[92536]=0;
        try {compose.Invoke(null,new object[]{source});return 3;}
        catch(TargetInvocationException ex) {if(!(ex.InnerException is InvalidDataException))throw;}
        return 0;
    }
}
"""


def test(manager, *native):
    # Only the tag sizes and constant indices are part of our panel contract.
    # All carried regions have synthetic, easy-to-identify filler.
    before = bytearray(b"_" * 414009)
    pack_into("<I", before, 4, len(before))
    pack_into("<HI", before, 89677, 39*64+63, 125080-89677-6)
    pack_into("<HI", before, 92536, 12*64+63, 125076-92542)
    pack_into("<BHH", before, 92542, 136, 98295-92545, 429)
    pack_into("<HI", before, 135135, 37*64+63, 51)
    inherited = b"q\0" * (CHAPTER_CONSTANTS-1)
    before[92547:95706] = inherited.ljust(3158, b"z") + b"\0"
    before[98295:105507] = b"C" * 7212
    before[125074:125080] = b"\0\0\x40\0\0\0"
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root/"mock.bin").write_bytes(before)
        (root/"check.cs").write_text(DRIVER, encoding="utf-8")
        csc = vcvars().parents[3] / "MSBuild/Current/Bin/Roslyn/csc.exe"
        subprocess.run([csc, "/nologo", "/platform:x86", "check.cs"], cwd=root, check=True, timeout=60)
        paths = [Path(file).resolve() for file in native]
        notice = (ROOT / "third_party/imgui/LICENSE.txt").read_text(encoding="utf-8").encode("utf-8")
        for component in paths:
            if component.name.lower() == "dinput8.dll":
                assert notice and notice in component.read_bytes()
        subprocess.run([root/"check.exe", VERSION, Path(manager).resolve(), *paths],
                       cwd=root, check=True, timeout=30)
        after = (root/"output.bin").read_bytes()
    blob = compile_panel()
    signature, count, geometry, extra, size, badge_size = unpack_from("<4s5I", blob)
    assert signature == b"FCP1" and unpack_from("<I", after, 4)[0] == len(after)
    assert after[:4] == before[:4] and after[8:87204] == before[8:87204]
    chapter = 87204 + geometry
    assert after[87204:chapter] == layout()
    action = chapter + 92536-89677
    assert after[chapter+6:action] == before[89683:92536]
    assert unpack_from("<H", after, action)[0] == 12*64+63
    pool = action + 6
    op, length, actual = unpack_from("<BHH", after, pool)
    assert op == 136 and count == actual
    constants = after[pool+5:pool+3+length].split(b"\0")
    assert len(constants) == count+1 and constants[-1] == b""
    assert constants[230:232] == [b"fcRoster", b"selectChapter"]
    assert after[pool+5:pool+5+3159] == before[92547:95706]
    assert after[pool+5+3159:pool+3+length] == blob[24+geometry:24+geometry+extra]
    code = pool+3+length
    assert after[code:code+7212] == before[98295:105507]
    stop = code+7212+size
    assert after[code+7212:stop] == blob[24+geometry+extra:-badge_size]
    assert pool+unpack_from("<I", after, action+2)[0] == stop+2
    assert chapter+6+unpack_from("<I", after, chapter+2)[0] == stop+6
    mark = stop+135135-125074
    assert after[stop:mark] == before[125074:135135]
    assert after[mark:mark+badge_size] == badge()
    assert after[mark+badge_size:] == before[135192:]
    assert after.count(("FoC Co-op  "+VERSION).encode()) == 2
    print("PASS: manager metadata, both version labels, UI boundaries, retained callback and invalid base refusal")


if __name__ == "__main__":
    test(*sys.argv[1:])
