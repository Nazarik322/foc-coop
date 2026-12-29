/* Fixed-size, in-lobby Steam control frames. Never read or transmit log text.
 * ML = required load ack. MC = consent handshake. MD = opt-in counters.
 * MR = one anonymous run label for two consenting peers.
 * All identifiers stay in RAM. Filenames contain only local session and slot. */
#include <bcrypt.h>
#pragma comment(lib,"bcrypt.lib")
static int metricConsent, metricHostAccept, metricLoadedSeq;
static int metricRevokePending;
static int metricAckEpoch;
static DWORD metricLast, metricGrantAt;
static uint64_t metricWriter[4], metricOwner;
static int metricPart[4];
static DWORD metricFrameAt,metricAckAt;
static int metricFrameSeq;
static unsigned long metricBytes;
static char metricSession[64];
/* The old session field identifies a local writer (start time and PID).
   It cannot correlate two PCs. Never send that field or a lobby identifier. */
static unsigned char metricRun[16];
static char metricRunTag[38];
static uint64_t metricRunLobby,metricRunOwner;
static void MetricsResetRun(void) {
    metricRunTag[0]=0;
    for(int i=0;i<g_npeers;i++)g_peers[i].metrics.runSent=0;
}
static void MetricsDropPeer(uint64_t sid){
    for(int i=1;i<4;i++)if(metricWriter[i]==sid){
        metricWriter[i]=0;
    }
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
        metricOwner=0;
        metricConsent=metricHostAccept=metricRevokePending=metricLoadedSeq=metricAckEpoch=metricFrameSeq=0;
        metricFrameAt=metricGrantAt=metricAckAt=0;
        memset(metricWriter,0,sizeof(metricWriter));
        metricLast=0;
        for(int i=0;i<g_npeers;i++)memset(&g_peers[i].metrics,0,sizeof(PeerMetrics));
        metricRunLobby=g_lobby;metricRunOwner=owner;
    }
}
/* Optional progress sample. Only bounded unsigned values travel over the
   existing Steam channel. No file contents, free-form text or identifiers. */
enum { METRIC_FIELDS=14, METRIC_SIZE=2+METRIC_FIELDS*4 };
static uint32_t metricProgress[7];
static int MetricsEnabled(void);
static int ValidProgress(const uint32_t* p) {
    return p[0]>0 && p[0]<=2147483647 && p[1]>0 && p[1]<=2147483647 &&
           p[2]<=1 && p[3]<=201 && p[4]<=65 && p[5]<=256 && p[6]<=7;
}
static int MetricsSequence(void){
    int n=0; char sep=0;
    return sscanf(g_go,"%9d%c",&n,&sep)==2 && sep=='|' && n>0 ? n : 0;
}
/* During a checkpoint restart an independent load ACK may arrive before
   the next progress snapshot. A delayed frame must not undo that ACK. */
