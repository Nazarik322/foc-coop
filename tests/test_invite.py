"""Windows. Simulate 503/333 callbacks in isolated mock processes. No invitation calls."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from test_transport import published, udp, wait, write, status, vote
from test_relay_ipc import build_probe
from support import vcvars


# Run the real party/telemetry code against a deterministic roster, clock and
# failed sends. No game, credentials or Steam client is involved.
PARTY_CASES = r"""
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <windows.h>
#include <stdio.h>
static int failClose,failClaim,tryReplace;
static const char* afterClaim;
static BOOL WINAPI setInfo(HANDLE h,FILE_INFO_BY_HANDLE_CLASS type,LPVOID info,DWORD size){
    if(type!=FileRenameInfo)return SetFileInformationByHandle(h,type,info,size);
    const FILE_RENAME_INFO* target=(const FILE_RENAME_INFO*)info;
    const char* path=wcsstr(target->FileName,L"mission.cmd.read")?"mission.cmd":"relay.cmd";
    if(tryReplace){
        if(MoveFileExA(path,"other-claim.tmp",0) && MoveFileExA("fresh.tmp",path,0))tryReplace=-1;
    }
    if(failClaim){failClaim=0;SetLastError(ERROR_ACCESS_DENIED);return FALSE;}
    BOOL moved=SetFileInformationByHandle(h,type,info,size);
    if(moved && afterClaim){
        FILE* f=fopen(path,"wb");
        if(f){fputs(afterClaim,f);fclose(f);}
        afterClaim=NULL;
    }
    return moved;
}
#define SetFileInformationByHandle setInfo
static int closeFile(FILE* f) {
    int result=fclose(f);
    if(failClose){failClose=0;return EOF;}
    return result;
}
#define fclose closeFile
static DWORD clockMs=10000, slept;
static int clockReads;
static DWORD readClock(void){++clockReads;return clockMs;}
#define GetTickCount() readClock()
#define Sleep(n) (slept+=(n))
#define main relay_entry
#include "focrelay.c"
#undef main
#undef fclose
#undef SetFileInformationByHandle

