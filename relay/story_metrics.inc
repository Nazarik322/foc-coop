/* Fixed-size, in-lobby Steam control frames. Never read or transmit log text.
 * ML = required load ack. MC = consent handshake. MD = opt-in counters.
 * MR = one anonymous run label for two consenting peers.
 * All identifiers stay in RAM. Filenames contain only local session and slot. */
#include <bcrypt.h>
#pragma comment(lib,"bcrypt.lib")
static int metricConsent, metricHostAccept, metricLoadedSeq;
static int metricAckEpoch,metricPeerEpoch[4];
static DWORD metricLast[5], metricLoadedAt[4], metricGrantAt;
static uint64_t metricWriter[4], metricLoader[4], metricOwner, metricGrant[4];
static int metricGuestSeq[4], metricPart[4], metricWasOn[4];
static unsigned long metricBytes;
static char metricSession[64];
/* The old session field identifies a local writer (start time and PID).
   It cannot correlate two PCs. Never send that field or a lobby identifier. */
static unsigned char metricRun[16];
static char metricRunTag[38];
static uint64_t metricRunLobby,metricRunOwner,metricRunSent[4];
static void MetricsResetRun(void) {
    metricRunTag[0]=0;
    memset(metricRunSent,0,sizeof(metricRunSent));
}
static void MetricsSetRun(const unsigned char* value) {
    memcpy(metricRun,value,sizeof(metricRun));
    strcpy(metricRunTag," run=");
    for(int i=0;i<16;++i)sprintf(metricRunTag+5+i*2,"%02x",(unsigned)value[i]);
}
static void MetricsRunScope(void) {
    const uint64_t owner=g_isHost?g_me:g_hostId;
    if(metricRunLobby!=g_lobby || metricRunOwner!=owner) {
        MetricsResetRun();
        metricRunLobby=g_lobby;metricRunOwner=owner;
    }
}
/* Optional progress sample. Only bounded unsigned values travel over the
   existing Steam channel. No file contents, free-form text or identifiers. */
