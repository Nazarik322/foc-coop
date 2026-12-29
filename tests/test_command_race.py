"""Exercise the actual panel writer against a concurrent relay file claim."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import vcvars
from test_relay_ipc import HARNESS


SYNC = r'''
static HANDLE entered, proceed;
static int waits;
static bool hold;
// Trigger the collision after the batch was read, but before its name is
// released. File access, the rename and both mutex operations are real.
static BOOL WINAPI claimStep(HANDLE file,FILE_INFO_BY_HANDLE_CLASS kind,LPVOID data,DWORD size) {
    if(kind==FileRenameInfo) {
        SetEvent(entered);
        if(WaitForSingleObject(proceed,5000)!=WAIT_OBJECT_0) return FALSE;
    }
    return SetFileInformationByHandle(file,kind,data,size);
}
static DWORD WINAPI waitForClaim(HANDLE gate,DWORD timeout) {
    if(timeout!=16) return WAIT_FAILED;
    ++waits;
    if(!hold) SetEvent(proceed);
    return WaitForSingleObject(gate,timeout);
}
#define SetFileInformationByHandle claimStep
// Production reader.
#undef SetFileInformationByHandle
#define WaitForSingleObject waitForClaim
// Production writer.
#undef WaitForSingleObject
'''

CHECKS = r'''
int main() {
    entered=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    proceed=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!entered || !proceed) return 2;
    for(int pass=0;pass<6;++pass) {
        hold=pass==2;
        waits=openAttempts=0;
        check(RelayCommand("metrics off") && !waits && openAttempts==1,"uncontended writer waited");
        char batch[4097]={};
        int taken=0;
        std::thread consumer([&]{taken=TakeCommandBatch("relay.cmd",batch,sizeof(batch));});
        bool started=WaitForSingleObject(entered,5000)==WAIT_OBJECT_0;
        bool appended=started && RelayCommand("metrics on");
        if(hold || !waits) SetEvent(proceed);
        consumer.join();
        check(started && taken && !strcmp(batch,"\nmetrics off\n"),"old batch changed during claim");
        check(waits==1 && openAttempts==(hold?2:3),"wrong mutex or unexpected retries");
        check(appended!=hold,"lost an overlapping click or accepted a blocked write");
        check(commands()==(hold?"":"\nmetrics on\n"),"new batch missing or duplicated");
        DeleteFileW(L"relay.cmd");
        if(failures) break;
    }
    if(g_relayReadGate) CloseHandle(g_relayReadGate);
    CloseHandle(entered);CloseHandle(proceed);
    if(!failures) puts("PASS: file claim collision, ordered batches, bounded timeout and recovery");
    return !!failures;
}
'''


def main(root):
    inc = root / "src/proxy_dinput8"
    overlay = (inc / "overlay.inc").read_text(encoding="utf-8")
    relay = (root / "relay/focrelay.c").read_text(encoding="utf-8")
    reader = relay[relay.index("static int TakeInput("):relay.index("static int RelayCommand(")]
    writer = overlay[overlay.index("static char g_relayGo["):overlay.index("// host started with -steamrelay:")]
    pair = SYNC.replace("// Production reader.",reader).replace("// Production writer.",writer)
    code = HARNESS[:HARNESS.index("int main(")].replace("// Production mailbox.",pair) + CHECKS
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        (path / "race.cpp").write_text(code,encoding="utf-8")
        subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" race.cpp',
                       cwd=path,shell=True,check=True,timeout=60)
        subprocess.run([path / "race.exe"],cwd=path,check=True,timeout=15)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve())
