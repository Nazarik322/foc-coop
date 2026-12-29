"""Use real Windows file semantics and the proxy's production lobby mailbox."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import vcvars


HARNESS = r'''
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <thread>
#include <algorithm>
static char g_relayState[160], g_relayRole[16], g_relayPersona[64];
static unsigned long long g_relayLobby;
static int g_relayPeers;
static HANDLE g_storyRelayProc=GetCurrentProcess();
static void Log(const char*,...) {}
static void RelayDir(wchar_t* out) { out[0]='.';out[1]=0; }
static int sharingFailures,openAttempts;
static HANDLE openFile(const wchar_t* name,DWORD access,DWORD share,SECURITY_ATTRIBUTES* sa,
                       DWORD creation,DWORD flags,HANDLE source) {
    if(access & FILE_APPEND_DATA) {
        ++openAttempts;
        if(sharingFailures>0) {
            --sharingFailures;
            SetLastError(ERROR_SHARING_VIOLATION);
            return INVALID_HANDLE_VALUE;
        }
    }
    return CreateFileW(name,access,share,sa,creation,flags,source);
}
#define CreateFileW openFile
// Production mailbox.
#undef CreateFileW

static int failures;
static void check(bool ok,const char* why) {
    if(!ok) { printf("FAIL: %s\n",why);++failures; }
}
static void save(const std::string& data,const char* path="relay.status") {
    FILE* f=nullptr;
    if(fopen_s(&f,path,"wb") || fwrite(data.data(),1,data.size(),f)!=data.size() || fclose(f)) exit(2);
}
static std::string commands() {
    char text[8192];
    FILE* f=nullptr;
    if(fopen_s(&f,"relay.cmd","rb")) return "";
    size_t n=fread(text,1,sizeof(text),f);
    fclose(f);
    return std::string(text,n);
}
static std::string change(std::string s,const std::string& old,const std::string& to) {
    size_t where=s.find(old);
    if(where==std::string::npos) exit(3);
    s.replace(where,old.size(),to);
    return s;
}
int main(int argc,char** argv) {
    // The invitation integration test supplies the PID of its own mock
    // child. No game process, names or account identifiers are needed.
    if(argc>1) {
        if(argc<6) return 4;
        g_storyRelayProc=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,strtoul(argv[1],nullptr,10));
        if(!g_storyRelayProc) return 5;
        ReadRelayStatus();
        check(g_relayState[0]!=0,"live status rejected");
        check(g_relayMemberN==atoi(argv[2]) && selfSlot==atoi(argv[3]),"live roster mismatch");
        check(readyMask==atoi(argv[4]) && storyAckEpoch[1]==atoi(argv[5]),"live ready or epoch mismatch");
        int result=failures ? 6 : 0;
        for(int i=6;!result && i<argc;i++) if(!RelayCommand(argv[i])) result=7;
        CloseHandle(g_storyRelayProc);
        return result;
    }
    const std::string pid=std::to_string(GetCurrentProcessId());
    const std::string time=std::to_string(GetTickCount());
    const std::string base="role=host\nstate=hosting\nme=30\nlobby=99\nhost=30\npeers=2\ntx=0\nrx=0\n"
        "gamePort=7778\nlocalPort=0\npid="+pid+"\nwrittenAt="+time+"\ngo=5|L01_Test\nlobbytype=2\n"
        "pendingLobby=0\npendingName=\ninviteResult=\nchapter=1\ndifficulty=-1\nsteamGameDrops=0\nlocalGameDrops=0\n";
    const std::string active=base+"peer=15 tx=1 rx=2\npersona=Хост\nmember=30 Хост\nmember=15 Guest=A\n"
        "member=71 Игрок\nreadyMask=7\nselfSlot=0\nchapterRev=4\nping0=-1\nping1=40\nping2=35\nping3=-1\n"
        "ackEpoch1=12\nackEpoch2=12\nmetrics=1\nloadedMask=7\n";
    auto read=[](const std::string& s) {save(s);ReadRelayStatus();};
    auto intact=[&](){
        return storyStatusAt==strtoul(time.c_str(),nullptr,10) && g_relayLobby==99 && g_relayHost==30 &&
            g_relayMemberN==3 && !strcmp(g_relayGo,"5|L01_Test") && !strcmp(g_relayPersona,"Хост") &&
            partyIds[0]==30 && partyIds[1]==15 && !strcmp(g_relayMembers[1],"Guest=A") &&
            !strcmp(g_relayMembers[2],"Игрок") && storyChapterRev==4 && partyDifficulty==-1 &&
            readyMask==7 && selfSlot==0 && partyPing[2]==35 && loadedMask==7 && storyAckEpoch[2]==12;
    };
    std::string crlf;
    for(char c:active) { if(c=='\n') crlf+='\r';crlf+=c; }
    read(crlf);check(intact(),"valid CRLF roster and UTF-8 names");
    const std::string altered=change(active,"lobby=99","lobby=70");
    auto reject=[&](const std::string& input,const char* why){read(active);read(input);check(intact(),why);};
    reject(change(altered,"pid="+pid,"pid=0"),"foreign writer");
    reject(change(altered,"pid="+pid,"pid="+std::to_string(GetCurrentProcessId()+1)),"previous relay");
    reject(change(altered,"writtenAt="+time,"writtenAt="+std::to_string(GetTickCount()-30000)),"expired status");
    reject(altered.substr(0,altered.size()-1),"truncated last field");
    reject(altered.substr(0,altered.find("ping2=")),"partial roster");
    reject(altered.substr(0,altered.find("member=")),"active status truncated before roster");
    reject(change(altered,"readyMask=7\n",""),"active status missing ready mask");
    reject(change(altered,"go=5|L01_Test\n",""),"missing mission field");
    reject(altered+"chapter=13\n","duplicate key");
    reject(altered+std::string(16385,'x')+"\n","oversized status");
    reject(change(altered,"Guest=A",std::string("A\0B",3)),"embedded NUL");
    reject(change(altered,"member=15","member=30"),"duplicate roster slot");
    reject(change(altered,"member=30","member=60"),"mismatched owner");
    reject(change(altered,"selfSlot=0","selfSlot=1"),"wrong member index");
    reject(change(altered,"readyMask=7","readyMask=15"),"phantom ready slot");
    reject(change(altered,"ackEpoch2=12","ackEpoch2=12?"),"partial number");
    reject(change(altered,"chapterRev=4","chapterRev=4294967296"),"overflow");
    reject(change(altered,"member=71","member=18446744073709551616"),"member overflow");
    reject(change(altered,"difficulty=-1","difficulty=4"),"invalid difficulty");
    read(altered.substr(0,altered.find("member="))+
         "readyMask=0\nselfSlot=-1\nchapterRev=4\nping0=-1\nping1=-1\nping2=-1\nping3=-1\nmetrics=1\nloadedMask=0\n");
    check(g_relayLobby==70 && !g_relayMemberN && selfSlot==-1 && !readyMask,"active roster temporarily unavailable");
    read(active);
    auto stopped=change(change(change(base,"state=hosting","state=stopped"),"lobby=99","lobby=0"),"go=5|L01_Test","go=");
    read(change(stopped,"lobby=0","lobby=99"));
    check(!strcmp(g_relayState,"stopped") && !g_relayMemberN,"terminal state retaining a lobby id");
    read(stopped);
    check(!strcmp(g_relayState,"stopped") && !g_relayLobby && !g_relayGo[0] && !g_relayMemberN &&
        !g_relayPersona[0] && !storyChapterRev && !loadedMask && !storyAckEpoch[2] && !partyIds[1] &&
        !g_relayMembers[0][0] && !readyMask && selfSlot==-1 && partyPing[2]==-1,"terminal view inherited lobby data");
    auto waiting=change(change(change(stopped,"role=host","role=join"),"pendingLobby=0","pendingLobby=100"),
                         "pendingName=","pendingName=Тест");
    read(waiting);check(pendingLobby==100 && !strcmp(pendingName,"Тест") && !g_relayLobby,"invitation listener");
    auto guest=change(change(change(active,"role=host","role=join"),"me=30","me=15"),"selfSlot=0","selfSlot=1");
    read(guest);check(selfSlot==1 && partyIds[1]==15 && !pendingLobby,"guest slot");
    save("stop 3","relay.cmd");
    RelayCommand("metrics on");RelayCommand("ready 1 70 4");RelayCommand("ready 0 70 4");RelayCommand("metrics off");
    auto batch=commands();
    check(batch=="stop 3\nmetrics on\n\nready 1 70 4\n\nready 0 70 4\n\nmetrics off\n","successive writes lost a command");
    RelayCommand("");RelayCommand("invite\nquit");RelayCommand("quit\r");RelayCommand(std::string(160,'q').c_str());
    check(commands()==batch,"invalid command changed pending queue");
    save(std::string(4090,'A'),"relay.cmd");RelayCommand("metrics on");
    check(commands()==std::string(4090,'A'),"queue limit overwrote pending work");
    DeleteFileW(L"relay.cmd");
    sharingFailures=1;openAttempts=0;RelayCommand("invite");
    check(commands()=="\ninvite\n" && openAttempts==2,"brief relay claim lost a click");
    sharingFailures=50;openAttempts=0;RelayCommand("metrics on");
    check(commands()=="\ninvite\n" && openAttempts<=3,"permanent contention blocked the panel");
    sharingFailures=0;DeleteFileW(L"relay.cmd");
    std::vector<std::thread> writers;
    for(int k=0;k<4;++k) writers.emplace_back([=]{
        for(int i=0;i<16;++i) RelayCommand(("cmd "+std::to_string(k*16+i)).c_str());
    });
    for(auto& thread:writers) thread.join();
    batch=commands();
    bool complete=std::count(batch.begin(),batch.end(),'\n')==128;
    for(int i=0;i<64;i++) if(batch.find("\ncmd "+std::to_string(i)+"\n")==std::string::npos) complete=false;
    check(complete,"concurrent writers dropped or mixed records");
    if(!failures) puts("PASS: file-backed lobby state, writer identity, complete snapshots, bounded concurrent commands");
    return !!failures;
}
'''


def build_probe(root, path):
    inc = root / "src/proxy_dinput8"
    code = (inc / "overlay.inc").read_text(encoding="utf-8")
    mailbox = code[code.index("static char g_relayGo["):code.index("// host started with -steamrelay:")]
    (path / "ipc.cpp").write_text(HARNESS.replace("// Production mailbox.", mailbox), encoding="utf-8")
    subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" ipc.cpp',
                   cwd=path, shell=True, check=True, timeout=60)
    return path / "ipc.exe"


def main(root):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        subprocess.run([build_probe(root, path)], cwd=path, check=True, timeout=15)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve())
