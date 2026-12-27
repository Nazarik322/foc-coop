using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Win32;

sealed class FoCLogs : Form {
    static string FindGame() {
        var roots=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        roots.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),"Steam"));
        foreach (string key in new[]{@"HKEY_CURRENT_USER\Software\Valve\Steam",@"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam",
            @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam"}) {
            try {
                string root=Registry.GetValue(key,key.StartsWith("HKEY_CURRENT_USER")?"SteamPath":"InstallPath",null) as string;
                if (!String.IsNullOrEmpty(root)) roots.Add(root);
            } catch {}
        }
        foreach (string root in new List<string>(roots)) try {
            string vdf=Path.Combine(root,"steamapps","libraryfolders.vdf");
            if (File.Exists(vdf)) foreach(Match m in Regex.Matches(File.ReadAllText(vdf),@"""path""\s+""([^""]+)"""))
                roots.Add(m.Groups[1].Value.Replace(@"\\",@"\"));
        } catch {}
        foreach (string root in roots) try {
            string apps=Path.Combine(root,"steamapps"), manifest=Path.Combine(apps,"appmanifest_213120.acf");
            string dir="Transformers Fall of Cybertron";
            if (File.Exists(manifest)) {
                var match=Regex.Match(File.ReadAllText(manifest),@"""installdir""\s+""([^""]+)""");
                if (match.Success) dir=match.Groups[1].Value;
            }
            string game=Path.Combine(apps,"common",dir);
            if (File.Exists(Path.Combine(game,"Binaries","TFOC.exe"))) return game;
        } catch {}
        return "";
    }

    static readonly Regex gameLine=new Regex(@"^\[\s*(\d+) ms t\d+\] (.+)$",RegexOptions.Compiled);
    static readonly Regex keep=new Regex(@"^(?:partyui|activity|rally|camview|scene|protect|downed|slow|trace(?:-chg)?|tp\w*|rescue|reconcile|leash|waitguest|ready|kismet|kmirror|texsync|gfxdiag|cinesync|scriptdown|title|stream|spawn|CRASHSTACK|tick|lobby|sync):",RegexOptions.Compiled);
    static readonly Regex sensitive=new Regex(@"(?i)(?:[a-z]:[\\/]|\\\\|[?&](?:name|password)=|https?://|cmdline|steamid|[^\s]+@|(?:\d{1,3}\.){3}\d{1,3})",RegexOptions.Compiled);
    static readonly Regex ids=new Regex(@"\d{15,}",RegexOptions.Compiled);
    static readonly Regex state=new Regex(@"^(?:waiting for invitation|invitation pending|incompatible lobby|creating lobby|creating the lobby failed|joining lobby|joining the lobby failed|wrong Steam AppID|Steam offline|Steam license unavailable|Steam interface unavailable|unexpected steam_appid.txt|local port busy|host left the lobby|host silent for 20 s|starting)$");
    static string State(string s){
        if(state.IsMatch(s)) return s;
        foreach(string key in new[]{"hosting:","joined:","connected:","stopped","Steam init failed","steam_api.dll"})
            if(s.StartsWith(key,StringComparison.Ordinal)) return key.TrimEnd(':');
        return "other";
    }
    static string Filter(string line){
        Match m=gameLine.Match(line);
        if(!m.Success) return null;
        string v=m.Groups[2].Value;
        if(v.StartsWith("EXCEPTION ")){
            Match ex=Regex.Match(v,@"^EXCEPTION ([a-fA-F0-9]+) at [a-fA-F0-9]+ in (.*?)(?: \(base |$)");
            v="exception "+ex.Groups[1].Value+" "+Regex.Match(ex.Groups[2].Value,@"(?i)[a-z0-9_.-]+\.(?:dll|exe)$").Value;
        } else if(v.StartsWith("lobby: host started")) v=v.Split('>')[0].TrimEnd(' ','-');
        else if(v.StartsWith("lobby: relay gone")) v="lobby: relay ended";
        else if(v.StartsWith("lobby: joining")) v="lobby: joining";
        else if(v.StartsWith("sync: objective")) v=v.Split('\'')[0];
        else if(!keep.IsMatch(v) || sensitive.IsMatch(v)) return null;
        return m.Groups[1].Value+"ms "+ids.Replace(v,"[id]");
    }
    static StreamReader Reader(string path){
        return new StreamReader(new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete),Encoding.UTF8);
    }
    static string Snapshot(string path){
        var b=new StringBuilder(); int members=0;
        using(var r=Reader(path)){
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
    static string RelayPath(string bin) {
        string managed=Path.Combine(bin,"foc_relay_109");
        return File.Exists(Path.Combine(managed,"dev-1.0.9.txt"))?managed:Path.Combine(bin,"foc_relay");
    }
    static string Pack(string bin,string dest,string samples,DateTime start,string end){
        string game=Path.Combine(bin,"foc_coop.log"), relay=RelayPath(bin);
        string result=Path.Combine(dest,"FoC-Logs-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,6)+".zip");
        int count=0; bool hasRelay=false;long maxMs=0;
        DateTime last=File.GetLastWriteTimeUtc(game);
        if(start==DateTime.MinValue && !File.Exists(game))throw new IOException("Журнал foc_coop.log не найден. Проверьте установку мода.");
        try {
            using(var f=new FileStream(result+".part",FileMode.CreateNew,FileAccess.Write))
            using(var z=new ZipArchive(f,ZipArchiveMode.Create)){
                using(var w=Writer(z,"game.log")){
                    if(File.Exists(game) && (start==DateTime.MinValue || last>=start.AddSeconds(-2))){
                        using(var r=Reader(game)){
                            string l;
                            while((l=r.ReadLine())!=null){
                                if(l.Length>4096) continue;
                                Match m=gameLine.Match(l); long ms;
                                if(m.Success && long.TryParse(m.Groups[1].Value,out ms) && ms<864000000) maxMs=Math.Max(maxMs,ms);
                                string clean=Filter(l); if(clean==null) continue;
                                if(clean.Contains("lobby: created")||clean.Contains("lobby: joining"))hasRelay=true;
                                if(++count>500000){w.WriteLine("limit reached");break;}
                                w.WriteLine(clean);
                            }
                        }
                    }
                }
                DateTime since=start==DateTime.MinValue && last.Year>2000?last.AddMilliseconds(-maxMs):start;
                using(var w=Writer(z,"network.log")){
                    w.WriteLine(samples);
                    string file=Path.Combine(relay,"relay.log");
                    if((hasRelay||samples.Length>0) && File.Exists(file)){
                        try{
                            using(var r=Reader(file)){
                                bool active=false;string l;
                                while((l=r.ReadLine())!=null){
                                    if(l.StartsWith("==== ")){
                                        DateTime stamp=DateTime.MinValue;
                                        active=l.Length>=24 && DateTime.TryParseExact(l.Substring(5,19),"yyyy-MM-dd HH:mm:ss",System.Globalization.CultureInfo.InvariantCulture,System.Globalization.DateTimeStyles.AssumeLocal,out stamp) && stamp.ToUniversalTime()>=since.AddSeconds(-3);
                                        if(active)w.WriteLine("relay UTC "+stamp.ToUniversalTime().ToString("o"));
                                    } else if(active && l.StartsWith("state: ")) w.WriteLine(State(l.Substring(7)));
                                    else if(active && Regex.IsMatch(l,@"^(?:Steam AppID 213120: logged in, subscription verified|CreateLobby failed: \d+|mission: metadata rejected|mission: peer socket error \d+|mission published: \d+\|[A-Za-z0-9_]+ port \d+)$")) w.WriteLine(l);
                                }
                            }
                        } catch(IOException){w.WriteLine("relay unavailable");}
                    }
                }
                using(var w=Writer(z,"session.txt")){
                    w.WriteLine("FoC Logs 1 / UTC "+DateTime.UtcNow.ToString("o"));
                    w.WriteLine("Capture: "+end);
                    if(since.Year>2000)w.WriteLine("Start UTC (estimated for export): "+since.ToString("o"));
                    w.WriteLine("Game events: "+count+" / elapsed ms: "+maxMs);
                    w.WriteLine("Mod marker: "+(File.Exists(Path.Combine(relay,"dev-1.0.9.txt"))?"1.0.9 Dev":File.Exists(Path.Combine(relay,"dev-1.0.8.txt"))?"1.0.8 Dev":File.Exists(Path.Combine(relay,"dev-1.0.7.txt"))?"1.0.7 Dev":File.Exists(Path.Combine(relay,"dev-1.0.6.txt"))?"1.0.6 Dev":File.Exists(Path.Combine(relay,"dev-1.0.5.txt"))?"1.0.5 Dev":File.Exists(Path.Combine(relay,"dev-1.0.4.txt"))?"1.0.4 Dev":File.Exists(Path.Combine(relay,"dev-1.0.3.txt"))?"1.0.3 Dev":"unknown"));
                    w.WriteLine("Network samples: "+(samples.Length>0?"yes":"none"));
                    if(count==0)w.WriteLine("No current game trace. Check mod installation.");
                }
            }
            File.Move(result+".part",result);
            return result;
        }catch{if(File.Exists(result+".part"))File.Delete(result+".part");throw;}
    }
    string bin,output;
    DateTime start=DateTime.MinValue, lastStatus=DateTime.MinValue;
    Process game;
    StringBuilder samples=new StringBuilder();
    Timer timer=new Timer();
    Label status=new Label();
    Button save=new Button(),open=new Button();
    int misses;
    void Finish(string reason){
        timer.Stop();save.Enabled=false;
        try{
            output=Pack(bin,Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),samples.ToString(),start,reason);
            status.Text="Готово. Отправьте этот архив с рабочего стола:\n"+Path.GetFileName(output);
            open.Enabled=true;
        }catch(Exception e){status.Text="Не удалось сохранить архив. "+e.Message;save.Enabled=true;}
    }
    void Watch(object sender,EventArgs args){
        try{
            if(game==null){
                foreach(var p in Process.GetProcessesByName("TFOC")){
                    try{
                        if(game==null && String.Equals(p.MainModule.FileName,Path.Combine(bin,"TFOC.exe"),StringComparison.OrdinalIgnoreCase)){
                            start=p.StartTime.ToUniversalTime();game=p;
                            save.Text="Сохранить сейчас";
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
            status.Text="Идёт запись. Можно свернуть это окно.\nПосле выхода из игры ZIP появится на рабочем столе.";
        }catch(IOException){}catch(UnauthorizedAccessException){}
        if(game!=null && game.HasExited && ++misses>=2){
            string reason="process exit";
            try {reason+=" "+game.ExitCode;} catch(InvalidOperationException){} catch(System.ComponentModel.Win32Exception){}
            Finish(reason);
        }
    }
    FoCLogs(string path){
        bin=path;
        Text="FoC Co-op  •  Диагностика";
        Font=new Font("Segoe UI",10);ClientSize=new Size(540,174);
        StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
        status.SetBounds(18,16,505,88);
        status.Text="Ожидаю запуск игры через Steam. Оставьте это окно открытым.\nЕсли уже вышли из игры, сохраните последний журнал до следующего запуска.";
        save.SetBounds(18,114,252,40);save.Text="Сохранить последнюю игру";
        open.SetBounds(282,114,238,40);open.Text="Показать архив";open.Enabled=false;
        save.Click+=delegate{Finish(game==null?"last log export":"manual snapshot");};
        open.Click+=delegate{Process.Start("explorer.exe","/select,\""+output+"\"");};
        Controls.AddRange(new Control[]{status,save,open});
        timer.Interval=1000;timer.Tick+=Watch;timer.Start();
        Shown+=delegate{Watch(null,null);};
    }
    [STAThread] static int Main(string[] args){
        if(args.Length==1 && args[0]=="--self-test")return Test();
        if(args.Length==3 && args[0]=="--export"){
            try{Pack(args[1],args[2],"",DateTime.MinValue,"last log export");return 0;}
            catch{return 1;}
        }
        Application.EnableVisualStyles();
        string bin=AppDomain.CurrentDomain.BaseDirectory;
        if(!File.Exists(Path.Combine(bin,"TFOC.exe"))) bin=Path.Combine(FindGame(),"Binaries");
        if(!File.Exists(Path.Combine(bin,"TFOC.exe"))){
            using(var dlg=new OpenFileDialog{Title="Выберите TFOC.exe в папке Binaries",Filter="TFOC.exe|TFOC.exe"}){
                if(dlg.ShowDialog()!=DialogResult.OK)return 1;
                bin=Path.GetDirectoryName(dlg.FileName);
            }
        }
        Application.Run(new FoCLogs(bin));return 0;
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
            string s=Path.Combine(relay,"relay.status");
            File.WriteAllText(s,"role=join\nstate=joined: waiting\nmember=76561198000000000 Secret\npersona=Secret\npeer=76561198000000000 tx=16 rx=99\nchapter=1\nsteamGameDrops=2\n");
            string sample=Snapshot(s);
            File.WriteAllText(Path.Combine(d,"foc_coop.log"),"[   5 ms t1122] cmdline: Secret\n[  15 ms t1122] trace: local at 2,3,4\n[ 15 ms t1122] activity: rev=1\n[ 15 ms t1122] rally: checkpoint\n[ 16 ms t1122] EXCEPTION c0000005 at 00000000 in C:\\Secret\\TFOC.exe (base 00000)\n[ 21 ms t1122] lobby: host started (1|L01) -> open 127.0.0.1:7790?Name=Secret\n");
            File.WriteAllText(Path.Combine(relay,"relay.log"),"==== 2018-01-01 10:00:00 FoCRelay join\nstate: Steam offline\n==== "+DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" FoCRelay join\nstate: invitation pending\nSteam OK as Secret\n");
            for(int i=0;i<2;i++){
                string file=Pack(d,d,i==0?sample:"",i==0?DateTime.UtcNow.AddSeconds(-1):DateTime.MinValue,"test");
                string all="";
                using(var z=new ZipArchive(File.OpenRead(file),ZipArchiveMode.Read))
                    foreach(var entry in z.Entries)using(var r=new StreamReader(entry.Open()))all+=r.ReadToEnd();
                if(all.Contains("Secret")||all.Contains("76561198")||all.Contains("Steam offline")||!all.Contains("activity: rev=1")||!all.Contains("rally: checkpoint")||!all.Contains("trace: local")||!all.Contains("TFOC.exe"))return 2;
                if(i==0 && (!all.Contains("tx=16 rx=99")||!all.Contains("invitation pending")))return 3;
                if(i==1 && all.Contains("invitation pending"))return 4;
            }
            return 0;
        }finally{Directory.Delete(d,true);}
    }
}
