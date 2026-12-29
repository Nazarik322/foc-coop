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

sealed class FoCLogs : Form {
    static readonly Regex gameLine=new Regex(@"^\[\s*(\d+) ms t\d+\] (.+)$",RegexOptions.Compiled);
    static readonly Regex keep=new Regex(@"^(?:partyui|activity|abilities|cinehide|chapter|rally|camview|scene|protect|downed|slow|trace(?:-chg)?|tp\w*|rescue|reconcile|leash|waitguest|ready|kismet|kmirror|texsync|gfxdiag|cinesync|scriptdown|title|stream|spawn|CRASHSTACK|tick|lobby|sync):",RegexOptions.Compiled);
    static readonly Regex sensitive=new Regex(@"(?i)(?:[a-z]:[\\/]|\\\\|(?:^|[^a-z0-9])(?:(?:player[_-]?|user[_-]?)?name|persona|password|token|access[_-]?token|authorization|cookie|secret|email|api[_-]?key|steam[_-]?id)[""']?\s*[=:]|https?://|@|(?:\d{1,3}\.){3}\d{1,3})",RegexOptions.Compiled|RegexOptions.CultureInvariant);
    static readonly char[] delimiters={'=',':','\\','/','@','.'};
    static readonly Regex buildHeader=new Regex(@"^partyui: build (\d{1,3}\.\d{1,3}\.\d{1,3}(?: Dev)?)(?: Trace| Campaign| Team(?: Restart-Fuse Test \d{1,3})?)?$",RegexOptions.Compiled);
    static readonly Regex ids=new Regex(@"\d{15,}",RegexOptions.Compiled);
    static readonly Regex state=new Regex(@"^(?:waiting for invitation|invitation pending|incompatible lobby|creating lobby|creating the lobby failed|joining lobby|joining the lobby failed|wrong Steam AppID|Steam offline|Steam license unavailable|Steam interface unavailable|unexpected steam_appid.txt|local port busy|host left the lobby|host silent for 20 s|starting)$");
    static string State(string s){
        if(state.IsMatch(s)) return s;
        foreach(string key in new[]{"hosting:","joined:","connected:","stopped","Steam init failed","steam_api.dll"})
            if(s.StartsWith(key,StringComparison.Ordinal)) return key.TrimEnd(':');
        return "other";
    }
    static string Filter(Match m){
        if(!m.Success) return null;
        string v=m.Groups[2].Value;
        if(v.StartsWith("EXCEPTION ")){
            Match ex=Regex.Match(v,@"^EXCEPTION ([a-fA-F0-9]+) at [a-fA-F0-9]+ in (.*?)(?: \(base |$)");
            v="exception "+ex.Groups[1].Value+" "+Regex.Match(ex.Groups[2].Value,@"(?i)[a-z0-9_.-]+\.(?:dll|exe)$").Value;
        } else if(v.StartsWith("lobby: host started")) v=v.Split('>')[0].TrimEnd(' ','-');
        else if(v.StartsWith("lobby: relay gone")) v="lobby: relay ended";
        else if(v.StartsWith("lobby: joining")) v="lobby: joining";
        else if(v.StartsWith("sync: objective")) v=v.Split('\'')[0];
        else if(v.StartsWith("autorestart: Enter")) v="autorestart: Enter";
        else if(v.StartsWith("hudscan: ")){
            // Report the kind of observation, never dump pointers or object names.
            if(v=="hudscan: no local controller" || v=="hudscan: myHUD null"){}
            else if(Regex.IsMatch(v,@"^hudscan: myHUD [a-fA-F0-9]{8,16} ")) v="hudscan: myHUD present";
            else if(Regex.IsMatch(v,@"^hudscan: \+0x[a-fA-F0-9]+ -> [a-fA-F0-9]{8,16} ")) v="hudscan: movie reference";
            else return null;
        }
        else if(v=="guard: LookInversionTutorial remote controller has no dialog owner, completing action") {}
        else if(!keep.IsMatch(v)) return null;
        if(v.StartsWith("partyui: build") && !buildHeader.IsMatch(v)) return null;
        if(v.IndexOf("cmdline",StringComparison.OrdinalIgnoreCase)>=0 ||
           v.IndexOf("steamid",StringComparison.OrdinalIgnoreCase)>=0 ||
           (v.IndexOfAny(delimiters,v.IndexOf(':')+1)>=0 && sensitive.IsMatch(v))) return null;
        return m.Groups[1].Value+"ms "+ids.Replace(v,"[id]");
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
                else if(Regex.IsMatch(l,@"^(?:role=(?:host|join)|(?:peers|tx|rx|chapter|steamGameDrops|localGameDrops)=\d{1,14}|go=\d{1,8}\|[A-Za-z0-9_]{1,96})$")) b.Append(" "+l);
                else if(Regex.IsMatch(l,@"^peer=\d+ tx=\d{1,14} rx=\d{1,14}$")) b.Append(" "+l.Substring(l.IndexOf(' ')+1));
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
        int host,sent,got,held,solo,pending,abort,restart,release,exceptions,engine,rescue,refused,inventory,ammo,wrongMap;
        readonly string[] seen=new string[5];
        static readonly Regex stamp=new Regex(@"sync: audit=(host|guest_accepted|guest_wait) seq=([0-9]{1,10}) epoch=([0-9]{1,10}) ");
        static readonly Regex markers=new Regex(@"sync: markers mirrored=\d+ pending=[1-9]");
        static readonly Regex accepted=new Regex(@" acceptedMask=[1-9a-fA-F]");
        static readonly Regex progress=new Regex(@" epoch=([0-9]{1,10}) seq=([0-9]{1,10}) release=([01]) obj=(-?\d+) markers=(-?\d+) actions=(-?\d+) flags=([0-7])$");
        string lastHost="-",lastGuest="-";
        public void Add(string line){
            if(line.Contains("sync: audit=")){
                Match m=stamp.Match(line); if(!m.Success)return;
                string tag=m.Groups[3].Value+"/"+m.Groups[2].Value;
                switch(m.Groups[1].Value){
                    case "host": host++;if(accepted.IsMatch(line))sent++;lastHost=tag;break;
                    case "guest_wait": held++;break;
                    case "guest_accepted": got++;lastGuest=tag;break;
                }
            }else if(line.Contains("activity: solo "))solo++;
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
        public void Row(int slot,string row){
            // Directory order is arbitrary. A late-read old part cannot
            // replace a more recent UTC sample in the summary.
            if(seen[slot]!=null && String.CompareOrdinal(row,0,seen[slot],0,20)<0)return;
            Match m=progress.Match(row);
            seen[slot]=row.Substring(0,20)+"  "+(m.Success?
                String.Format(T("загрузка/снимок {0}/{1}  старт {2}  цель {3}  маркеры {4}  действия {5}  флаги {6}","load/snapshot {0}/{1}  release {2}  objective {3}  markers {4}  actions {5}  flags {6}"),
                     m.Groups[1],m.Groups[2],m.Groups[3],m.Groups[4],m.Groups[5],m.Groups[6],m.Groups[7]):T("без снимка игры","no game snapshot"));
        }
        public void Write(StreamWriter w,string build,int rows,bool incomplete){
            w.WriteLine("FoC Co-op  •  "+(build??T("версия неизвестна","unknown version")));
            if(incomplete)w.WriteLine(T("Запись неполная. Часть событий не вошла в архив.","Incomplete recording. Some events were omitted."));
            w.WriteLine(T("В журнале учтены события текущей записи. Ноль может означать, что запись была выключена.","Counts cover this recording only. A zero can also mean that recording was disabled."));
            w.WriteLine(T("Хост сформировал {0} снимков. Сеть приняла к отправке хотя бы одному игроку {1}. Последняя загрузка/снимок {2}.","The host prepared {0} snapshots and queued {1} for at least one player. Last load/snapshot {2}."),host,sent,lastHost);
            w.WriteLine(T("Локальный гость принял {0}, ожидал старта {1}. Последняя загрузка/снимок {2}.","The local guest accepted {0} snapshots and waited for release on {1}. Last load/snapshot {2}."),got,held,lastGuest);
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
    static readonly Regex teamRow=new Regex(@"^([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z) session=([0-9]{8}-[0-9]{6}-[0-9]{1,10})(?: run=[0-9a-f]{32})? player=([0-4]) part=([0-9]{1,5}) tx=[0-9]{1,10} rx=[0-9]{1,10} steamDrops=[0-9]{1,10} localDrops=[0-9]{1,10} chapter=([0-9]|1[0-3]) mission=[0-9]{1,9} loaded=[01](?: epoch=[0-9]{1,10} seq=[0-9]{1,10} release=[01] obj=-?[0-9]{1,3} markers=-?[0-9]{1,2} actions=-?[0-9]{1,3} flags=[0-7])?$");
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
                        if(!m.Success||m.Groups[2].Value!=name.Groups[1].Value||m.Groups[4].Value!=name.Groups[3].Value||
                           !name.Groups[2].Value.EndsWith(m.Groups[3].Value,StringComparison.Ordinal))continue;
                        DateTime t;
                        if(!DateTime.TryParseExact(m.Groups[1].Value,"yyyy-MM-dd'T'HH:mm:ss'Z'",System.Globalization.CultureInfo.InvariantCulture,
                              System.Globalization.DateTimeStyles.AssumeUniversal|System.Globalization.DateTimeStyles.AdjustToUniversal,out t)||t<min||t>max)continue;
                        report.Row(m.Groups[3].Value[0]-'0',row);
                        // The file's session field contains a local PID. Keep only the shared label.
                        w.WriteLine(row.Replace(" session="+m.Groups[2].Value,""));count++;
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
                                    else if(active && Regex.IsMatch(l,@"^(?:Steam AppID 213120: logged in, subscription verified|CreateLobby failed: \d+|mission: metadata rejected|mission: peer socket error \d+|mission published: \d+\|[A-Za-z0-9_]+ port \d+)$")) w.WriteLine(l);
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
    Label status=new Label();
    Button save=new Button();
    int misses;
    bool saving;
    void Finish(string reason){
        if(saving || output!=null)return;
        saving=true;timer.Stop();save.Enabled=false;
        status.Text=T("Сохраняю архив…","Saving archive…");
        status.ForeColor=Ui.Text;
        string snapshot=samples.ToString();
        var culture=System.Globalization.CultureInfo.CurrentUICulture;
        System.Threading.ThreadPool.QueueUserWorkItem(delegate{
            string path=null;
            Exception failure=null;
            var thread=System.Threading.Thread.CurrentThread;
            var previous=thread.CurrentUICulture;
            try{
                thread.CurrentUICulture=culture;
                path=Pack(bin,archiveDirectory,snapshot,start,reason);
            }catch(Exception e){failure=e;}
            finally{thread.CurrentUICulture=previous;}
            try{BeginInvoke(new Action(delegate{ExportFinished(path,failure);}));}
            catch(InvalidOperationException) when(IsDisposed || Disposing || !IsHandleCreated) {}
        });
    }
    void ExportFinished(string path,Exception failure){
        if(failure!=null){
            status.Text=T("Не удалось сохранить архив. ","Could not save the archive. ")+failure.Message;
            status.ForeColor=Ui.Error;
            if(game==null || misses==0)timer.Start();
        }else{
            output=path;
            status.Text=T("Архив на рабочем столе. Откройте summary.txt внутри ZIP.\n","Archive on your desktop. Open summary.txt inside the ZIP.\n")+Path.GetFileName(output);
            save.Text=T("Показать архив","Show archive");
            status.ForeColor=Ui.Success;
        }
        saving=false;save.Enabled=true;
    }
    void Watch(object sender,EventArgs args){
        try{
            if(game==null){
                foreach(var p in Process.GetProcessesByName("TFOC")){
                    try{
                        if(game==null && String.Equals(p.MainModule.FileName,Path.Combine(bin,"TFOC.exe"),StringComparison.OrdinalIgnoreCase)){
                            start=p.StartTime.ToUniversalTime();game=p;
                            save.Text=T("Сохранить сейчас","Save now");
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
            status.ForeColor=Ui.Text;
            status.Text=T("Идёт запись. Можно свернуть это окно.\nПосле выхода из игры ZIP появится на рабочем столе.","Recording. You can minimize this window.\nThe ZIP will appear on your desktop after you exit the game.");
        }catch(IOException){}catch(UnauthorizedAccessException){}
        if(game!=null && game.HasExited && ++misses>=2){
            string reason="process exit";
            try {reason+=" "+game.ExitCode;} catch(InvalidOperationException){} catch(System.ComponentModel.Win32Exception){}
            Finish(reason);
        }
    }
    internal FoCLogs(string path,string destination){
        bin=path;archiveDirectory=destination;
        Ui.Window(this,T("Диагностика","Diagnostics"),612,262);
        Text=BuildInfo.Product+"  /  "+T("Диагностика","Diagnostics");
        status.SetBounds(26,77,560,101);
        status.Text=T("Оставьте это окно открытым и запустите игру из Steam. После выхода ZIP появится на рабочем столе.\nЕсли вы уже вышли, сохраните журнал до следующего запуска.",
                      "Keep this window open and launch from Steam. A ZIP will appear on your desktop after you exit.\nAlready played? Save the log before launching again.");
        Controls.Add(status);
        Ui.Action(this,save,T("Сохранить последнюю игру","Save last game"),26,203,560,true);
        save.Click+=delegate{
            if(output==null)Finish(game==null?"last log export":"manual snapshot");
            else try{Process.Start("explorer.exe","/select,\""+output+"\"");}
            catch(System.ComponentModel.Win32Exception e){status.Text=e.Message;}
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
            File.WriteAllText(s,"role=join\nstate=joined: waiting\nmember=76561198000000000 Secret\npersona=Secret\npeer=76561198000000000 tx=16 rx=99\nchapter=1\nsteamGameDrops=2\n");
            string sample=Snapshot(s);
            File.WriteAllText(Path.Combine(d,"foc_coop.log"),"[   5 ms t1122] cmdline: Secret\n[  15 ms t1122] trace: local at 2,3,4\n[ 15 ms t1122] activity: rev=1\n[ 15 ms t1122] rally: checkpoint\n[ 16 ms t1122] EXCEPTION c0000005 at 00000000 in C:\\Secret\\TFOC.exe (base 00000)\n[ 21 ms t1122] lobby: host started (1|L01) -> open 127.0.0.1:7790?Name=Secret\n");
            File.WriteAllText(Path.Combine(relay,"relay.log"),"==== 2018-01-01 10:00:00 FoCRelay join\nstate: Steam offline\n==== "+DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" FoCRelay join\nstate: invitation pending\nSteam OK as Secret\n");
            string row=DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ",System.Globalization.CultureInfo.InvariantCulture)+" session=20261010-111111-42 player=2 part=1 tx=23 rx=17 steamDrops=1 localDrops=0 chapter=1 mission=2 loaded=1 epoch=123 seq=443 release=1 obj=-1 markers=2 actions=7 flags=3";
            File.WriteAllLines(Path.Combine(relay,"FoC-20261010-111111-42-slot2-1.log"),new[]{row,row+" Secret",row.Replace("seq=443","seq=76561198000000000"),row.Replace("player=2","player=3"),"2018-01-01T10:00:00Z"+row.Substring(20)});
            File.AppendAllText(Path.Combine(d,"foc_coop.log"),"[ 37 ms t1] partyui: build "+BuildInfo.Version+"\n[ 47 ms t1] sync: audit=host seq=443 epoch=123 release=1 attemptedMask=1 acceptedMask=1\n");
            for(int i=0;i<2;i++){
                string file=Pack(d,d,i==0?sample:"",i==0?DateTime.UtcNow.AddSeconds(-1):DateTime.MinValue,"test");
                string all="";
                using(var z=new ZipArchive(File.OpenRead(file),ZipArchiveMode.Read))
                    foreach(var entry in z.Entries)using(var r=new StreamReader(entry.Open()))all+=r.ReadToEnd();
                if(all.Contains("Secret")||all.Contains("76561198")||all.Contains("Steam offline")||!all.Contains("activity: rev=1")||!all.Contains("rally: checkpoint")||!all.Contains("trace: local")||!all.Contains("TFOC.exe"))return 2;
                if(i==0 && (!all.Contains("tx=16 rx=99")||!all.Contains("invitation pending")))return 3;
                if(i==1 && all.Contains("invitation pending"))return 4;
                if(!all.Contains(T("Слот 2","Slot 2"))||!all.Contains("123/443")||!all.Contains(T("Замеров с согласия участников 1.","Consented samples 1."))||!all.Contains("Game build: "+BuildInfo.Version))return 7;
            }
            return 0;
        }finally{Directory.Delete(d,true);}
    }
}