static int OlderLoad(int mission,int epoch){
    // Expiry removes readiness, not the ordering history for this mission.
    return metricLoadedSeq==mission && epoch<metricAckEpoch;
}
static void MetricsCommand(const char *cmd){
    if (!g_inLobby || !g_lobby) return;
    MetricsRunScope();
    if (!strcmp(cmd,"metrics on")) {
        metricConsent=1; metricOwner=g_isHost?g_me:g_hostId;
    } else if (!strcmp(cmd,"metrics off")) {
        int wasOn=MetricsEnabled();
        metricConsent=0; metricHostAccept=0;
        metricFrameAt=0;metricGrantAt=0;
        if(!g_isHost){
            MetricsResetRun();
            /* A quick off/on can fall entirely between ticks. Deliver MC0
               before the next MC1 so the host also resets its runSent flag. */
            if(wasOn && g_hostId)
                metricRevokePending=!SendTo(g_hostId,"MC\0",3,SEND_RELIABLE_NONAGLE,CH_CTRL);
        }
        for(int i=0;i<g_npeers;i++){
            PeerMetrics* m=&g_peers[i].metrics;
            if(wasOn && g_isHost && m->consent)
                SendTo(g_peers[i].id,"MC\0",3,SEND_RELIABLE_NONAGLE,CH_CTRL);
            m->consent=m->runSent=0;
        }
    } else if (!strncmp(cmd,"metrics frame ",14) && MetricsEnabled()){
        int n=0; uint32_t p[7]; char extra;
        if(sscanf(cmd+14,"%9d %10u %10u %1u %3u %2u %3u %1u %c",&n,&p[0],&p[1],&p[2],
                  &p[3],&p[4],&p[5],&p[6],&extra)!=8 || n<=0 || n!=MetricsSequence() || !ValidProgress(p)) return;
        DWORD now=GetTickCount();
        if(!g_isHost && OlderLoad(n,(int)p[0]))return;
        if(metricFrameSeq==n &&
           (p[0]<metricProgress[0] || (p[0]==metricProgress[0] && p[1]<metricProgress[1])))return;
        memcpy(metricProgress,p,sizeof(p));metricFrameSeq=n;metricFrameAt=now;
        if(!g_isHost){metricLoadedSeq=n;metricAckEpoch=(int)p[0];metricAckAt=metricFrameAt;}
    } else if (!strncmp(cmd,"metrics loaded ",15)){
        int n,epoch; char tail;
        if(!g_isHost && sscanf(cmd+15,"%9d %10d %c",&n,&epoch,&tail)==2 &&
           n>0 && n==MetricsSequence() && epoch>0) {
            DWORD now=GetTickCount();
            if(OlderLoad(n,epoch))return;
            if(metricFrameSeq!=n || metricProgress[0]!=(uint32_t)epoch)metricFrameAt=0;
            metricLoadedSeq=n;metricAckEpoch=epoch;metricAckAt=now;
        }
    }
}
static int MetricsEnabled(void){
    return metricConsent && metricRunLobby==g_lobby && metricOwner && metricOwner==(g_isHost?g_me:g_hostId) &&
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
static void MetricsWrite(int i,uint64_t who,const uint32_t* v,DWORD* last){
    if(i<0 || i>4 || !MetricsEnabled() || metricBytes>=2097152 ||
       v[4]>13 || v[5]>999999999 || v[6]>1) return;
    DWORD now=GetTickCount();
    // Rate limits belong to the connection; the slot only names a file.
    if(*last && now-*last<950) return;
    *last=now;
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
static int MetricsGranted(const PeerMetrics* m){
    return m->consent && GetTickCount()-m->consentAt<3000;
}
static void MetricsRecv(uint64_t sid,Peer* peer,int slot,const char* data,int size){
    if(!g_inLobby || !g_lobby || size<2 || data[0]!='M') return;
    MetricsRunScope();
    if(!g_isHost){
        if(slot==0 && sid==g_hostId && size==3 && data[1]=='C'){
            metricGrantAt=GetTickCount();metricHostAccept=data[2]==1 && MetricsEnabled() && !metricRevokePending;
            if(!metricHostAccept)MetricsResetRun();
        } else if(slot==0 && sid==g_hostId && size==18 && data[1]=='R' &&
                  MetricsEnabled() && metricHostAccept && GetTickCount()-metricGrantAt<3000) {
            MetricsSetRun((const unsigned char*)data+2);
        }
        return;
    }
    /* PartyReceive already resolved the sender against the current roster.
       Keep the sampled slot only for naming a file. */
    if(!PrivateStory() || slot<1 || slot>3 || !peer || !sid || peer->id!=sid)return;
    PeerMetrics* m=&peer->metrics;
    if(size==10 && data[1]=='L'){
        int seq,epoch; memcpy(&seq,data+2,4);memcpy(&epoch,data+6,4);
        if(seq>0 && seq==MetricsSequence() && epoch>0){
            DWORD now=GetTickCount();
            if(m->mission==seq && epoch<m->epoch)return;
            m->epoch=epoch;m->mission=seq;m->loadedAt=now;
        }
    } else if(size==3 && data[1]=='C'){
        if(!MetricsGranted(m))m->runSent=0;
        m->consent=data[2]==1 && MetricsEnabled();
        m->consentAt=GetTickCount();
        if(!m->consent)m->runSent=0;
    } else if(size==METRIC_SIZE && data[1]=='D' && MetricsEnabled() && MetricsGranted(m)){
        uint32_t v[METRIC_FIELDS]; memcpy(v,data+2,sizeof(v));
        if(v[4]>13 || v[5]!=(uint32_t)MetricsSequence() || v[6]>1) return;
        if(v[7]){
            if(!v[5] || !ValidProgress(v+7))return;
            if(v[5]==(uint32_t)m->mission && v[7]<(uint32_t)m->epoch)return;
            /* MD can arrive out of order or before ML. Track progress per
               connection, independently of load ACKs and the file throttle. */
            if(v[5]==m->sampleMission &&
               (v[7]<m->sampleEpoch || (v[7]==m->sampleEpoch && v[8]<m->sampleSeq)))return;
            m->sampleMission=v[5];m->sampleEpoch=v[7];m->sampleSeq=v[8];
        }
        MetricsWrite(slot,sid,v,&m->writtenAt);
    }
}
static void MetricsTick(const uint64_t ids[4], int n){
    if(!g_inLobby || !g_lobby || (!PrivateStory() && !g_waitInvite))return;
    MetricsRunScope();
    int on=MetricsEnabled();
    // Lobby callbacks may lag the roster. Suspend optional sharing until
    // both endpoints are members again and the host renews its grant.
    // Preserve the local preference and the independent load ACK below.
    if(on && !g_isHost && StorySlot(g_me)<1){
        on=0;metricHostAccept=0;metricGrantAt=0;metricRevokePending=1;
    }
    uint32_t v[METRIC_FIELDS]={0};
    if(on || !g_isHost)MetricsValues(v);
    char grant[3]={'M','C',(char)on};
    if(on && g_isHost && !metricRunTag[0]) {
        unsigned char run[16];
        if(BCryptGenRandom(NULL,run,sizeof(run),BCRYPT_USE_SYSTEM_PREFERRED_RNG)==0)MetricsSetRun(run);
    }
    if(on) MetricsWrite(g_isHost?0:4,g_me,v,&metricLast);
    if(g_isHost){
        for(int i=1;i<4;i++){
            if(i>=n || metricWriter[i]!=ids[i])metricWriter[i]=0;
            if(i>=n || !ids[i])continue;
            Peer* peer=FindPeer(ids[i]);
            if(!peer)continue;
            PeerMetrics* m=&peer->metrics;
            if(SendTo(ids[i],grant,3,SEND_RELIABLE_NONAGLE,CH_CTRL) && on &&
               metricRunTag[0] && MetricsGranted(m) && !m->runSent){
                char label[18]={'M','R'};
                memcpy(label+2,metricRun,sizeof(metricRun));
                if(SendTo(ids[i],label,sizeof(label),SEND_RELIABLE_NONAGLE,CH_CTRL))
                    m->runSent=1;
            }
        }
    } else if(g_hostId){
        if(v[6] && metricLoadedSeq && metricLoadedSeq==(int)v[5]){
            char ack[10]={'M','L'};memcpy(ack+2,&metricLoadedSeq,4);memcpy(ack+6,&metricAckEpoch,4);
            SendTo(g_hostId,ack,sizeof(ack),SEND_RELIABLE_NONAGLE,CH_CTRL);
        }
        if(metricRevokePending){
            if(SendTo(g_hostId,"MC\0",3,SEND_RELIABLE_NONAGLE,CH_CTRL))metricRevokePending=0;
            return;
        }
        SendTo(g_hostId,grant,3,SEND_RELIABLE_NONAGLE,CH_CTRL);
        if(on && metricHostAccept && GetTickCount()-metricGrantAt<3000){
            char msg[METRIC_SIZE]={'M','D'};memcpy(msg+2,v,sizeof(v));
            SendTo(g_hostId,msg,sizeof(msg),SEND_UNRELIABLE_NONAGLE,CH_CTRL);
        }
    }
}
static void MetricsStatus(FILE* f,const uint64_t ids[4],int n){
    MetricsRunScope();
    int mask=0, seq=MetricsSequence();
    if(g_isHost && seq && n>0 && g_inLobby && PrivateStory()){
        mask=1;
        for(int i=1;i<n && i<4;i++) {
            Peer* p=FindPeer(ids[i]);
            if(p && p->metrics.mission==seq && GetTickCount()-p->metrics.loadedAt<3500){
                mask|=1<<i;
                fprintf(f,"ackEpoch%d=%d\n",i,p->metrics.epoch);
            }
        }
    }
    fprintf(f,"metrics=%d\nloadedMask=%d\n",MetricsEnabled(),mask);
}