enum { METRIC_FIELDS=14, METRIC_SIZE=2+METRIC_FIELDS*4 };
static uint32_t metricProgress[7];
static DWORD metricFrameAt,metricAckAt;
static int metricFrameSeq;
static int MetricsEnabled(void);
static int ValidProgress(const uint32_t* p) {
    return p[0]>0 && p[0]<=2147483647 && p[1]>0 && p[1]<=2147483647 &&
           p[2]<=1 && p[3]<=201 && p[4]<=65 && p[5]<=256 && p[6]<=7;
}
static int MetricsSequence(void){
    int n=0; char sep=0;
    return sscanf(g_go,"%9d%c",&n,&sep)==2 && sep=='|' && n>0 ? n : 0;
}
static void MetricsCommand(const char *cmd){
    if (!g_inLobby || !g_lobby) return;
    if (!strcmp(cmd,"metrics on")) {
        metricConsent=1; metricOwner=g_isHost?g_me:g_hostId;
    } else if (!strcmp(cmd,"metrics off")) {
        metricConsent=0; metricHostAccept=0; memset(metricGrant,0,sizeof(metricGrant));
        metricFrameAt=0;metricGrantAt=0;memset(metricWasOn,0,sizeof(metricWasOn));
        if(!g_isHost)MetricsResetRun();
        else memset(metricRunSent,0,sizeof(metricRunSent));
    } else if (!strncmp(cmd,"metrics frame ",14) && MetricsEnabled()){
        int n=0; uint32_t p[7]; char extra;
        if(sscanf(cmd+14,"%9d %10u %10u %1u %3u %2u %3u %1u %c",&n,&p[0],&p[1],&p[2],
                  &p[3],&p[4],&p[5],&p[6],&extra)!=8 || n<=0 || n!=MetricsSequence() || !ValidProgress(p)) return;
        memcpy(metricProgress,p,sizeof(p));metricFrameSeq=n;metricFrameAt=GetTickCount();
        if(!g_isHost){metricLoadedSeq=n;metricAckEpoch=(int)p[0];metricAckAt=metricFrameAt;}
    } else if (!strncmp(cmd,"metrics loaded ",15)){
        int n,epoch; char tail;
        if(!g_isHost && sscanf(cmd+15,"%9d %10d %c",&n,&epoch,&tail)==2 &&
           n>0 && n==MetricsSequence() && epoch>0) {
            metricLoadedSeq=n;metricAckEpoch=epoch;metricAckAt=GetTickCount();
        }
    }
}
static int MetricsEnabled(void){
    return metricConsent && metricOwner && metricOwner==(g_isHost?g_me:g_hostId) &&
        g_inLobby && g_lobby && (g_isHost?PrivateStory():g_waitInvite);
}
static void MetricsValues(uint32_t *v){
    v[0]=(uint32_t)g_tx; v[1]=(uint32_t)g_rx;
    v[2]=(uint32_t)g_sendDrops; v[3]=(uint32_t)g_localDrops;
    v[4]=g_storyChapter; v[5]=MetricsSequence();
    v[6]=v[5]!=0 && (g_isHost || (v[5]==(uint32_t)metricLoadedSeq && GetTickCount()-metricAckAt<3200));
    if(metricFrameAt && v[5]==(uint32_t)metricFrameSeq && GetTickCount()-metricFrameAt<3200)
        memcpy(v+7,metricProgress,sizeof(metricProgress));
}
static void MetricsWrite(int i,uint64_t who,const uint32_t* v){
    if(i<0 || i>4 || !MetricsEnabled() || metricBytes>=2097152 ||
       v[4]>13 || v[5]>999999999 || v[6]>1) return;
    DWORD now=GetTickCount();
    if(metricLast[i] && now-metricLast[i]<950) return;
    metricLast[i]=now;
    SYSTEMTIME t; GetSystemTime(&t);
    if (!metricSession[0]) sprintf(metricSession,"%04u%02u%02u-%02u%02u%02u-%lu",
        t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,GetCurrentProcessId());
    char row[480],name[160];
    int part=0;
    if(i<4) {
        if(metricWriter[i]!=who){metricWriter[i]=who;metricPart[i]++;}
        part=metricPart[i];
    }
    sprintf(name,"FoC-%s-%s%d-%d.log",metricSession,i==4?"local":"slot",i==4?0:i+1,part);
    const char* run=g_isHost || (metricHostAccept && now-metricGrantAt<3000) ? metricRunTag : "";
    int len=sprintf(row,"%04u-%02u-%02uT%02u:%02u:%02uZ session=%s%s player=%d part=%d tx=%u rx=%u steamDrops=%u localDrops=%u chapter=%u mission=%u loaded=%u\n",
        t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,metricSession,run,i==4?0:i+1,part,v[0],v[1],v[2],v[3],v[4],v[5],v[6]);
    if(v[5] && v[5]==(uint32_t)MetricsSequence() && ValidProgress(v+7)) {
        len+=sprintf(row+len-1," epoch=%u seq=%u release=%u obj=%d markers=%d actions=%d flags=%u\n",
            v[7],v[8],v[9],(int)v[10]-2,(int)v[11]-1,(int)v[12]-1,v[13])-1;
    }
    if(metricBytes+len>2097152) return;
    HANDLE h=CreateFileA(name,FILE_APPEND_DATA,FILE_SHARE_READ,NULL,OPEN_ALWAYS,
                         FILE_ATTRIBUTE_NORMAL|FILE_FLAG_OPEN_REPARSE_POINT,NULL);
    if(h==INVALID_HANDLE_VALUE)return;
    BY_HANDLE_FILE_INFORMATION info;
    DWORD done=0;
    if(GetFileInformationByHandle(h,&info) && info.nNumberOfLinks==1 &&
       !(info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) && !info.nFileSizeHigh &&
       info.nFileSizeLow+len<=2097152 && WriteFile(h,row,len,&done,NULL))metricBytes+=done;
    CloseHandle(h);
}
static void MetricsRecv(uint64_t sid,int slot,const char* data,int size){
    if(!g_inLobby || !g_lobby || size<2 || data[0]!='M') return;
    MetricsRunScope();
    if(!g_isHost){
        if(slot==0 && sid==g_hostId && size==3 && data[1]=='C'){
            metricGrantAt=GetTickCount();metricHostAccept=data[2]==1;
            if(!metricHostAccept)MetricsResetRun();
        } else if(slot==0 && sid==g_hostId && size==18 && data[1]=='R' &&
                  MetricsEnabled() && metricHostAccept && GetTickCount()-metricGrantAt<3000) {
            MetricsSetRun((const unsigned char*)data+2);
        }
        return;
    }
    if(!PrivateStory() || slot<1 || slot>3 || !sid)return;
    uint64_t ids[4]={0};
    if(StoryMembers(ids)<=slot || ids[slot]!=sid)return;
    if(size==10 && data[1]=='L'){
        int seq,epoch; memcpy(&seq,data+2,4);memcpy(&epoch,data+6,4);
        if(seq>0 && seq==MetricsSequence() && epoch>0){
            metricPeerEpoch[slot]=epoch;
            metricLoader[slot]=sid; metricGuestSeq[slot]=seq; metricLoadedAt[slot]=GetTickCount();
        }
    } else if(size==3 && data[1]=='C'){
        metricWasOn[slot]=data[2]==1 && MetricsEnabled();
        metricGrant[slot]=metricWasOn[slot]?sid:0;
        if(!metricWasOn[slot])metricRunSent[slot]=0;
    } else if(size==METRIC_SIZE && data[1]=='D' && MetricsEnabled() && metricWasOn[slot] && metricGrant[slot]==sid){
        uint32_t v[METRIC_FIELDS]; memcpy(v,data+2,sizeof(v));
        if(v[5]!=(uint32_t)MetricsSequence() || (v[7] && !ValidProgress(v+7))) return;
        MetricsWrite(slot,sid,v);
    }
}
static void MetricsTick(void){
    if(!g_inLobby || !g_lobby || (!PrivateStory() && !g_waitInvite))return;
    uint32_t v[METRIC_FIELDS]={0}; MetricsValues(v);
    int on=MetricsEnabled();
    char grant[3]={'M','C',(char)on};
    MetricsRunScope();
    if(on && g_isHost && !metricRunTag[0]) {
        unsigned char run[16];
        if(BCryptGenRandom(NULL,run,sizeof(run),BCRYPT_USE_SYSTEM_PREFERRED_RNG)==0)MetricsSetRun(run);
    }
    if(on) MetricsWrite(g_isHost?0:4,g_me,v);
    if(g_isHost){
        uint64_t ids[4]={0}; int n=StoryMembers(ids);
        for(int i=1;i<4;i++){
            if(!on || i>=n || (metricWriter[i] && metricWriter[i]!=ids[i])) {
                metricWasOn[i]=0; metricGrant[i]=0; if(i>=n || metricWriter[i]!=ids[i])metricWriter[i]=0;
                metricRunSent[i]=0;
            }
            if(i>=n || !ids[i])continue;
            if(SendTo(ids[i],grant,3,SEND_RELIABLE_NONAGLE,CH_CTRL) && on &&
               metricRunTag[0] && metricGrant[i]==ids[i] && metricRunSent[i]!=ids[i]){
                char label[18]={'M','R'};
                memcpy(label+2,metricRun,sizeof(metricRun));
                if(SendTo(ids[i],label,sizeof(label),SEND_RELIABLE_NONAGLE,CH_CTRL))
                    metricRunSent[i]=ids[i];
            }
        }
    } else if(g_hostId){
        if(v[6] && metricLoadedSeq && metricLoadedSeq==MetricsSequence()){
            char ack[10]={'M','L'};memcpy(ack+2,&metricLoadedSeq,4);memcpy(ack+6,&metricAckEpoch,4);
            SendTo(g_hostId,ack,sizeof(ack),SEND_RELIABLE_NONAGLE,CH_CTRL);
        }
        SendTo(g_hostId,grant,3,SEND_RELIABLE_NONAGLE,CH_CTRL);
        if(on && metricHostAccept && GetTickCount()-metricGrantAt<3000){
            char msg[METRIC_SIZE]={'M','D'};memcpy(msg+2,v,sizeof(v));
            SendTo(g_hostId,msg,sizeof(msg),SEND_UNRELIABLE_NONAGLE,CH_CTRL);
        }
    }
}
static void MetricsStatus(FILE* f){
    int mask=0, seq=MetricsSequence();
    if(g_isHost && seq && g_inLobby && PrivateStory()){
        uint64_t ids[4]={0};int n=StoryMembers(ids);
        mask=1;
        for(int i=1;i<n && i<4;i++)if(ids[i] && metricLoader[i]==ids[i] && metricGuestSeq[i]==seq &&
            GetTickCount()-metricLoadedAt[i]<3500) {
                mask|=1<<i;
                fprintf(f,"ackEpoch%d=%d\n",i,metricPeerEpoch[i]);
            }
    }
    fprintf(f,"metrics=%d\nloadedMask=%d\n",MetricsEnabled(),mask);
}
