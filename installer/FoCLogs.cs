using System;
using static Ui;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

sealed class FoCLogs : Ui.Dialog {
    static readonly Regex gameLine=new Regex(@"\A\[ *([0-9]{1,10}) ms t[0-9]{1,10}\] ([^\r\n\0]+)\z",RegexOptions.Compiled);
    static readonly Regex buildHeader=new Regex(@"\Apartyui: build ([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}(?: Dev)?)(?: Trace| Campaign| Team(?: Restart-Fuse Test [0-9]{1,3})?)?\z",RegexOptions.Compiled);

    // Export only complete wire/log formats. A familiar prefix is not a
    // guarantee that the rest of the line contains no names or credentials.
    // Keep the chapter and operation sets in sync with kChapters / AuditFuseOp.
    const string StoryMap=@"(?i:L(?:01_TheExodus|02a_DefendTheArk|02b_DestroyAllMortars|03a_EyeOfTheStorm|03b_CutAndRun|"+
        @"04a_BridgeAssault|04b_StopTheTransport|04c_FlyingFortress|05_Soundwave|06_Megatron|08a_Starscream|08b_GrimlockSmash|09_FinalFight)_BASE_m)";
    const string Mission=@"[0-9]{1,9}\|(?:"+StoryMap+@"|ESC_(?:Ark|Gladiator|Iacon|Temple)_BASE_m)";
    const string FuseOp=@"(?:SeqAct_GiveInventory_3285|SeqAct_DestroyInventoryWeapons_6928|SeqEvent_PlayerSpawned_11300|"+
        @"SeqAct_Gate_7412|SeqEvent_RemoteEvent_(?:11319|14074)|TnSeqEvent_WalkToLocation_12493|SeqAct_Interp_60)";
    static Regex Rows(params string[] patterns) {
        string body=String.Join("|",patterns).Replace("%d","-?[0-9]{1,10}").Replace("%u","[0-9]{1,10}")
            .Replace("%x","[a-fA-F0-9]{1,8}");
        return new Regex(@"\A(?:"+body+@")\z",RegexOptions.Compiled|RegexOptions.CultureInvariant);
    }
    static readonly Regex scalarRow=Rows(
        @"lobby: created(?: \((?:private|friends|public), max [1-4], (?:no )?password\))?",
        @"lobby: left \(role %d\)",@"lobby: mission (?:acknowledged |timeout )?"+Mission+@"(?: port [0-9]{1,5} attempt %d written [01])?",
        @"partyui: (?:action=%d state=%d members=%d chapter=%d|ignored stale action=%d|timeout missingMask=%d|waiting for panel movies=%d)",
        @"partyui: Play (?:standalone|listen) chapter=%d difficulty=%d members=%d",
        @"partyui: (?:panel closed|campaign ended, clearing completed session|command write failed|skipped unavailable movie error=%x|invoke disabled after exception %x)",
        @"partyui: game role=%d udpPoll=%d udpReceived=%d udpErrors=%d players=%d loadedMask=%d wait=%d",
        @"ready: waiting for PlayerID, Steam load ack epoch=%d",
        @"waitguest: (?:full party respawn, renewing checkpoint barrier|game replaced) load=%d map="+StoryMap,
        @"waitguest: "+StoryMap+@" load=%d waiting(?: for %d guests \(max %d s\))?",
        @"waitguest: %d/%d ready on "+StoryMap,@"waitguest: controller replaced load=%d",
        @"waitguest: Steam roster confirmed load=%d members=%d",@"waitguest: host released load=%d ready=%d/%d",
        @"waitguest: abort load=%d ready=%d/%d peers=%d controllers=%d missing=%d,%d,%d \(unknown=-1\)",
        @"sync: (?:host|guest) sent=%d received=%d peers=%d",@"sync: drop=wrong_map seq=%d",
        @"sync: markers mirrored=%d pending=%d total=%d revision=%d(?: actor=%d type=%d ambiguous=%d)?",
        @"activity: fuse mode=(?:solo|guest|host) epoch=%d seq=%d index=%d local=%d pawn=%d carried=%d fields=%d",
        @"activity: fuse_op mode=(?:solo|host) epoch=%d seq=%d baseline=%d op="+FuseOp+@" count=%d watch=%u",
        @"activity: fuse_scan mode=(?:solo|host) epoch=%d boxes=%d hidden=%d instances=%d at_limit=%d",
        @"activity: inventory event=(?:SeqAct_GiveInventory|SeqAct_DestroyInventoryWeapons|SeqAct_SetActiveCheckpoint|SeqEvent_GameplayStarted|SeqEvent_PickupStatusChange) epoch=%d seq=%d roster=%d crates=%d classReady=%d",
        @"activity: ammo picker=%d target=%d reserveCall=%d",@"activity: ammo missing weapon metadata",
        @"activity: crate=pickup_to_sleep mode=(?:solo|host)",@"activity: host revision=%d sight=%d pickup=%d interact=%d touch=%d checkpoint=%d",
        @"activity: rev=%d (?:SeqEvent_LOS|SeqEvent_PickupStatusChange|TnSeqEvent_Interact|SeqEvent_Touch|SeqAct_SetActiveCheckpoint) total=%d",
        @"activity: script=(?:SeqAct_SetWeaponAmmo|TnSeqAct_TogglePlayerActions) rev=%d",
        @"activity: scripted low-health guard armed",@"activity: solo baseline slots=%d",@"activity: tutorial permissions fixed mask=%u actions=%d load=%d",
        @"abilities: controller=%d flags=%d load=%d",@"protect: controller=%d (?:restored|enabled downed=%d scene=%d guest=%d)",
        @"downed: every player is down -> bleeding out \(mission failed, restart from checkpoint\)",
        @"scriptdown: (?:host up again, guests up -> done|the script downed the host -> guests follow)",
        @"scene: (?:cutscene ended|activator unavailable after cutscene, gather cancelled|next activator = controller %d|controller %d has no pawn)",
        @"cinesync: target=%d mode=%d attempt=%d ok=%d",@"cinehide: (?:scene over - )?%d mesh\(es\) shown again",
        @"cinehide: scene - %d mesh\(es\) of player pawns hidden on this guest",
        @"title: (?:guest requested chapter %d on active HUD|guest shows chapter %d) \(seq %d\)",
        @"title: host chapter %d \(activateCount %d\)",
        @"chapter: (?:myHUD not ready|no local controller|HUD movie not ready \(role %d\)|no Activated function object|path B preconditions not met)",
        @"chapter: (?:Activated|GFx invoke|NotifyChapterChanged) raised %x",
        @"rally: recovered slot index=%d",@"reconcile: client correction for player %d, drift %d",
        @"tpfollow: host is falling after the jump, guests stay",@"tpfollow: host pawn jumped %d uu to \(%d,%d,%d\)",
        @"tp: (?:SetLocation raised %x|unexpected engine landing, no further relocation)",
        @"tick: exception %x",@"texsync: (?:%d names over cache limit|dropped %u old packets during backlog|host %d forced textures|local sends=%u accepted=%u bytes=%u)",
        @"gfxdiag: sample objectSlots=%d players=%d draws=%d texsets=%d nulltex=%d pssets=%d nullps=%d",
        @"guard: LookInversionTutorial remote controller has no dialog owner, completing action",
        @"hudscan: (?:no local controller|myHUD null)");