static int failures, apiCalls, count=4, attempts, failing, lastGrant=-1;
static int snapshots,voteAttempts,votes,lastVote=-1;
static int samplesSent,acksSent;
static DWORD voteProbe;
static uint64_t ids[4]={1,2,3,4};
static void PartyReceive(uint64_t sid,Peer* peer,const char* data,int size){
    PartyRoster roster={-1};
    PartyReceiveBatch(&roster,sid,peer,data,size);
}
static int incoming,released;
static uint64_t readId(NetIdentity* id){uint64_t sid;memcpy(&sid,id,8);return sid;}
static void releasePacket(void* msg){++released;}
static int receive(void* s,int channel,void** out,int limit){
    static unsigned char messages[64][160],payload[64][METRIC_SIZE];
    if(channel!=incoming)return 0;
    int total=channel==CH_GAME?64:9;
    for(int i=0;i<total && i<limit;++i){
        unsigned char* msg=messages[i];
        char* body=(char*)payload[i];
        int size=4;
        uint64_t id=1;
        if(channel==CH_CTRL){
            id=ids[i/3+1];body[0]='M';body[1]="CLD"[i%3];
            size=i%3==0?3:i%3==1?10:METRIC_SIZE;
        }
        memcpy(msg,&body,4);memcpy(msg+4,&size,4);memcpy(msg+16,&id,sizeof(id));
        out[i]=msg;
    }
    return total;
}
static void check(int ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}}
static uint64_t owner(void* s,uint64_t l){++apiCalls;return ids[0];}
static int members(void* s,uint64_t l){++apiCalls;return count;}
static uint64_t member(void* s,uint64_t l,int i){++apiCalls;return ids[i];}
static int friends(void* s,int flags){return 128;}
static uint64_t friendAt(void* s,int i,int flags){return i?100+i:ids[1];}
static const char* nickname(void* s,uint64_t id){return "name";}
static const char* self(void* s){return "host";}
static void ident(NetIdentity* id,uint64_t sid){memcpy(id,&sid,8);}
static bool8 closePeer(void* s,const NetIdentity* id){return 1;}
static int transmit(void* s,const NetIdentity* id,const void* bytes,uint32_t n,int flags,int channel){
    if(channel==CH_CTRL && n==sizeof(PartyMsg)){
        PartyMsg m;memcpy(&m,bytes,n);
        if(m.type=='S')++snapshots;
        if(m.type=='R'){
            ++voteAttempts;if(failing)return 25;
            ++votes;lastVote=m.mask;voteProbe=m.probe;
        }
    }
    if(channel==CH_GAME && (flags&8) && failing)return 25;
    if(channel==CH_CTRL && !failing){
        if(n==METRIC_SIZE && !memcmp(bytes,"MD",2))++samplesSent;
        if(n==10 && !memcmp(bytes,"ML",2))++acksSent;
    }
    if(channel==CH_CTRL && n==3 && !memcmp(bytes,"MC",2) && !failing)lastGrant=((const char*)bytes)[2];
    if(channel==CH_CTRL && n>=2 && *(const char*)bytes=='M'){++attempts;return failing?2:1;}
    return 1;
}
static int reported(const char* item){
    char text[2048]={0};
    Status();
    FILE* file=fopen("relay.status","r");
    if(!file)return 0;
    fread(text,1,sizeof(text)-1,file);fclose(file);
    return strstr(text,item)!=NULL;
}
static void loaded(uint64_t id,int epoch){
    int mission=1;
    char packet[10]={'M','L'};
    memcpy(packet+2,&mission,4);memcpy(packet+6,&epoch,4);
    PartyReceive(id,FindPeer(id),packet,sizeof(packet));
}
static void sampleFrame(uint64_t id,uint32_t mission,uint32_t epoch,uint32_t seq){
    uint32_t values[METRIC_FIELDS]={0};
    values[5]=mission;values[6]=epoch!=0;values[7]=epoch;values[8]=seq;
    char packet[METRIC_SIZE]={'M','D'};
    memcpy(packet+2,values,sizeof(values));
    PartyReceive(id,FindPeer(id),packet,sizeof(packet));
}
static void sample(uint64_t id){sampleFrame(id,1,0,0);}
static void checkStatusPublish(void){
    strcpy(g_state,"before");Status();
    strcpy(g_state,"partial");failClose=1;Status();
    char row[128]={0};
    FILE* f=fopen("relay.status","r");
    if(f){fread(row,1,sizeof(row)-1,f);fclose(f);}
    check(strstr(row,"state=before\n")!=NULL,"failed close published a partial status");
    HANDLE h=CreateFileA("relay.status",GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,0,NULL);
    check(h!=INVALID_HANDLE_VALUE,"status lock fixture");
    Status();
    check(GetFileAttributesA("relay.status.tmp")==INVALID_FILE_ATTRIBUTES,"failed replacement left temporary status");
    if(h!=INVALID_HANDLE_VALUE)CloseHandle(h);
    check(SetFileAttributesA("relay.status",FILE_ATTRIBUTE_READONLY),"read-only status fixture");
    Status();
    check(GetFileAttributesA("relay.status.tmp")==INVALID_FILE_ATTRIBUTES,"read-only status left stale temporary file");
    check(SetFileAttributesA("relay.status",FILE_ATTRIBUTE_NORMAL),"restore status fixture");
    check(reported("state=partial\n"),"status did not recover after the lock");
}
static void checkReceiveBatch(void){
    SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel=receive;
    SteamAPI_SteamNetworkingIdentity_GetSteamID64=readId;
    SteamAPI_SteamNetworkingMessage_t_Release=releasePacket;
    incoming=CH_GAME;clockReads=apiCalls=released=0;
    g_haveGame=0;g_localDrops=0;PumpSteam();
    printf("64 game messages: %d clock reads, %d membership calls\n",clockReads,apiCalls);
    check(clockReads==1 && !apiCalls && released==64 && g_localDrops==64 && g_hostSeen==clockMs,
          "game receive repeated per-packet work or lost a message");
    ids[2]=5;
    check(!reported("member=") && reported("selfSlot=-1\n"),"guest missing from its own published roster");
    ids[2]=3;g_me=1;g_isHost=1;g_waitInvite=0;
    incoming=CH_CTRL;apiCalls=released=0;PumpSteam();
    printf("3 peers x MC/ML/MD: %d membership calls\n",apiCalls);
    check(apiCalls==6 && released==9,"a single control batch queried multiple rosters");
    DropPeer((int)(FindPeer(3)-g_peers),"late controls");
    apiCalls=released=0;PumpSteam();
    check(!FindPeer(3) && apiCalls==6 && released==9,
          "stale controls attempted to reopen a disconnected guest");
}
static void checkSlotSummary(void){
    clockMs+=1000;
    PartyReceive(3,FindPeer(3),"MC\1",3);sample(3);
    unsigned long bytes=metricBytes;
    ids[1]=3;ids[2]=4;count=3;
    PartyReceive(4,FindPeer(4),"MC\1",3);sample(4);
    check(metricBytes>bytes,"new slot owner inherited another player's write throttle");
    bytes=metricBytes;sample(3);
    check(metricBytes==bytes,"reordered guest bypassed its write throttle");
    ids[1]=2;ids[2]=3;count=4;
}
static void writeInput(const char* path,const char* data){
    FILE* f=fopen(path,"wb");
    check(f!=NULL,"write command fixture");
    if(f){fputs(data,f);fclose(f);}
}
static void checkCommands(void){
    MetricsCommand("metrics off");
    writeInput("relay.cmd","\nmetrics on\r\n\nmetrics frame 3 8 11 1 4 5 1 0\nmetrics off\nmetrics loaded 3 9\n");
    check(!ReadCommands() && !MetricsEnabled() && metricProgress[0]==8 && metricProgress[1]==11 &&
          metricLoadedSeq==3 && metricAckEpoch==9,"four commands were not applied in order");
    writeInput("relay.cmd","\nmetrics on\nmetrics off");
    check(!ReadCommands() && MetricsEnabled(),"partial batch tail was executed");
    char excessive[4098];memset(excessive,'a',sizeof(excessive));
    memcpy(excessive,"metrics off\n",12);excessive[4097]=0;writeInput("relay.cmd",excessive);
    check(!ReadCommands() && MetricsEnabled(),"oversize batch was partially applied");
    writeInput("relay.cmd","metrics off");afterClaim="\nmetrics on\n";
    check(!ReadCommands() && !MetricsEnabled(),"next poll replaced a claimed command");
    check(!ReadCommands() && MetricsEnabled(),"new command was deleted during consumption");
    HANDLE writer=CreateFileA("relay.cmd",FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,
                              NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    DWORD done=0;
    check(writer!=INVALID_HANDLE_VALUE && WriteFile(writer,"\nmetrics off\n",13,&done,NULL) && done==13,
          "append fixture could not write");
    check(!ReadCommands() && MetricsEnabled(),"active writer was consumed");
    if(writer!=INVALID_HANDLE_VALUE)CloseHandle(writer);
    check(!ReadCommands() && !MetricsEnabled(),"closed writer was skipped");
    const DWORD share=FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE;
    writeInput("relay.cmd.read","unrelated");
    writeInput("relay.cmd","\nmetrics on\n");
    HANDLE reader=CreateFileA("relay.cmd",GENERIC_READ,share,NULL,OPEN_EXISTING,0,NULL);
    check(reader!=INVALID_HANDLE_VALUE,"shared reader fixture");
    check(!ReadCommands() && MetricsEnabled(),"shared reader lost the whole command batch");
    if(reader!=INVALID_HANDLE_VALUE)CloseHandle(reader);
    char old[20]={0};FILE* previous=fopen("relay.cmd.read","rb");
    if(previous){fread(old,1,sizeof(old)-1,previous);fclose(previous);}
    check(!strcmp(old,"unrelated"),"unrelated .read was overwritten");
    check(DeleteFileA("relay.cmd.read"),"could not clean up sentinel");
    writeInput("relay.cmd","\nmetrics off\n");
    writer=CreateFileA("relay.cmd",GENERIC_WRITE,share,NULL,OPEN_EXISTING,0,NULL);
    check(writer!=INVALID_HANDLE_VALUE,"rename-sharing writer fixture");
    check(!ReadCommands() && MetricsEnabled(),"rename-sharing writer was consumed");
    if(writer!=INVALID_HANDLE_VALUE)CloseHandle(writer);
    check(!ReadCommands() && !MetricsEnabled(),"rename-sharing writer lost its pending command");
    writeInput("relay.cmd","\nmetrics on\n");failClaim=1;
    check(!ReadCommands() && !MetricsEnabled() && !failClaim &&
          GetFileAttributesA("relay.cmd")!=INVALID_FILE_ATTRIBUTES,"failed claim lost its source");
    check(!ReadCommands() && MetricsEnabled(),"failed claim did not recover");
    tryReplace=1;writeInput("relay.cmd","\nmetrics off\n");writeInput("fresh.tmp","\nmetrics on\n");
    check(!ReadCommands() && !MetricsEnabled() && tryReplace==1,"input was replaced while reading");
    tryReplace=0;
    check(MoveFileExA("fresh.tmp","relay.cmd",MOVEFILE_REPLACE_EXISTING) &&
          !ReadCommands() && MetricsEnabled(),"next input lost after a competing replace");
    MetricsCommand("metrics off");
    WIN32_FIND_DATAA leftover;
    HANDLE scan=FindFirstFileA("relay.cmd.read.*",&leftover);
    check(scan==INVALID_HANDLE_VALUE,"completed command leaked a claim file");
    if(scan!=INVALID_HANDLE_VALUE)FindClose(scan);
    char cmd[64];sprintf(cmd,"stop %lu",GetCurrentProcessId());
    writeInput("relay.cmd",cmd);check(ReadCommands(),"legacy stop without LF ignored");
    writeInput("relay.cmd","\nquit\nmetrics on\n");
    check(ReadCommands() && !MetricsEnabled(),"commands after quit executed");
    char line[192];
    writeInput("mission.cmd","first");afterClaim="second";
    check(TakeInput("mission.cmd",line,sizeof(line)) && !strcmp(line,"first") &&
          TakeInput("mission.cmd",line,sizeof(line)) && !strcmp(line,"second"),
          "a newer mission disappeared while reading the previous command");
}
static void checkPressure(void){
    g_isHost=1;g_me=g_hostId=1;g_waitInvite=0;g_go[0]=0;g_goSeq=0;
    g_lobby=47;g_storyChapter=3;g_chapterRev=7;
    clockMs+=5000;snapshots=0;PartyTick();++g_chapterRev;
    clockMs+=1000;PartyTick();
    printf("No pong, 3 guests over two ticks: %d party updates\n",snapshots);
    check(snapshots==6,"lost pong blocked a new chapter or ready snapshot");
    PartyMsg pong={0};pong.type='P';pong.lobby=g_lobby;pong.probe=clockMs;
    clockMs+=25;PartyReceive(3,FindPeer(3),(char*)&pong,sizeof(pong));
    pong.probe-=1000;PartyReceive(3,FindPeer(3),(char*)&pong,sizeof(pong));
    check(FindPeer(3)->ping==25,"a late pong replaced a newer RTT");
    PartyReceive(4,FindPeer(4),(char*)&pong,sizeof(pong));
    check(FindPeer(4)->ping==1025,"valid pong over one second discarded");
    PartyMsg m={0};m.type='R';m.chapter=3;m.revision=8;m.lobby=g_lobby;m.probe=clockMs-24;m.mask=0;
    Peer* p=FindPeer(3);PartyReceive(3,p,(char*)&m,sizeof(m));
    --m.probe;m.mask=1;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(!p->ready,"older Ready undid a more recent Cancel");
    DropPeer((int)(p-g_peers),"test reconnect");
    p=&g_peers[g_npeers++];*p=(Peer){0};p->id=3;p->s=INVALID_SOCKET;
    PartyReceive(3,p,(char*)&m,sizeof(m));
    check(!p->ready,"old Ready applied before a reconnect snapshot");
    clockMs+=1000;PartyTick();PartyReceive(3,p,(char*)&m,sizeof(m));
    check(!p->ready,"old Ready matched a new connection to the same lobby");
    m.probe=0;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(p->ready,"legacy Ready was blocked after reconnect");
    m.mask=0;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(!p->ready,"legacy Cancel was blocked after reconnect");
    m.probe=clockMs;m.mask=1;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(p->ready,"new vote was blocked after reconnect");
    ++m.probe;m.mask=0;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(!p->ready,"new Cancel was blocked after reconnect");
    g_isHost=0;g_me=3;g_waitInvite=1;
    m.type='S';m.probe=clockMs+40000;m.mask=3;memcpy(m.id,ids,sizeof(ids));
    PartyReceive(1,NULL,(char*)&m,sizeof(m));
    slept=0;failing=1;PartyCommand("ready 1 47 8");failing=0;
    printf("Busy vote: %d attempts, %lu ms scheduled sleep\n",voteAttempts,slept);
    check(voteAttempts==1 && !slept,"ready blocked the shared pump");
    clockMs+=100;FlushVote();FlushVote();
    check(votes==1 && lastVote==1 && voteProbe==m.probe,"recovered vote lost its snapshot or duplicated");
    failing=1;PartyCommand("ready 1 47 8");PartyCommand("ready 0 47 8");failing=0;
    ++m.probe;m.mask=0;PartyReceive(1,NULL,(char*)&m,sizeof(m));
    clockMs+=100;FlushVote();
    check(votes==2 && !lastVote && voteProbe==m.probe+1,
          "same-tick Cancel was lost or renumbered during a routine party update");
    failing=1;PartyCommand("ready 1 47 8");failing=0;
    clockMs+=1600;FlushVote();check(votes==2,"expired vote was submitted");
    failing=1;PartyCommand("ready 1 47 8");failing=0;
    ++m.revision;++m.probe;m.mask=3;PartyReceive(1,NULL,(char*)&m,sizeof(m));
    clockMs+=100;FlushVote();check(votes==2,"pending vote crossed a chapter revision");
    failing=1;PartyCommand("ready 1 47 9");failing=0;
    ++g_lobby;
    FlushVote();check(votes==2,"pending vote crossed rooms");
    check(reported("readyMask=0\n"),"old ready mask crossed a room change with the same players");
}
static void checkVoteWrap(void){
    g_isHost=1;g_me=1;g_waitInvite=0;g_lobby=49;clockMs=0xfffffffeu;
    DropPeer((int)(FindPeer(3)-g_peers),"test clock rollover");
    Peer* p=&g_peers[g_npeers++];*p=(Peer){0};p->id=3;p->s=INVALID_SOCKET;
    PartyTick();
    PartyMsg m={0};Snapshot(&m);
    g_isHost=0;g_me=3;g_waitInvite=1;
    PartyReceive(1,NULL,(char*)&m,sizeof(m));
    PartyCommand("ready 1 49 9");check(voteProbe==0xfffffffeu,"initial vote near wrap");
    PartyCommand("ready 0 49 9");check(voteProbe==0xffffffffu,"double vote near wrap");
    clockMs=0;m.probe=0;PartyReceive(1,NULL,(char*)&m,sizeof(m));
    m.probe=0xfffffffeu;PartyReceive(1,NULL,(char*)&m,sizeof(m));
    check(CurrentSnapshot(clockMs) && g_snapshot.probe==0,"snapshot at tick zero was not current");
    PartyCommand("ready 1 49 9");check(voteProbe==1,"wrapped vote used legacy zero");
    g_isHost=1;g_me=1;g_waitInvite=0;
    m.type='R';m.probe=0xffffffffu;m.mask=0;PartyReceive(3,p,(char*)&m,sizeof(m));
    m.probe=1;m.mask=1;PartyReceive(3,p,(char*)&m,sizeof(m));
    m.probe=0xffffffffu;m.mask=0;PartyReceive(3,p,(char*)&m,sizeof(m));
    check(p->ready && p->vote==1,"pre-wrap Cancel undid a post-wrap Ready");
    g_isHost=0;g_me=3;g_waitInvite=1;clockMs=100;
}
static void checkDelayedSamples(void){
    unsigned long bytes=metricBytes;
    clockMs+=1000;sampleFrame(3,1,12,23);
    check(metricBytes>bytes,"current remote progress missing");
    bytes=metricBytes;
    sampleFrame(3,1,12,25);  // Accepted but too soon for another disk write.
    clockMs+=1000;sampleFrame(3,1,12,22);
    check(metricBytes==bytes,"delayed MD replaced a newer sequence");
    sampleFrame(3,1,12,24);
    check(metricBytes==bytes,"write throttling lost the newest accepted sequence");
    PartyReceive(3,FindPeer(3),"MC\1",3);loaded(3,12);
    clockMs+=1000;sampleFrame(3,1,13,1);
    check(metricBytes>bytes,"first sample of a new epoch missing");
    bytes=metricBytes;
    // MD is unordered and can precede its own ML on the control channel.
    clockMs+=1000;sampleFrame(3,1,12,24);
    check(metricBytes==bytes,"delayed MD replaced a newer epoch before ML");
    check(FindPeer(3)->metrics.epoch==12,"optional samples changed the load ACK");
    PartyReceive(3,FindPeer(3),"MC\1",3);
    strcpy(g_go,"2|L02_Test");clockMs+=1000;sampleFrame(3,2,1,1);
    check(metricBytes>bytes,"previous mission blocked new remote progress");
    strcpy(g_go,"1|L01_Test");loaded(3,12);
}
int main(void){
    SteamAPI_ISteamMatchmaking_GetLobbyOwner=owner;
    SteamAPI_ISteamMatchmaking_GetNumLobbyMembers=members;
    SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex=member;
    SteamAPI_ISteamFriends_GetFriendCount=friends;
    SteamAPI_ISteamFriends_GetFriendByIndex=friendAt;
    SteamAPI_ISteamFriends_GetFriendPersonaName=nickname;
    SteamAPI_ISteamFriends_GetPersonaName=self;
    SteamAPI_SteamNetworkingIdentity_SetSteamID64=ident;
    SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser=closePeer;
    SteamAPI_ISteamNetworkingMessages_SendMessageToUser=transmit;
    g_isHost=g_inLobby=1;g_lobbyType=0;g_hostId=g_me=1;g_lobby=23;g_mm=g_fr=(void*)1;
    strcpy(g_mode,"Story");strcpy(g_go,"1|L01_Test");strcpy(g_dir,".");
    g_npeers=3;
    for(int i=0;i<3;i++){g_peers[i].id=ids[i+1];g_peers[i].s=INVALID_SOCKET;}
    RefreshFriends();
    printf("128 friends: %d membership calls\n",apiCalls);
    check(g_listedCount==127 && apiCalls<=6,"friend list repeats roster lookup per user");
    failing=1;apiCalls=0;PartyTick();failing=0;
    printf("3 backpressured peers: %d attempts, %lu ms scheduled sleep, %d membership calls\n",attempts,slept,apiCalls);
    check(attempts==3 && !slept,"periodic controls stalled the shared pump");
    check(apiCalls<=6,"party and metrics read different rosters in one tick");
    Peer* p=FindPeer(3);
    failing=1;
    for(int i=0;i<EVENT_CAPACITY+3;i++)ForwardGame(p,"FOCK1\nop",8);
    ForwardGame(p,"live",4);
    check(g_tx==4 && !slept && g_sendDrops==3 && p->events.count==EVENT_CAPACITY,
          "script queue exceeded budget or blocked ordinary packets");
    failing=0;clockMs+=EVENT_TTL_MS;
    for(int i=0;i<EVENT_CAPACITY;i++)FlushEvents(p);
    check(g_tx==4 && g_sendDrops==EVENT_CAPACITY+3 && !p->events.count,"expired operations were replayed");
    MetricsCommand("metrics on");
    PartyReceive(3,FindPeer(3),"MC\1",3);
    loaded(3,12);loaded(3,11);
    check(reported("ackEpoch2=12\n"),"old load acknowledgement replaced a new epoch");
    ids[2]=5;loaded(3,99);
    check(FindPeer(3)->metrics.epoch==12 && reported("loadedMask=1\n"),
          "ACK from a guest outside the roster counted as ready");
    ids[2]=3;
    loaded(3,12);
    sample(3);check(metricBytes!=0,"consented sample missing");
    checkDelayedSamples();
    lastGrant=1;MetricsCommand("metrics off");
    check(lastGrant==0 && !FindPeer(3)->metrics.consent,"host opt-out did not revoke a consenting peer");
    MetricsCommand("metrics on");PartyReceive(3,FindPeer(3),"MC\1",3);
    // A lower-numbered guest departs. Guest 3 should retain its own ACK.
    DropPeer(0,"test");ids[1]=3;ids[2]=4;count=3;
    check(reported("ackEpoch1=12\n"),"slot change discarded a live player's acknowledgement");
    // Reconnect as the same participant in the same slot before the TTL.
    ids[1]=2;ids[2]=3;ids[3]=4;count=4;
    g_peers[2]=(Peer){0};g_peers[2].id=2;g_peers[2].s=INVALID_SOCKET;g_npeers=3;
    failing=1;ForwardGame(FindPeer(3),"FOCK1\nop",8);failing=0;
    DropPeer((int)(FindPeer(3)-g_peers),"test reconnect");
    g_peers[2]=(Peer){0};g_peers[2].id=3;g_peers[2].s=INVALID_SOCKET;g_npeers=3;
    clockMs+=1000;
    check(!FindPeer(3)->events.count && g_sendDrops==EVENT_CAPACITY+4,"pending script crossed a disconnect");
    check(!FindPeer(3)->metrics.sampleMission,"reconnect retained another connection's progress");
    check(reported("loadedMask=1\n"),"reconnect retained expired peer state");
    PartyReceive(3,FindPeer(3),"MC\1",3);loaded(3,12);
    check(!FindPeer(3)->metrics.consent && !FindPeer(3)->metrics.epoch,
          "late consent or load ACK applied before a reconnect snapshot");
    PartyTick();
    unsigned long before=metricBytes;sample(3);
    check(metricBytes==before,"consent transferred to another connection");
    loaded(3,22);check(reported("ackEpoch2=22\n"),"fresh acknowledgement failed");
    clockMs+=5000;loaded(3,21);
    check(!reported("ackEpoch2=21\n"),"delayed old acknowledgement resurrected after TTL");
    loaded(3,22);checkSlotSummary();
    ++g_lobby;
    check(reported("metrics=0\n") && reported("loadedMask=1\n"),"ack or consent crossed lobby boundary");
    g_isHost=0;g_me=3;g_waitInvite=1;
    MetricsCommand("metrics on");
    // A rapid off/on between two refreshes must reach the host as a revocation
    // first. Otherwise it keeps runSent and never sends the cleared run tag again.
    MetricsRecv(1,NULL,0,"MC\1",3);
    MetricsRecv(1,NULL,0,"MR0123456789abcdef",18);
    check(metricRunTag[0]!=0,"missing run label before toggle");
    failing=1;MetricsCommand("metrics off");failing=0;
    MetricsCommand("metrics on");
    PartyTick();check(lastGrant==0 && !metricRunTag[0],"rapid opt-in lost pending revocation");
    PartyTick();check(lastGrant==1,"consent did not resume after revocation");
    MetricsCommand("metrics off");check(lastGrant==0,"opt-out waited for periodic refresh");
    MetricsCommand("metrics on");
    MetricsRecv(1,NULL,0,"MC\1",3);
    ids[2]=5;lastGrant=-1;acksSent=samplesSent=0;
    unsigned long previousBytes=metricBytes;
    clockMs+=1000;PartyTick();
    check(MetricsEnabled() && !metricHostAccept && lastGrant==0 && !samplesSent && !acksSent &&
          metricBytes==previousBytes,"missing self sent telemetry or invented an ACK");
    MetricsCommand("metrics loaded 1 10");PartyTick();
    check(acksSent==1 && lastGrant==0 && !samplesSent,"telemetry suspension blocked an independent load ACK");
    ids[2]=3;PartyTick();
    check(lastGrant==1 && !samplesSent,"guest resumed sharing before a fresh grant");
    PartyReceive(1,NULL,"MC\1",3);PartyTick();
    check(samplesSent==1 && MetricsEnabled(),"same-session opt-in did not recover after the roster returned");
    MetricsCommand("metrics frame 1 11 19 1 2 3 4 0");
    MetricsCommand("metrics loaded 1 12");
    uint32_t values[METRIC_FIELDS]={0};MetricsValues(values);
    check(values[6]==1 && !values[7],"new load reported previous frame");
    MetricsCommand("metrics frame 1 11 20 1 2 3 4 0");
    check(metricAckEpoch==12,"delayed frame regressed local acknowledgement");
    MetricsCommand("metrics frame 1 12 23 1 2 3 4 0");
    MetricsCommand("metrics frame 1 12 22 1 2 3 4 0");
    memset(values,0,sizeof(values));MetricsValues(values);
    check(values[7]==12 && values[8]==23,"older sample replaced a newer snapshot");
    strcpy(g_go,"2|L02_Test");MetricsCommand("metrics frame 2 1 1 1 2 3 4 0");
    memset(values,0,sizeof(values));MetricsValues(values);
    check(values[5]==2 && values[7]==1 && values[8]==1,"new mission blocked by previous epoch");
    g_storySession=1;g_goSeq=2;
    GuestMission(" +99999999|L03_Bad");
    GuestMission("003|L03_Bad");
    GuestMission("3|L03_Bad/more");
    GuestMission("");
    check(g_goSeq==2 && !strcmp(g_go,"2|L02_Test"),"malformed metadata advanced the mission");
    GuestMission("3|L03_Test");
    check(g_goSeq==3 && !strcmp(g_go,"3|L03_Test"),"valid mission blocked by malformed metadata");
    checkCommands();checkStatusPublish();checkPressure();checkVoteWrap();checkReceiveBatch();
    return failures!=0;
}
"""

def check_party_state(root):
    with tempfile.TemporaryDirectory() as work:
        (Path(work)/'party.c').write_text(PARTY_CASES,encoding='utf-8')
        subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /W3 '
                       f'/D_CRT_SECURE_NO_WARNINGS /I"{root / "relay"}" party.c '
                       '/link ws2_32.lib advapi32.lib',cwd=work,shell=True,check=True,timeout=60)
        subprocess.run([Path(work)/'party.exe'],cwd=work,check=True,timeout=10)


def test(root, tmp):
    build = root/'relay/build'
    mock = build/'mock/steam_api.dll'
    if b'FOC_MOCK_CALLBACKS' not in mock.read_bytes():
        raise RuntimeError('Build the callback fixture DLL first')
    processes = []
    probe = build_probe(root,tmp)
    writers = {}
    host_id = 76561198000003001
    guest_id = host_id+1

    def start(name, ident, *args, flag=None):
        d = tmp/name
        d.mkdir()
        exe = d/'FoCRelay.exe'
        shutil.copyfile(build/exe.name, exe)
        shutil.copyfile(mock, d/'steam_api.dll')
        env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), FOC_MOCK_STEAMID=str(ident),
                   FOC_MOCK_NAME=name+'|mock', FOC_MOCK_CALLBACKS='1')
        if flag: env[flag] = "1"
        processes.append(subprocess.Popen([exe,*args], cwd=d, env=env,
                                          creationflags=subprocess.CREATE_NO_WINDOW))
        writers[d]=processes[-1].pid
        return d

    def panel(folder,count,slot,mask,ack=0,*commands):
        args=[str(x) for x in (writers[folder],count,slot,mask,ack)]
        subprocess.run([probe,*args,*commands],cwd=folder,check=True,timeout=10)

    def listener(name, ident):
        with udp() as s:
            port = str(s.getsockname()[1])
        d = start(name,ident,'join','wait',port)
        wait(d,lambda s:s.get('state')=='waiting for invitation')
        return d

    def event(d, cb, lobby, app=213120):
        write(d,'callback.mock',f'{cb} {host_id} {lobby} {app}')
        wait(d,lambda s:not (d/'callback.mock').exists())

    try:
        for flag, reason in [('OTHER','wrong Steam AppID'), ('OFFLINE','Steam offline'),
                             ('NOLICENSE','Steam license unavailable')]:
            d = start(flag,host_id,'host','0','4','Story','-','private',flag='FOC_TEST_'+flag)
            assert processes[-1].wait(timeout=8)==7
            final = status(d)
            assert final['state']==reason and final['lobby']=='0'
            assert not (d/'steam_appid.txt').exists()
        processes.clear()  # all negative fixtures exited with code 7
        host = start('host',host_id,'host','0','4','Story','-','private')
        lobby = wait(host,lambda s:int(s.get('lobby',0))>0)['lobby']
        guest = listener('guest',guest_id)
        roster = host/'friends.txt'
        wait(host,lambda s:roster.is_file() and f'{guest_id}|guest mock' in roster.read_text('utf8').splitlines())
        assert published(host)['inviteResult']==''
        write(host,'relay.cmd','invite')
        dialog = host/'dialog.mock'
        wait(host,lambda s:dialog.exists() and dialog.read_text()==lobby)
        event(guest,503,lobby,480)
        assert published(guest)['pendingLobby']=='0'
        event(guest,503,lobby)
        s = wait(guest,lambda s:s.get('pendingLobby')==lobby)
        assert s['pendingName']=='host mock' and s['lobby']=='0'
        write(guest,'relay.cmd',f'accept {int(lobby)+1}')
        wait(guest,lambda s:not (guest/'relay.cmd').exists())
        time.sleep(.2)
        pending = published(guest)
        assert pending['lobby']=='0' and pending['pendingLobby']==lobby
        panel(guest,0,-1,0,0,'accept '+lobby)
        wait(guest,lambda s:s.get('lobby')==lobby and s['pendingLobby']=='0')
        wait(host,lambda s:s.get('peers')=='1' and str(guest_id) not in roster.read_text('utf8'))
        overlay = listener('overlay',guest_id+1)
        for i, (tag, mode) in enumerate([('1','Escalation'),('0','Story')]):
            wrong = int(lobby)+100+i
            fake = tmp/'foc_mock_steam'/'lobbies'/f'{wrong}.txt'
            fake.write_text(f'owner={host_id}\nmember={host_id}\nfoccoop={tag}\nmode={mode}\n', 'ascii')
            event(overlay,333,wrong)
            # The two rejections have identical status. Wait for this attempt's
            # completion after LeaveLobby, not the preceding status snapshot.
            wait(overlay,lambda s:s.get('state')=='incompatible lobby' and s.get('lobby')=='0'
                 and (overlay/'relay.log').read_text(errors='replace').count('state: incompatible lobby')>=i+1)
            assert f'member={guest_id+1}' not in fake.read_text()
        event(overlay,333,lobby)
        wait(overlay,lambda s:s.get('lobby')==lobby)
        wait(host,lambda s:s.get('peers')=='2')
        fourth = listener('fourth',guest_id+2)
        event(fourth,333,lobby)
        wait(fourth,lambda s:s.get('lobby')==lobby)
        wait(host,lambda s:s.get('peers')=='3')
        for chapter in ('1','0','13'):
            write(host,'chapter.cmd',lobby+' '+chapter)
            for slot,peer in enumerate((host,guest,overlay,fourth)):
                observed=wait(peer,lambda s:s.get('chapter')==chapter)
                assert observed['selfSlot']==str(slot)
                assert observed['readyMask']==('0' if chapter=='0' else '1')
            if chapter=='0':
                vote(guest)
                wait(guest,lambda s:not (guest/'relay.cmd').exists())
                continue
            for peer in (guest,overlay,fourth):
                vote(peer)
            for slot,peer in enumerate((host,guest,overlay,fourth)):
                wait(peer,lambda s:s.get('readyMask')=='15' and all(int(s['ping'+str(i)])>=0 for i in range(1,4)))
                panel(peer,4,slot,15)
        # Same chapter but different difficulty invalidates previous votes.
        for difficulty in (1,3):
            write(host,'chapter.cmd',lobby+' 13 '+str(difficulty))
            for peer in (host,guest,overlay,fourth):
                observed=wait(peer,lambda s:s.get('difficulty')==str(difficulty))
                assert observed['readyMask']=='1' and observed['chapter']=='13'
            assert int(observed['writtenAt'])>0
            # A click left in the queue while the host changed difficulty is stale.
            old=int(observed['chapterRev'])-1
            write(guest,'relay.cmd',f'ready 1 {lobby} {old}')
            wait(guest,lambda s:not (guest/'relay.cmd').exists())
            for peer in (overlay,fourth):
                vote(peer)
            wait(host,lambda s:s.get('readyMask')=='13')
            vote(guest)
            wait(host,lambda s:s.get('readyMask')=='15')
        vote(guest,False)
        wait(host,lambda s:s.get('readyMask')=='13')
        # No diagnostic data before opt-in. The host can receive only
        # structured counters from the particular guest that consented.
        assert not list(host.glob('FoC-*.log'))
        # Two commands can arrive between polls. Apply both in file order.
        panel(host,4,0,13,0,'metrics off','metrics on')
        wait(host,lambda s:s.get('metrics')=='1')
        wait(host,lambda s:bool(list(host.glob('FoC-*-slot1-*.log'))))
        assert not list(host.glob('FoC-*-slot2-*.log'))
        assert not list(guest.glob('FoC-*-local0-*.log'))
        write(guest,'relay.cmd','metrics on')
        wait(guest,lambda s:s.get('metrics')=='1')
        wait(host,lambda s:bool(list(host.glob('FoC-*-slot2-*.log'))))
        log=next(host.glob('FoC-*-slot2-*.log'))
        def labels(folder, slot):
            return {tag for path in folder.glob(f'FoC-*-{slot}-*.log')
                    for tag in re.findall(r' run=([0-9a-f]{32}) ',path.read_text())}
        wait(guest,lambda s:bool(labels(guest,'local0')))
        consented = labels(host,'slot1')
        assert len(consented) == 1 and consented == labels(host,'slot2') == labels(guest,'local0')
        assert not list(host.glob('FoC-*-slot3-*.log'))
        assert not list(host.glob('FoC-*-slot4-*.log'))
        write(guest,'relay.cmd','metrics off')
        wait(guest,lambda s:s.get('metrics')=='0')
        time.sleep(1.2)
        data=log.read_text()
        local_log=next(guest.glob('FoC-*-local0-*.log'))
        local_data=local_log.read_text()
        assert 'player=2' in data and 'chapter=13' in data and 'guest' not in data and str(guest_id) not in data
        time.sleep(1.4)
        assert data==log.read_text() and local_data and local_data==local_log.read_text()
        # A stale roster must not remove a different player. Guest cannot kick.
        write(host,'relay.cmd',f'kick 3 {guest_id}')
        write(guest,'relay.cmd',f'kick 3 {guest_id+2}')
        for peer in (host,guest):
            wait(peer,lambda s:not (peer/'relay.cmd').exists())
        assert published(host)['peers']=='3'
        write(host,'relay.cmd',f'kick 3 {guest_id+2}')
        wait(host,lambda s:s.get('peers')=='2' and s.get('readyMask')=='5')
        wait(fourth,lambda s:'removed by host' in s.get('state',''))
        # Issue a real relay mission in this isolated mock lobby. One guest
        # can opt in while a second remains entirely absent from the log.
        vote(guest)
        wait(host,lambda s:s.get('readyMask')=='7')
        with udp() as game:
            write(host,'mission.cmd',f'{lobby} 1 {game.getsockname()[1]} L13_Test')
            wait(guest,lambda s:s.get('go')=='1|L13_Test')
            write(guest,'relay.cmd','metrics frame 1 32 41 1 4 5 256 1')
            wait(guest,lambda s:not (guest/'relay.cmd').exists())
            assert data==log.read_text() # still disabled
            write(guest,'relay.cmd','metrics on')
            wait(guest,lambda s:s.get('metrics')=='1')
            wait(host,lambda s:log.stat().st_size>len(data))
            label = ' run=' + next(iter(consented)) + ' '
            wait(guest,lambda s:label in local_log.read_text()[len(local_data):])
            for invalid in ['metrics frame 2 32 42 1 4 5 256 1','metrics frame 1 32 43 1 4 99 256 1',
                            'metrics frame 1 32 44 1 4 5 256 1 arbitrary']:
                write(guest,'relay.cmd',invalid)
                wait(guest,lambda s:not (guest/'relay.cmd').exists())
            time.sleep(1.3)
            assert 'epoch=' not in log.read_text()
            write(guest,'relay.cmd','metrics frame 1 32 45 1 4 5 256 1')
            row='epoch=32 seq=45 release=1 obj=2 markers=4 actions=255 flags=1'
            wait(host,lambda s:row in log.read_text() and s.get('loadedMask')=='3' and s.get('ackEpoch1')=='32')
            panel(host,3,0,7,32)
            assert not list(host.glob('FoC-*-slot3-*.log'))
            wait(host,lambda s:s.get('loadedMask')=='1',timeout=12) # no more game ACKs
            assert 'epoch=' not in log.read_text().splitlines()[-1]
            write(guest,'relay.cmd','metrics off')
            wait(guest,lambda s:s.get('metrics')=='0')
            write(guest,'relay.cmd','metrics loaded 1 77')
            wait(host,lambda s:s.get('ackEpoch1')=='77' and s.get('loadedMask')=='3')
            panel(host,3,0,7,77)
            print('PASS: native panel mailbox against mock relays, listener, all four slots, commands and live ACKs')
            print('PASS: shared run, consent/revocation, expired readiness, stale mission, invalid sample')
        assert not list(tmp.rglob('*.invite'))
        write(host,'relay.cmd','quit')
        for process in processes:
            assert process.wait(timeout=10)==0
        assert not roster.exists()
        print('PASS: app/login/license checks, dialog request, four mock members, RTT, opt-in telemetry/revocation, ready/reset/cancel, slot-safe removal, private roster, pending-only 503, exact accept, overlay 333, incompatible lobby rejection')
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
    check_party_state(root)
    with tempfile.TemporaryDirectory() as d:
        test(root,Path(d))
