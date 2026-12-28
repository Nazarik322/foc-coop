"""Replay the Steam 12831 LookInversionTutorial fault with a synthetic x86 frame."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path


HARNESS = r"""
#include <windows.h>
#include <cassert>
static bool local = false;
static bool Rd(const void* ptr, size_t) { return ptr != nullptr; }
static bool IsLocalPC(BYTE*) { return local; }
// PRODUCTION

static DWORD released[2], count, actionSeen, stateSeen;
static void __cdecl Release(DWORD value) {
    assert(count < 2);
    released[count++] = value;
}

// Keep a real x86 stack beneath the mock caller so the production cleanup
// actually calls Release twice and returns with the correct stack balance.
static __declspec(naked) void RunCleanup(DWORD action) {
    __asm {
        push ebp
        push esi
        push edi
        mov edi, [esp+10h]
        sub esp, 88h
        mov dword ptr [esp+14h], 11
        mov dword ptr [esp+20h], 22
        mov dword ptr [esp+84h], 3
        mov eax, offset Release
        mov edx, offset finished
        jmp FinishLookTutorial
    finished:
        mov actionSeen, edi
        mov eax, [esp+84h]
        mov stateSeen, eax
        add esp, 88h
        pop edi
        pop esi
        pop ebp
        ret
    }
}

int main() {
    const DWORD base = 0x2d0000;
    BYTE pc[0x6b0] = {}, action[0x94] = {};
    *(BYTE**)(action + 0x90) = pc;
    DWORD stack[8 + 0x88/4] = {};
    DWORD* caller = stack + 8;
    stack[0] = (DWORD)action;
    stack[4] = base + 0x394269;
    stack[5] = (DWORD)(caller + 0x14/4);
    stack[6] = (DWORD)(caller + 0x20/4);
    stack[7] = 1;
    caller[0x18/4] = 46;
    caller[0x24/4] = 48;
    caller[0x84/4] = 3;
    CONTEXT c = {};
    c.Eip = base + 0x24468c;
    c.Esp = (DWORD)stack;
    c.Ecx = c.Edi = 0x10;
    EXCEPTION_RECORD fault = {};
    fault.ExceptionCode = EXCEPTION_ACCESS_VIOLATION;
    fault.ExceptionAddress = (void*)c.Eip;
    fault.NumberParameters = 2;
    fault.ExceptionInformation[1] = 0x88;
    EXCEPTION_POINTERS ep = {&fault, &c};
    const CONTEXT original = c;
    auto reject = [&]() {
        assert(!RecoverLookTutorial(&ep, base));
        assert(!memcmp(&c, &original, sizeof(c)));
    };
    local = true; reject(); local = false;
    pc[0x6ac] = 1; reject(); pc[0x6ac] = 0;
    stack[4]++; reject(); stack[4]--;
    stack[5]++; reject(); stack[5]--;
    caller[0x84/4] = 1; reject(); caller[0x84/4] = 3;
    fault.ExceptionInformation[0] = 1; reject(); fault.ExceptionInformation[0] = 0;
    fault.ExceptionInformation[1]++; reject(); fault.ExceptionInformation[1]--;
    assert(RecoverLookTutorial(&ep, base));
    assert(c.Esp == (DWORD)caller && c.Edi == (DWORD)action);
    assert(c.Eip == (DWORD)FinishLookTutorial);
    assert(c.Eax == base + 0x2019f0 && c.Edx == base + 0x394187);
    RunCleanup(c.Edi);
    assert(count == 2 && released[0] == 11 && released[1] == 22);
    assert(stateSeen == 0xffffffff && actionSeen == (DWORD)action);
}
"""

if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    source = (root / "src/proxy_dinput8/dinput8.cpp").read_text(encoding="utf8")
    guard = source[source.index("static __declspec(naked) void FinishLookTutorial"):
                   source.index("static LONG CALLBACK VehHandler")]
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    vc = subprocess.check_output(
        [vswhere, "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-find", r"VC\Auxiliary\Build\vcvars32.bat"],
        text=True,
    ).strip()
    if not vc:
        raise RuntimeError("Visual C++ x86 Build Tools required")
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / "restart.cpp").write_text(HARNESS.replace("// PRODUCTION", guard), encoding="utf8")
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc restart.cpp',
                       cwd=work, shell=True, check=True)
        subprocess.run([Path(work) / "restart.exe"], cwd=work, check=True, timeout=10)
    print("PASS: tutorial fault, unrelated faults, x86 cleanup and completion handoff")