    // Project the stable data out of lines containing UE object names, role
    // IDs, paths or pointers. Never return the input string on a partial match.
    static readonly Regex loadRow=Rows(@"sync: guest load confirmed epoch=(%d) pid=%d map=("+StoryMap+")");
    static readonly Regex equipment=Rows(@"(activity: equipment role=(?:guest|host) index=%d epoch=%d seq=%d local=[01] pawn=[01]|activity: solo permissions=%d) weapon=([a-zA-Z0-9_]{1,80})( actions=%d scene=[01])?");
    static readonly Regex traceRow=Rows(@"(trace(?:-chg)?: (?:local|remote)) pc=\S{0,47} pawn=\S{1,120} (at %d,%d,%d vel %d,%d,%d rot %d,%d view %d,%d) -> \S{0,64} (hp=%d downed=[01] hidden=[01] cine=[01] matanim=%d desync=%d)");
    static readonly Regex objective=Rows(@"sync: objective -> (%d)(?: '[^\r\n]*')?");
    static readonly Regex exception=Rows(@"EXCEPTION (%x) at [0-9A-Fa-f]{1,16} in (.{1,512}?) \(base [0-9A-Fa-f]{1,16}\)(?: .*)?");
    static readonly Regex hostStart=Rows(@"lobby: host started \(("+Mission+@")\)(?: -> .*)?");
    static readonly Regex transition=Rows(
        @"(?<event>rally:) \S{1,100}(?<data>, watch separation for 18s)",
        @"(?<event>tp: (?:rescue|door|rally|tpg|tpfollow|leash)) guest [a-fA-F0-9]{8,16} \(%d,%d,%d\) -> \(%d,%d,%d\), host [a-fA-F0-9]{8,16} \(%d,%d,%d\)(?<data> dist %d (?:OK|FAILED))",
        @"(?<event>rescue:) pawn [a-fA-F0-9]{8,16}(?<data> fell %d s)(?:, %d uu below [a-fA-F0-9]{8,16}| to z=%d, moving next to [a-fA-F0-9]{8,16} \(%d,%d,%d\))",
        @"(?<event>leash:) guest pawn [a-fA-F0-9]{8,16}(?<data> stuck %d uu from the host for %u s), moving it next to the host",
        @"(?<event>tpfollow:) guest pawn [a-fA-F0-9]{8,16}(?<data> is %d uu away), moving it next to the host",
        @"(?<event>kmirror: host) op=\S{1,128}(?<data> input=%d attemptedMask=%x acceptedMask=%x)",
        @"(?<event>kmirror: preview) class=\S{1,128}(?<data> input=%d sent=0)",
        @"(?<event>kmirror: expired) \S{1,128}(?<data> on "+StoryMap+")",
        @"(?<event>kmirror:) \S{1,32} impulse \S{1,128} input %d '[^\r\n]*'(?<data> \(count %d, (?:already )?queued\))",
        @"(?<event>kismet: SeqAct_TnObjectiveMarker) \S{1,128}(?<data> activated \(count %d\) delta=%u mode=(?:solo|host))",
        @"(?<event>scene: cutscene started)(?:, .+)?",
        @"(?<event>chapter: HUD) \S{1,128} movie [a-fA-F0-9]{8,16}(?<data> not ready \(role %d\))",
        @"(?<event>chapter: path [AB]) .{1,256}(?<data> role %d (?:OK|FAILED|ok|failed))");
    static readonly Regex networkMission=Rows(@"go="+Mission);
    static readonly Regex networkRow=Rows(@"Steam AppID 213120: logged in, subscription verified",@"CreateLobby failed: %u",
        @"mission: metadata rejected",@"mission: peer socket error %u",@"mission published: "+Mission+@" port [0-9]{1,5}");
    // Both records contain numeric evidence only. A free-form suffix may
    // contain objective text or a player name, so reject the entire record.
    static readonly Regex auditRow=Rows(
        @"sync: audit=(?:host|guest_accepted|guest_wait|solo_preview) seq=%u epoch=%u release=%d "+
        @"obj=%d markers=%d actions=%d chapter=%d anim=%d counts=(?:%u(?:,%u){5})? bytes=%d attemptedMask=%x acceptedMask=%x");
    static readonly Regex hudRow=new Regex(
        @"^sync: hud_apply epoch=([1-9][0-9]{0,9}) seq=([1-9][0-9]{0,9}) target=(-[12]|[0-9]{1,10}) obj=(-[12]|[0-9]{1,10}) "+
        @"markers=(-1|[0-9]{1,10}) mirrored=(-1|[0-9]{1,10}) pending=(-1|[0-9]{1,10}) ambiguous=(-1|[0-9]{1,10}) revision=(-1|[0-9]{1,10})$",
        RegexOptions.Compiled);
    static readonly Regex state=new Regex(@"^(?:waiting for invitation|invitation pending|incompatible lobby|creating lobby|creating the lobby failed|joining lobby|joining the lobby failed|wrong Steam AppID|Steam offline|Steam license unavailable|Steam interface unavailable|unexpected steam_appid.txt|local port busy|host left the lobby|host silent for 20 s|starting)$");
    static string State(string s){
        if(state.IsMatch(s)) return s;
        foreach(string key in new[]{"hosting:","joined:","connected:","stopped","Steam init failed","steam_api.dll"})
            if(s.StartsWith(key,StringComparison.Ordinal)) return key.TrimEnd(':');
        return "other";
    }
    static string Event(string v){
        if(scalarRow.IsMatch(v) || buildHeader.IsMatch(v) || auditRow.IsMatch(v))return v;
        if(v.StartsWith("sync: hud_apply",StringComparison.Ordinal)){
            Match sample=hudRow.Match(v);
            if(!sample.Success)return null;
            int value;
            for(int i=1;i<sample.Groups.Count;i++)
                if(!int.TryParse(sample.Groups[i].Value,out value))return null;
            return v;
        }
        Match m;
        if((m=loadRow.Match(v)).Success)return "sync: guest load confirmed epoch="+m.Groups[1]+" map="+m.Groups[2];
        if((m=objective.Match(v)).Success)return "sync: objective -> "+m.Groups[1];
        if((m=traceRow.Match(v)).Success)return m.Groups[1]+" "+m.Groups[2]+" "+m.Groups[3];
        if((m=transition.Match(v)).Success)return m.Groups["event"].Value+m.Groups["data"].Value;
        if((m=equipment.Match(v)).Success){
            string weapon=m.Groups[2].Value;
            return m.Groups[1]+" weapon="+(weapon=="none"||weapon=="unknown"?weapon:"present")+m.Groups[3];
        }
        if((m=exception.Match(v)).Success){
            var module=m.Groups[2].Value;
            bool engine=module.Equals("TFOC.exe",StringComparison.OrdinalIgnoreCase)||
                module.EndsWith(@"\TFOC.exe",StringComparison.OrdinalIgnoreCase)||module.EndsWith("/TFOC.exe",StringComparison.OrdinalIgnoreCase);
            return "exception "+m.Groups[1]+(engine?" TFOC.exe":" other");
        }
        if((m=hostStart.Match(v)).Success)return "lobby: host started ("+m.Groups[1]+")";
        if(v.StartsWith("lobby: relay gone (",StringComparison.Ordinal))return "lobby: relay ended";
        if(v.StartsWith("lobby: joining ",StringComparison.Ordinal))return "lobby: joining";
        if(v=="autorestart: Enter on the Load Checkpoint confirmation" ||
           v=="autorestart: Enter on the game-over menu (restart from the last checkpoint)")return "autorestart: Enter";
        if(Regex.IsMatch(v,@"^hudscan: myHUD [a-fA-F0-9]{8,16} "))return "hudscan: myHUD present";
        if(Regex.IsMatch(v,@"^hudscan: \+0x[a-fA-F0-9]+ -> [a-fA-F0-9]{8,16} "))return "hudscan: movie reference";
        return null;
    }
    static string Filter(Match m){
        if(!m.Success)return null;
        string value=Event(m.Groups[2].Value);
        return value==null?null:m.Groups[1].Value+"ms "+value;
    }
    // The pair analyzer accepts 16 MiB across game, team and metadata.
    // Keep the most recent game events, including the end of a crash log.
    // A snapshot taken during a write must not promote a partial record.
    const int GameTail=12*1024*1024;
    sealed class LogWindow {
        public bool limited,partial;
        public IEnumerable<string> Lines(Stream f,long begin,long end,int max) {
            f.Position=begin>0?begin-1:0;
            bool skip=begin>0 && f.ReadByte()!='\n';
            byte[] buffer=new byte[32768],row=new byte[max];
            int used=0;
            while(f.Position<end) {
                int n=f.Read(buffer,0,(int)Math.Min(end-f.Position,buffer.Length));
                if(n==0){partial=true;break;}
                for(int pos=0;pos<n;) {
                    int nl=Array.IndexOf(buffer,(byte)'\n',pos,n-pos);
                    int count=(nl<0?n:nl)-pos;
                    if(!skip && used+count>max){limited=true;skip=true;}
                    if(!skip){
                        Buffer.BlockCopy(buffer,pos,row,used,count);
                        used+=count;
                    }
                    if(nl<0)break;
                    if(!skip) {
                        if(used>0 && row[used-1]=='\r')--used;
                        string value=Encoding.UTF8.GetString(row,0,used);
                        yield return value.Length>0 && value[0]=='\ufeff'?value.Substring(1):value;
                    }
                    used=0;skip=false;pos=nl+1;
                }
            }
            if(used!=0 || skip)partial=true;
        }
        public IEnumerable<string> Game(Stream f) {
            const int header=65536;
            long end=f.Length,begin=end>GameTail+header?end-GameTail:0;
            if(begin>0){
                limited=true;
                // Retain original build and lobby context outside the tail.
                // The two ranges must not overlap and double-count rows.
                bool lobby=false;
                foreach(string line in new LogWindow().Lines(f,0,header,12288)){
                    Match m=gameLine.Match(line);
                    if(!m.Success)continue;
                    string message=m.Groups[2].Value;
                    if(buildHeader.IsMatch(message))yield return line;
                    else if(!lobby && (message.StartsWith("lobby: created")||message.StartsWith("lobby: joining"))){
                        lobby=true;yield return line;
                    }
                }
            }
            foreach(string line in Lines(f,begin,end,12288))yield return line;
        }
    }
    static Stream OpenLog(string path){
        if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0 ||
           (File.GetAttributes(Path.GetDirectoryName(Path.GetFullPath(path)))&FileAttributes.ReparsePoint)!=0)
            throw new IOException(T("Ссылка вместо журнала.","Expected a regular log file."));
        return new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);
    }
    static StreamReader Reader(string path){
        return new StreamReader(OpenLog(path),Encoding.UTF8);
    }
    static string Snapshot(string path){
        var b=new StringBuilder(); int members=0;
        using(var r=Reader(path)){
            if(r.BaseStream.Length>65536)return "";
            for(int i=0;i<80;i++){
                string l=r.ReadLine(); if(l==null)break;
                if(l.StartsWith("member=")) members++;
                else if(l.StartsWith("state=")) b.Append(" state="+State(l.Substring(6)));
                else if(l.StartsWith("pendingLobby=")) b.Append(l=="pendingLobby=0"?" pending=0":" pending=1");
                else if(Regex.IsMatch(l,@"^(?:role=(?:host|join)|(?:peers|tx|rx|chapter|steamGameDrops|localGameDrops)=[0-9]{1,14})$") || networkMission.IsMatch(l)) b.Append(" "+l);
                else if(Regex.IsMatch(l,@"^peer=[0-9]+ tx=[0-9]{1,14} rx=[0-9]{1,14}$")) b.Append(" "+l.Substring(l.IndexOf(' ')+1));
            }
        }
        return b+" members="+members;
    }
    static StreamWriter Writer(ZipArchive z,string name){
        return new StreamWriter(z.CreateEntry(name,CompressionLevel.Fastest).Open(),new UTF8Encoding(false));
    }
    static string RelayVersion(string relay) {
        string path=Path.Combine(relay,"manifest.txt");
        if(File.Exists(path)) {
            using(var file=Reader(path)) {
                if(file.BaseStream.Length>2048)return "unknown";
                Match version=Regex.Match(file.ReadLine()??"", @"^FoC Co-op (\d{1,4}\.\d{1,4}\.\d{1,4})$");
                return version.Success ? version.Groups[1].Value : "unknown";
            }
        }
        return File.Exists(Path.Combine(relay,"dev-1.0.9.txt")) ? "1.0.9 Dev" : "unknown";
    }
    static string RelayPath(string bin) {
        string current=Path.Combine(bin,"foc_coop");
        if(File.Exists(Path.Combine(current,"manifest.txt")))return current;
        string managed=Path.Combine(bin,"foc_relay_109");
        return File.Exists(Path.Combine(managed,"dev-1.0.9.txt"))?managed:Path.Combine(bin,"foc_relay");
    }
    sealed class Report {
        int host,sent,got,held,solo,pending,abort,restart,release,exceptions,engine,rescue,refused,inventory,ammo,wrongMap,hud;
        readonly string[] seen=new string[5];
        readonly string[] writers=new string[5];
        readonly int[] parts=new int[5];
        static readonly Regex stamp=new Regex(@"sync: audit=(host|guest_accepted|guest_wait) seq=([0-9]{1,10}) epoch=([0-9]{1,10}) ");
        static readonly Regex markers=new Regex(@"sync: markers mirrored=\d+ pending=[1-9]");
        static readonly Regex accepted=new Regex(@" acceptedMask=[1-9a-fA-F]");
        string lastHost="-",lastGuest="-";
        public void Add(string line){
            if(line.Contains("ms sync: audit=solo_preview "))solo++;
            else if(line.Contains("sync: audit=")){
                Match m=stamp.Match(line); if(!m.Success)return;
                string tag=m.Groups[3].Value+"/"+m.Groups[2].Value;
                switch(m.Groups[1].Value){
                    case "host": host++;if(accepted.IsMatch(line))sent++;lastHost=tag;break;
                    case "guest_wait": held++;break;
                    case "guest_accepted": got++;lastGuest=tag;break;
                }
            }else if(line.Contains("ms sync: hud_apply "))hud++;
            else if(line.Contains("activity: solo "))solo++;
            else if(line.Contains("waitguest: abort "))abort++;
            else if(line.Contains("waitguest: full party respawn"))restart++;
            else if(line.Contains("waitguest: host released"))release++;
            else if(line.Contains("sync: drop=wrong_map"))wrongMap++;
            else if(line.Contains("activity: inventory event="))inventory++;
            else if(line.Contains("activity: ammo picker="))ammo++;
            else if(line.Contains("ms exception ")){exceptions++;if(line.EndsWith(" TFOC.exe",StringComparison.OrdinalIgnoreCase))engine++;}
            else if(line.Contains("ms tp: ")){if(line.EndsWith("FAILED"))refused++;else if(line.Contains("rescue ")&&line.EndsWith("OK"))rescue++;}
            else if(markers.IsMatch(line))pending++;
        }
        public void Row(Match m){
            int slot=m.Groups["player"].Value[0]-'0',part=int.Parse(m.Groups["part"].Value);
            string stamp=m.Groups["utc"].Value,writer=m.Groups["writer"].Value;
            // Part numbers increase within one local writer, not across
            // writers. Directory order provides no tie breaker.
            if(seen[slot]!=null){
                int order=String.CompareOrdinal(stamp,0,seen[slot],0,20);
                if(order<0)return;
                if(order==0){
                    if(writers[slot]!=writer){
                        writers[slot]=null;
                        seen[slot]=stamp+"  "+T("последний замер неоднозначен","ambiguous last sample");
                        return;
                    }
                    if(part<parts[slot])return;
                }
            }
            writers[slot]=writer;parts[slot]=part;
            seen[slot]=stamp+"  "+(m.Groups["epoch"].Success?
                String.Format(T("загрузка/снимок {0}/{1}  старт {2}  цель {3}  маркеры {4}  действия {5}  флаги {6}","load/snapshot {0}/{1}  release {2}  objective {3}  markers {4}  actions {5}  flags {6}"),
                     m.Groups["epoch"],m.Groups["seq"],m.Groups["release"],m.Groups["obj"],m.Groups["markers"],
                     m.Groups["actions"],m.Groups["flags"]):T("без снимка игры","no game snapshot"));
        }
        public void Write(StreamWriter w,string build,int rows,bool incomplete){
            w.WriteLine("FoC Co-op  •  "+(build??T("версия неизвестна","unknown version")));
            if(incomplete)w.WriteLine(T("Запись неполная. Часть событий не вошла в архив.","Incomplete recording. Some events were omitted."));
            w.WriteLine(T("В журнале учтены события текущей записи. Ноль может означать, что запись была выключена.","Counts cover this recording only. A zero can also mean that recording was disabled."));
            w.WriteLine(T("Хост сформировал {0} снимков. Сеть приняла к отправке хотя бы одному игроку {1}. Последняя загрузка/снимок {2}.","The host prepared {0} snapshots and queued {1} for at least one player. Last load/snapshot {2}."),host,sent,lastHost);
            w.WriteLine(T("Локальный гость принял {0}, ожидал старта {1}. Последняя загрузка/снимок {2}.","The local guest accepted {0} snapshots and waited for release on {1}. Last load/snapshot {2}."),got,held,lastGuest);
            if(hud>0)w.WriteLine(T("После попытки обновить HUD у гостя выполнено замеров {0}. По ним нельзя судить о том, что отображалось на экране.","Guest HUD state was sampled {0} times after update attempts. These samples cannot confirm what appeared on screen."),hud);
            if(solo>0)w.WriteLine(T("Есть одиночные замеры. В одиночной игре доставка другому игроку не проверяется.","Solo samples are present. They do not measure delivery to another player."));
            w.WriteLine(T("Стартов по команде хоста {0}, повторных сборов на чекпоинте {1}, отмен по таймауту {2}.","Host releases {0}, checkpoint regroupings {1}, timeouts {2}."),release,restart,abort);
            w.WriteLine(T("Записей с непривязанными маркерами {0}, снимков другой карты в журнале {1}.","Unresolved marker records {0}, snapshots from another map {1}."),pending,wrongMap);
            w.WriteLine(T("Событий инвентаря {0}, попыток поделиться боезапасом {1}.","Inventory events {0}, ammo sharing attempts {1}."),inventory,ammo);
            w.WriteLine(T("Успешных спасений {0}, отказов при перемещении {1}.","Successful rescues {0}, failed moves {1}."),rescue,refused);
            w.WriteLine(T("Исключений {0}, из них в TFOC.exe {1}. Игра может продолжить работу после исключения.","Exceptions {0}, including {1} in TFOC.exe. The game may continue after an exception."),exceptions,engine);
            w.WriteLine(); w.WriteLine(T("Замеров с согласия участников {0}. Время указано в UTC.","Consented samples {0}. All times are UTC."),rows);
            bool remote=false;
            for(int i=0;i<seen.Length;i++)if(seen[i]!=null){
                w.WriteLine((i==0?T("Этот ПК","This PC"):T("Слот ","Slot ")+i)+"  "+seen[i]); if(i>=2)remote=true;
            }
            if(host>0&&!remote)w.WriteLine(T("Нет подтверждающих замеров гостя. По отправке хоста нельзя судить о доставке.","No confirming guest samples. Host sends alone do not prove delivery."));
            w.WriteLine(T("Сравнивайте строки team.log с одним номером загрузки и снимка. Последние замеры слотов могут быть сделаны в разное время.","Compare team.log entries for the same load and snapshot. Slot samples can be taken at different times."));
        }
    }
    static readonly Regex teamName=new Regex(@"^FoC-([0-9]{8}-[0-9]{6}-[0-9]{1,10})-(local0|slot[1-4])-([0-9]{1,5})\.log$");
    static readonly Regex teamRow=new Regex(
        @"^(?<utc>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z) session=(?<writer>[0-9]{8}-[0-9]{6}-[0-9]{1,10})"+
        @"(?: run=[0-9a-f]{32})? player=(?<player>[0-4]) part=(?<part>[0-9]{1,5}) "+
        @"tx=(?<counter>[0-9]{1,10}) rx=(?<counter>[0-9]{1,10}) steamDrops=(?<counter>[0-9]{1,10}) localDrops=(?<counter>[0-9]{1,10}) "+
        @"chapter=(?:[0-9]|1[0-3]) mission=(?<mission>[0-9]{1,9}) loaded=[01]"+
        @"(?: epoch=(?<epoch>[0-9]{1,10}) seq=(?<seq>[0-9]{1,10}) release=(?<release>[01]) "+
        @"obj=(?<obj>-?[0-9]{1,3}) markers=(?<markers>-?[0-9]{1,2}) actions=(?<actions>-?[0-9]{1,3}) flags=(?<flags>[0-7]))?$",
        RegexOptions.Compiled);
    static bool ValidTeamRow(Match m){
        if(!m.Success)return false;
        uint counter;
        foreach(Capture c in m.Groups["counter"].Captures)if(!uint.TryParse(c.Value,out counter))return false;
        if(!m.Groups["epoch"].Success)return true;
        // Same bounds as relay ValidProgress, after MetricsWrite's signed offsets.
        int epoch,seq,obj=int.Parse(m.Groups["obj"].Value),markers=int.Parse(m.Groups["markers"].Value),
            actions=int.Parse(m.Groups["actions"].Value);
        return int.Parse(m.Groups["mission"].Value)>0 &&
            int.TryParse(m.Groups["epoch"].Value,out epoch) && epoch>0 &&
            int.TryParse(m.Groups["seq"].Value,out seq) && seq>0 &&
            obj>=-2 && obj<=199 && markers>=-1 && markers<=64 && actions>=-1 && actions<=255;
    }
    static int TeamRows(string relay,DateTime since,DateTime last,StreamWriter w,Report report,LogWindow window){
        if(!Directory.Exists(relay)||since.Year<2001||last<since)return 0;
        int count=0,files=0;long budget=2097152;
        try{
            if((File.GetAttributes(relay)&FileAttributes.ReparsePoint)!=0)return 0;
            DateTime min=since.AddSeconds(-3),max=last.AddSeconds(3);
            foreach(string path in Directory.EnumerateFiles(relay,"FoC-*.log")){
                Match name=teamName.Match(Path.GetFileName(path));if(!name.Success)continue;
                var file=new FileInfo(path);
                if(!file.Exists||(file.Attributes&FileAttributes.ReparsePoint)!=0||file.LastWriteTimeUtc<min)continue;
                if(file.Length>2097152){window.limited=true;continue;}
                if(++files>128){window.limited=true;break;}
                using(var r=OpenLog(path)){
                    foreach(string row in window.Lines(r,0,r.Length,481)){
                        if((budget-=row.Length+2)<0){window.limited=true;return count;}
                        Match m=teamRow.Match(row);
                        if(!ValidTeamRow(m)||m.Groups["writer"].Value!=name.Groups[1].Value||m.Groups["part"].Value!=name.Groups[3].Value||
                           !name.Groups[2].Value.EndsWith(m.Groups["player"].Value,StringComparison.Ordinal)){
                            window.partial=true;continue;
                        }
                        DateTime t;
                        if(!DateTime.TryParseExact(m.Groups["utc"].Value,"yyyy-MM-dd'T'HH:mm:ss'Z'",System.Globalization.CultureInfo.InvariantCulture,
                              System.Globalization.DateTimeStyles.AssumeUniversal|System.Globalization.DateTimeStyles.AdjustToUniversal,out t)){
                            window.partial=true;continue;
                        }
                        if(t<min || t>max)continue;
                        report.Row(m);
                        // The file's session field contains a local PID. Keep only the shared label.
                        w.WriteLine(row.Replace(" session="+m.Groups["writer"].Value,""));count++;
                    }
                }
            }
        }catch(IOException){window.partial=true;}catch(UnauthorizedAccessException){window.partial=true;}
        return count;
    }
    static string Pack(string bin,string dest,string samples,DateTime start,string end){
        string game=Path.Combine(bin,"foc_coop.log"), relay=RelayPath(bin);
        string result=Path.Combine(dest,"FoC-Logs-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,6)+".zip");
        string gameBuild=null,variant=null; Report report=new Report();
        var gameWindow=new LogWindow();var teamWindow=new LogWindow();var networkWindow=new LogWindow();
        int count=0; bool hasRelay=false;long maxMs=0;
        DateTime last=File.GetLastWriteTimeUtc(game);
        if(start==DateTime.MinValue && !File.Exists(game))throw new IOException(T("Журнал foc_coop.log не найден. Проверьте установку мода.","No foc_coop.log found. Check the mod installation."));
        bool created=false;
        try {
            var fileOut=new FileStream(result+".part",FileMode.CreateNew,FileAccess.Write);
            created=true;
            using(var f=fileOut)
            using(var z=new ZipArchive(f,ZipArchiveMode.Create)){
                using(var w=Writer(z,"game.log")){
                    if(File.Exists(game) && (start==DateTime.MinValue || last>=start.AddSeconds(-2))){
                        using(var r=OpenLog(game)){
                            long remaining=13*1024*1024;
                            foreach(string l in gameWindow.Game(r)){
                                if(l.Length>4096){gameWindow.limited=true;continue;}
                                Match m=gameLine.Match(l); long ms;
                                if(m.Success && long.TryParse(m.Groups[1].Value,out ms) && ms<864000000) maxMs=Math.Max(maxMs,ms);
                                string clean=Filter(m); if(clean==null) continue;
                                if((remaining-=Encoding.UTF8.GetByteCount(clean)+2)<0){gameWindow.limited=true;break;}
                                if(clean.Contains("lobby: created")||clean.Contains("lobby: joining"))hasRelay=true;
                                ++count;
                                if(clean.Contains("ms partyui: build ")){
                                    Match build=buildHeader.Match(m.Groups[2].Value);
                                    if(build.Success){
                                        gameBuild=build.Groups[1].Value;
                                        variant=build.Value.Substring("partyui: build ".Length);
                                    }
                                }
                                report.Add(clean); w.WriteLine(clean);
                            }
                            if(gameWindow.limited)w.WriteLine("limit reached");
                            if(gameWindow.partial)w.WriteLine("incomplete final line");
                        }
                    }
                }
                DateTime since=start==DateTime.MinValue && last.Year>2000?last.AddMilliseconds(-maxMs):start;
                using(var w=Writer(z,"network.log")){
                    w.WriteLine(samples);
                    string file=Path.Combine(relay,"relay.log");
                    if((hasRelay||samples.Length>0) && since.Year>2000 && last>=since && File.Exists(file)){
                        try{
                            using(var r=OpenLog(file)){
                                bool active=false;
                                long begin=Math.Max(0,r.Length-4*1024*1024);
                                networkWindow.limited=begin>0;
                                foreach(string l in networkWindow.Lines(r,begin,r.Length,4096)){
                                    if(l.StartsWith("==== ")){
                                        DateTime stamp=DateTime.MinValue;
                                        active=l.Length>=24 && DateTime.TryParseExact(l.Substring(5,19),"yyyy-MM-dd HH:mm:ss",System.Globalization.CultureInfo.InvariantCulture,System.Globalization.DateTimeStyles.AssumeLocal,out stamp) && stamp.ToUniversalTime()>=since.AddSeconds(-3) && stamp.ToUniversalTime()<=last.AddSeconds(3);
                                        if(active)w.WriteLine("relay UTC "+stamp.ToUniversalTime().ToString("o"));
                                    } else if(active && l.StartsWith("state: ")) w.WriteLine(State(l.Substring(7)));
                                    else if(active && networkRow.IsMatch(l)) w.WriteLine(l);
                                }
                            }
                        } catch(IOException){networkWindow.partial=true;w.WriteLine("relay unavailable");}
                          catch(UnauthorizedAccessException){networkWindow.partial=true;w.WriteLine("relay unavailable");}
                    }
                }
                int rows;
                using(var w=Writer(z,"team.log"))rows=TeamRows(relay,since,last,w,report,teamWindow);
                bool teamIncomplete=teamWindow.partial||teamWindow.limited;
                bool networkIncomplete=networkWindow.limited||networkWindow.partial;
                using(var w=Writer(z,"summary.txt"))report.Write(w,variant,rows,
                    teamIncomplete||gameWindow.limited||gameWindow.partial||networkIncomplete);
                using(var w=Writer(z,"session.txt")){
                    w.WriteLine("FoC Logs 1 / UTC "+DateTime.UtcNow.ToString("o"));
                    w.WriteLine("Capture: "+end);
                    w.WriteLine("Team rows: "+rows);
                    if(teamIncomplete)w.WriteLine("Team samples: incomplete");
                    if(networkIncomplete)w.WriteLine("Network log: incomplete");
                    if(since.Year>2000)w.WriteLine("Start UTC (estimated for export): "+since.ToString("o"));
                    w.WriteLine("Game events: "+count+" / elapsed ms: "+maxMs);
                    string relayMarker=RelayVersion(relay);
                    w.WriteLine("Mod marker: "+(gameBuild??relayMarker));
                    w.WriteLine("Game build: "+(gameBuild??"unknown"));
                    w.WriteLine("Game variant: "+(variant??"unknown"));
                    w.WriteLine("Relay marker: "+relayMarker);
                    w.WriteLine("Network samples: "+(samples.Length>0?"yes":"none"));
                    if(count==0)w.WriteLine("No current game trace. Check mod installation.");
                }
            }
            File.Move(result+".part",result);
            return result;
        }catch{if(created && File.Exists(result+".part"))File.Delete(result+".part");throw;}
    }
    readonly string bin,archiveDirectory;
    string output;
    DateTime start=DateTime.MinValue, lastStatus=DateTime.MinValue;
    Process game;
    StringBuilder samples=new StringBuilder();
    Timer timer=new Timer();
    Label status=new Ui.Notice();
    Button save=new Ui.CommandButton();
    int misses;
    bool saving;
    string SaveCaption() {
        return game==null || misses>0 ? T("Сохранить журналы в ZIP","Save logs as ZIP") :
                                       T("Сохранить текущие журналы","Save current logs");
    }
    void Finish(string reason){
        if(saving || output!=null)return;
        saving=true;timer.Stop();save.Enabled=false;
        save.Text=T("Сохранение…","Saving…");
        status.ForeColor=Ui.Text;
        status.Text=T("Собираю журналы игры и сети в ZIP…","Saving game and network logs to a ZIP file…");
        string snapshot=samples.ToString();
        var culture=System.Globalization.CultureInfo.CurrentUICulture;
        System.Threading.ThreadPool.QueueUserWorkItem(delegate{
            string path=null;
            Exception failure=null;
            try{
                path=Ui.Localized(culture,()=>Pack(bin,archiveDirectory,snapshot,start,reason));
            }catch(Exception e){failure=e;}
            try{BeginInvoke(new Action(delegate{ExportFinished(path,failure);}));}
            catch(InvalidOperationException) when(IsDisposed || Disposing || !IsHandleCreated) {}
        });
    }
    void ExportFinished(string path,Exception failure){
        if(failure!=null){
            save.Text=SaveCaption();
            status.ForeColor=Ui.Error;
            status.Text=T("Не удалось сохранить архив.\r\n","Could not save the archive.\r\n")+failure.Message;
            if(game==null || misses==0)timer.Start();
        }else{
            output=path;
            status.ForeColor=Ui.Success;
            status.Text=T("Архив на рабочем столе. Откройте summary.txt внутри ZIP.\r\n","Archive on your desktop. Open summary.txt inside the ZIP.\r\n")+Path.GetFileName(output);
            save.Text=T("Показать архив","Show archive");
        }
        saving=false;save.Enabled=true;
    }
    void Watch(object sender,EventArgs args){
        if(saving || output!=null)return;
        try{
            if(game==null){
                foreach(var p in Process.GetProcessesByName("TFOC")){
                    try{
                        if(game==null && String.Equals(p.MainModule.FileName,Path.Combine(bin,"TFOC.exe"),StringComparison.OrdinalIgnoreCase)){
                            start=p.StartTime.ToUniversalTime();game=p;
                            save.Text=SaveCaption();
                            // Announce recording once. Do not clear an export error on the next timer tick.
                            status.ForeColor=Ui.Text;
                            status.Text=T("Идёт запись. Можно свернуть это окно.\r\nПосле выхода из игры ZIP появится на рабочем столе.",
                                          "Recording. You can minimize this window.\r\nThe ZIP will appear on your desktop after you exit the game.");
                        }
                    }catch{}finally{if(p!=game)p.Dispose();}
                }
                if(game==null)return;
            }
            string file=Path.Combine(RelayPath(bin),"relay.status");
            if(File.Exists(file) && samples.Length<8000000){
                DateTime stamp=File.GetLastWriteTimeUtc(file);
                if(stamp>=start && stamp!=lastStatus){
                    string data=Snapshot(file);
                    if(data.Contains("role=")){samples.AppendLine(stamp.ToString("o")+data);lastStatus=stamp;}
                }
            }
        }catch(IOException){}catch(UnauthorizedAccessException){}
        if(game!=null && game.HasExited && ++misses>=2){
            string reason="process exit";
            try {reason+=" "+game.ExitCode;} catch(InvalidOperationException){} catch(System.ComponentModel.Win32Exception){}
            Finish(reason);
        }
    }
    internal FoCLogs(string path,string destination){
        bin=path;archiveDirectory=destination;
        Ui.Window(this,T("Диагностика","Diagnostics"),T("FoC Co-op   /   Журналы игры и сети",
                                                        "FoC Co-op   /   Game and network logs"),612,276);
        Text=BuildInfo.Product+"  /  "+T("Диагностика","Diagnostics");
        status.SetBounds(26,110,560,84);
        status.TabIndex=1;
        status.ForeColor=Ui.Hint;
        status.Text=T("Оставьте окно открытым и запустите игру из Steam.\r\nПосле выхода ZIP появится на рабочем столе.\r\nУже вышли? Сохраните журналы до следующего запуска.",
                      "Keep this window open and launch the game from Steam.\r\nA ZIP file will appear on your desktop when you exit.\r\nAlready played? Save the logs before launching again.");
        Controls.Add(status);
        Ui.Action(this,save,SaveCaption(),0,26,210,560,true);
        save.Click+=delegate{
            if(output==null)Finish(game==null?"last log export":"manual snapshot");
            else if(!File.Exists(output)){
                output=null;
                save.Text=SaveCaption();
                status.ForeColor=Ui.Error;
                status.Text=T("Архив перемещён или удалён. Сохраните журналы ещё раз.",
                              "The archive was moved or deleted. Save the logs again.");
            }else try{Process.Start("explorer.exe","/select,\""+output+"\"");}
            catch(System.ComponentModel.Win32Exception e){status.ForeColor=Ui.Error;status.Text=e.Message;}
        };
        ResumeLayout(true);
        timer.Interval=1000;timer.Tick+=Watch;timer.Start();
        Shown+=delegate{Watch(null,null);};
        FormClosing+=delegate(object sender, FormClosingEventArgs e){if(saving)e.Cancel=true;};
        FormClosed+=delegate{timer.Stop();timer.Dispose();if(game!=null)game.Dispose();};
    }
    internal static int Command(string[] args){
        if(args.Length==1 && args[0]=="--self-test")return Test();
        if(args.Length==3 && args[0]=="--export"){
            try{Pack(args[1],args[2],"",DateTime.MinValue,"last log export");return 0;}
            catch{return 1;}
        }
        return 2;
    }
    static int Test(){
        string d=Path.Combine(Path.GetTempPath(),"FoC-"+Guid.NewGuid().ToString("N"));
        string relay=Path.Combine(d,"foc_relay");
        Directory.CreateDirectory(relay);
        try{
            if(RelayPath(d)!=relay)return 5;
            relay=Path.Combine(d,"foc_relay_109");
            Directory.CreateDirectory(relay);
            File.WriteAllText(Path.Combine(relay,"dev-1.0.9.txt"),"test");
            if(RelayPath(d)!=relay)return 6;
            relay=Path.Combine(d,"foc_coop");
            Directory.CreateDirectory(relay);
            File.WriteAllText(Path.Combine(relay,"manifest.txt"),BuildInfo.Product+"\n");
            if(RelayPath(d)!=relay || RelayVersion(relay)!=BuildInfo.Version)return 8;
            string s=Path.Combine(relay,"relay.status");
            File.WriteAllText(s,"role=join\nstate=joined: waiting\nmember=76561198000000000 Secret\npersona=Secret\npeer=76561198000000000 tx=16 rx=99\nchapter=1\nsteamGameDrops=2\n"+
                "go=1|L01_Secret\ngo=2|L01_TheExodus_BASE_m\n");
            string sample=Snapshot(s);
            if(!sample.Contains("go=2|L01_TheExodus_BASE_m") || sample.Contains("Secret"))return 9;
            File.WriteAllText(Path.Combine(d,"foc_coop.log"),
                "[   5 ms t1122] cmdline: Secret\n[  15 ms t1122] trace: local pc=Secret pawn=Secret(idle) at 2,3,4 vel 0,0,0 rot 0,0 view 0,0 -> Secret hp=2 downed=0 hidden=0 cine=0 matanim=0 desync=-1\n"+
                "[ 15 ms t1122] activity: rev=1 SeqEvent_LOS total=1\n[ 15 ms t1122] rally: recovered slot index=2\n"+
                "[ 16 ms t1122] EXCEPTION c0000005 at 00000000 in C:\\Secret\\TFOC.exe (base 00000)\n"+
                "[ 21 ms t1122] lobby: host started (1|L01_TheExodus_BASE_m) -> open 127.0.0.1:7790?Name=Secret\n");
            File.WriteAllText(Path.Combine(relay,"relay.log"),"==== 2018-01-01 10:00:00 FoCRelay join\nstate: Steam offline\n==== "+DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" FoCRelay join\nstate: invitation pending\nSteam OK as Secret\n");
            string row=DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ",System.Globalization.CultureInfo.InvariantCulture)+" session=20261010-111111-42 player=2 part=1 tx=23 rx=17 steamDrops=1 localDrops=0 chapter=1 mission=2 loaded=1 epoch=123 seq=443 release=1 obj=-1 markers=2 actions=7 flags=3";
            File.WriteAllLines(Path.Combine(relay,"FoC-20261010-111111-42-slot2-1.log"),new[]{row,row+" Secret",row.Replace("seq=443","seq=76561198000000000"),row.Replace("player=2","player=3"),"2018-01-01T10:00:00Z"+row.Substring(20)});
            File.AppendAllText(Path.Combine(d,"foc_coop.log"),"[ 37 ms t1] partyui: build "+BuildInfo.Version+
                "\n[ 47 ms t1] sync: audit=host seq=443 epoch=123 release=1 obj=-1 markers=2 actions=7 chapter=1 anim=1 counts=0,0,0,0,0,0 bytes=128 attemptedMask=1 acceptedMask=1\n");
            for(int i=0;i<2;i++){
                string file=Pack(d,d,i==0?sample:"",i==0?DateTime.UtcNow.AddSeconds(-1):DateTime.MinValue,"test");
                string all="";
                using(var z=new ZipArchive(File.OpenRead(file),ZipArchiveMode.Read))
                    foreach(var entry in z.Entries)using(var r=new StreamReader(entry.Open()))all+=r.ReadToEnd();
                if(all.Contains("Secret")||all.Contains("76561198")||all.Contains("Steam offline")||!all.Contains("activity: rev=1")||!all.Contains("rally: recovered")||!all.Contains("trace: local")||!all.Contains("TFOC.exe"))return 2;
                if(i==0 && (!all.Contains("tx=16 rx=99")||!all.Contains("invitation pending")))return 3;
                if(i==1 && all.Contains("invitation pending"))return 4;
                if(!all.Contains(T("Слот 2","Slot 2"))||!all.Contains("123/443")||!all.Contains(T("Замеров с согласия участников 1.","Consented samples 1."))||!all.Contains("Game build: "+BuildInfo.Version))return 7;
            }
            return 0;
        }finally{Directory.Delete(d,true);}
    }
}
