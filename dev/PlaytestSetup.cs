using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyVersion("1.0.9.0")]
[assembly: AssemblyProduct("FoC Co-op 1.0.9 Dev")]

sealed class PlaytestSetup : Form {
    const string TitleText = "FoC Co-op 1.0.9 • Управление модом";
    const string GameHash = "4ffb4d0a0cd9017bf7ddd5e4e8ba6e54b0b81cab76568710662a508e4252d8df";
    const string ApiHash = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da";
    static readonly string[] Names = { "dinput8.dll", @"foc_relay_109\FoCRelay.exe",
        @"foc_relay_109\steam_api.dll", @"foc_relay_109\dev-1.0.9.txt" };
    const string LegacyId = @"foc_relay\steam_appid.txt";

    TextBox folder = new TextBox();
    Label status = new Label();
    Button install = new Button(), remove = new Button();

    static void Check(bool ok,string message) { if (!ok) throw new InvalidOperationException(message); }
    static string Hash(byte[] bytes) {
        using (var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
    }
    static byte[][] Payload() {
        var files=new byte[Names.Length][];
        for(int i=0;i<3;i++) {
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(Path.GetFileName(Names[i])))
            using (var ms=new MemoryStream()) { stream.CopyTo(ms); files[i]=ms.ToArray(); }
        }
        Check(Hash(files[2])==ApiHash,"Неверная библиотека Steam.");
        var manifest=new StringBuilder("FoC Co-op Dev 1.0.9\n");
        for(int i=0;i<3;i++) manifest.Append(Hash(files[i])).Append("  ").Append(Names[i]).Append('\n');
        files[3]=Encoding.ASCII.GetBytes(manifest.ToString());
        return files;
    }
    static string Binaries(string path) {
        path=path.Trim().Trim('"');
        Check(path.Length!=0,"Выберите папку игры.");
        string full=Path.GetFullPath(path);
        return File.Exists(Path.Combine(full,"TFOC.exe")) ? full : Path.Combine(full,"Binaries");
    }
    static void NoLink(string path) {
        if (File.Exists(path) || Directory.Exists(path))
            Check((File.GetAttributes(path)&FileAttributes.ReparsePoint)==0,"Ссылка вместо файла или папки: "+path);
    }
    static void VerifyGame(string bin) {
        string exe=Path.Combine(bin,"TFOC.exe");
        Check(File.Exists(exe),"Не найден Binaries\\TFOC.exe. Выберите папку игры или Binaries.");
        NoLink(exe);
        using (var stream=File.OpenRead(exe))
        using (var reader=new BinaryReader(stream)) {
            Check(stream.Length>=1024+16121344 && reader.ReadUInt16()==0x5a4d,"Неверный TFOC.exe.");
            stream.Position=60; stream.Position=reader.ReadUInt32();
            Check(reader.ReadUInt32()==0x4550 && reader.ReadUInt16()==0x14c,"Требуется TFOC.exe для x86.");
            stream.Position=1024;
            Check(Hash(reader.ReadBytes(16121344))==GameHash,"Неподдерживаемая версия TFOC.exe. Требуется Steam 12831.");
        }
    }
    static bool Same(string path,byte[] data) {
        return File.Exists(path) && new FileInfo(path).Length==data.Length && Hash(File.ReadAllBytes(path))==Hash(data);
    }
    // Hashes of the three 0.6.6 packages and their Steam 12831 backups. No game data is embedded.
        static readonly string[] files={"UI_FrontEnd_m.xxx","UI_Lobby_m.xxx","UI_Lobby_ESC_m.xxx"};
        static readonly string[] stock={
            "1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2",
            "3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",
            "3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446"};
        static readonly string[] party={
            "3e19a89077565e6098d35694e85c057dcb5272f3a502a9d5502075c16266db72",
            "7cb38adf8fbd916c37ea0fe4a43a8b3f1e6c5bf328493a28db5bf571084ce40c",
            "ee9a731f010ffc2d320fef856d83da6a4bf6a18e3ae06d181e043e8bd472b7df"};
    static bool Exists(string path) {
        NoLink(path);
        Check(!Directory.Exists(path),"Ожидался файл: "+path);
        return File.Exists(path);
    }
    static string Digest(string path) {
        if (!Exists(path)) return null;
        using (var stream=File.OpenRead(path))
        using (var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    // Only fixed paths are accepted. A local manifest records ownership, not
    // provenance. Never load a previous DLL or execute an archived program.
    sealed class Change {
        public string path, before, backup, temp;
        public byte[] next;
        public bool keep, done;
    }
    sealed class Plan {
        readonly List<Change> changes=new List<Change>();
        public void Set(string file,string expected,byte[] next,bool keep) {
            if (expected==(next==null?null:Hash(next))) return;
            changes.Add(new Change {path=file,before=expected,next=next,keep=keep});
        }
        public string Commit(string bin,string relay) {
            if (changes.Count==0) return null;
            bool created=!Directory.Exists(relay);
            string stage=Path.Combine(bin,"FoC-backup-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(stage);
            bool success=false;
            try {
                if (created) Directory.CreateDirectory(relay);
                int n=0;
                foreach(Change c in changes) {
                    c.backup=Path.Combine(stage,(++n)+"-"+Path.GetFileName(c.path)+".bak");
                    if (c.next!=null) {
                        c.temp=Path.Combine(stage,n+".new");
                        using (FileStream f=File.Open(c.temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                            f.Write(c.next,0,c.next.Length);
                    }
                }
                foreach(Change c in changes) {
                    Check(Digest(c.path)==c.before,"Файл изменился во время установки: "+c.path);
                    if (c.next==null) File.Move(c.path,c.backup);
                    else if (c.before==null) File.Move(c.temp,c.path);
                    else File.Replace(c.temp,c.path,c.backup);
                    c.done=true;
                    Check((c.before==null || Digest(c.backup)==c.before) &&
                        (c.next==null || Same(c.path,c.next)),"Ошибка проверки: "+c.path);
                }
                success=true;
            } catch (Exception error) {
                bool failed=false;
                for(int i=changes.Count-1;i>=0;i--) {
                    Change c=changes[i];
                    if(!c.done) continue;
                    try {
                        if(c.next==null) File.Move(c.backup,c.path);
                        else {
                            Check(Same(c.path,c.next),"Файл изменён извне.");
                            if(c.before==null) File.Move(c.path,c.temp);
                            else File.Replace(c.backup,c.path,c.temp);
                        }
                        if(Digest(c.path)!=c.before) failed=true;
                    } catch { failed=true; }
                }
                if(failed) throw new IOException("Откат неполный. Сохраните копии: "+stage,error);
                if(error is IOException) throw new IOException("Изменения отменены. Закройте игру и программы, использующие файлы мода. "+error.Message,error);
                throw;
            } finally {
                // Cleanup must never undo a successful transaction or hide a
                // rollback error. Only discard verified, reproducible bytes.
                foreach(Change c in changes) try {
                    if(c.temp!=null && Exists(c.temp) && Same(c.temp,c.next)) File.Delete(c.temp);
                    if(success && !c.keep && c.before!=null && Digest(c.backup)==c.before) File.Delete(c.backup);
                } catch(IOException) {} catch(UnauthorizedAccessException) {}
                try {
                    if(Directory.GetFileSystemEntries(stage).Length==0) Directory.Delete(stage);
                    if((success || created) && Directory.Exists(relay) && Directory.GetFileSystemEntries(relay).Length==0) Directory.Delete(relay);
                } catch(IOException) {} catch(UnauthorizedAccessException) {}
            }
            return Directory.Exists(stage)?stage:null;
        }
    }

    static void Menus(Plan plan,string bin,bool uninstall,int version) {
        string trans=Path.Combine(Directory.GetParent(bin).FullName,"TransGame"), cooked=Path.Combine(trans,"CookedPC");
        NoLink(trans); NoLink(cooked);
        for(int i=0;i<3;i++) {
            string active=Path.Combine(cooked,files[i]);
            string current=Digest(active);
            string original=active+(i==0?".foc-preview02.original":".foc-ui061.original");
            string saved=active+".foc-dev109.previous";
            string source=current==stock[i]?active:null;
            string savedHash=null;
            for(int v=103;v<=109;v++) {
                string prior=active+".foc-dev"+v+".previous";
                string hash=Digest(prior);
                if(hash==null) continue;
                Check(hash==stock[i] || hash==party[i],"Неизвестная резервная копия: "+Path.GetFileName(prior));
                if(hash==stock[i]) source=prior;
                if(v==109) savedHash=hash;
                if(v!=109 || uninstall) plan.Set(prior,hash,null,v!=109 || hash!=stock[i]);
            }
            if(source==null && Digest(original)==stock[i]) source=original;
            Check(source!=null,"Нет проверенного оригинала "+files[i]+". Проверьте целостность игры в Steam. Файлы не изменены.");
            bool vanilla=current==stock[i], classic=current==party[i];
            bool ours=false;
            if(!vanilla && !classic && current!=null) {
                Check(new FileInfo(active).Length<=60000000,"Неверный размер "+files[i]);
                byte[] raw=File.ReadAllBytes(active);
                ours=PartyPatch.Matches(raw,i);
                bool known=ours || (version>=104 && version<=108 && PartyPatch.Matches(raw,i,version));
                Check(known,"Неизвестное меню "+files[i]+". Файлы сохранены.");
            }
            byte[] clean=File.ReadAllBytes(source);
            Check(Hash(clean)==stock[i],"Оригинал меню изменился.");
            if(!uninstall) plan.Set(saved,savedHash,clean,savedHash==party[i]);
            if(uninstall || !ours)
                plan.Set(active,current,uninstall?clean:PartyPatch.Build(clean,i),!vanilla && !ours);
        }
    }
    static string LegacyName(int i) {return Names[i].Replace(@"foc_relay_109\",@"foc_relay\");}
    static void CheckManifest(string path,int version,string[] paths,string[] hashes,bool managed) {
        var manifest=new StringBuilder(version==102?"FoC Co-op Playtest 1.0.2\n":"FoC Co-op Dev 1.0."+(version-100)+"\n");
        for(int i=0;i<paths.Length;i++) {
            Check(hashes[i]!=null,"Отсутствует "+Path.GetFileName(paths[i])+". Установка не изменена.");
            manifest.Append(hashes[i]).Append("  ").Append(i==3?LegacyId:managed?Names[i]:LegacyName(i)).Append('\n');
        }
        Check(hashes[2]==ApiHash && Same(path,Encoding.ASCII.GetBytes(manifest.ToString())),
            "Файлы отличаются от описи "+Path.GetFileName(path)+". Сторонние файлы сохранены.");
    }

    static string Apply(string path,bool uninstall) {
        string bin=Binaries(path).TrimEnd('\\','/');
        string legacy=Path.Combine(bin,"foc_relay"), relay=Path.Combine(bin,"foc_relay_109");
        NoLink(Directory.GetParent(bin).FullName); NoLink(bin); NoLink(relay);
        VerifyGame(bin);
        Check(Process.GetProcessesByName("TFOC").Length==0 && Process.GetProcessesByName("FoCRelay").Length==0,
            "Закройте игру и FoCRelay, затем повторите.");
        if(!uninstall) {
            Check(!Exists(Path.Combine(bin,"steam_appid.txt")) && !Exists(Path.Combine(relay,"steam_appid.txt")),
                "В Binaries или foc_relay_109 найден сторонний steam_appid.txt. Файлы сохранены.");
            Check(relay.Length<220,"Слишком длинный путь для запуска мода. Выберите более короткий путь Steam.");
        }
        byte[][] data=Payload();
        string[] dest=Array.ConvertAll(Names,n=>Path.Combine(bin,n));
        var plan=new Plan();
        string[] before=Array.ConvertAll(dest,Digest);
        int version=0;
        bool managed=before[3]!=null;
        if(managed) {
            version=109;
            if(!Same(dest[3],data[3]))
                CheckManifest(dest[3],109,new[]{dest[0],dest[1],dest[2]},new[]{before[0],before[1],before[2]},true);
            else for(int i=0;i<3;i++)
                Check(before[i]==null || before[i]==Hash(data[i]),"Изменён файл "+Names[i]+". Перезапись отменена.");
        } else {
            Check(before[1]==null && before[2]==null,"В foc_relay_109 найдены файлы без описи. Сторонние файлы сохранены.");
            if(before[0]!=null) {
                NoLink(legacy);
                string marker=null;
                for(int v=102;v<=109;v++) {
                    string candidate=Path.Combine(legacy,v==102?"playtest-1.0.2.txt":"dev-1.0."+(v-100)+".txt");
                    if(!Exists(candidate)) continue;
                    Check(marker==null,"Найдено несколько описей предыдущей установки. Файлы сохранены.");
                    version=v; marker=candidate;
                }
                Check(marker!=null,"Неизвестный dinput8.dll. Файл другого мода сохранён.");
                string[] old={dest[0],Path.Combine(bin,LegacyName(1)),Path.Combine(bin,LegacyName(2))};
                if(version==102) old=new[]{old[0],old[1],old[2],Path.Combine(bin,LegacyId)};
                string[] hashes=Array.ConvertAll(old,Digest);
                CheckManifest(marker,version,old,hashes,false);
                // The old relay is intentionally inert. Its binaries, AppID,
                // manifests, configuration and logs stay at their original paths.
            }
        }
        Menus(plan,bin,uninstall,version);
        for(int i=0;i<dest.Length;i++)
            plan.Set(dest[i],before[i],uninstall?null:data[i],before[i]!=null && (!managed || before[i]!=Hash(data[i])));
        return plan.Commit(bin,relay);
    }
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
    void Run(bool uninstall) {
        string path=folder.Text;
        Enabled=false;
        status.ForeColor=Color.Black;
        status.Text=uninstall?"Проверяю резервные копии и восстанавливаю меню…":"Проверяю игру и обновляю меню CO-OP…";
        var worker=new System.ComponentModel.BackgroundWorker();
        worker.DoWork+=delegate(object sender,System.ComponentModel.DoWorkEventArgs e) { e.Result=Apply(path,uninstall); };
        worker.RunWorkerCompleted+=delegate(object sender,System.ComponentModel.RunWorkerCompletedEventArgs result) {
            worker.Dispose();
            Enabled=true;
            status.ForeColor=result.Error==null?Color.DarkGreen:Color.Firebrick;
            status.Text=result.Error!=null?result.Error.Message:
                (uninstall?"Мод отключён. Восстановлено оригинальное меню Steam.":"Мод установлен. Запустите игру из Steam и выберите CO-OP.")+
                (result.Result==null?"":"\r\nСохранены прежние файлы в Binaries\\"+Path.GetFileName((string)result.Result));
        };
        worker.RunWorkerAsync();
    }
    PlaytestSetup() {
        FormClosing+=delegate(object sender, FormClosingEventArgs e) { if (!Enabled) e.Cancel=true; };
        Text=TitleText; Font=new Font("Segoe UI",10); ClientSize=new Size(650,285);
        StartPosition=FormStartPosition.CenterScreen; FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false;
        var title=new Label {Text=TitleText,Font=new Font("Segoe UI",16,FontStyle.Bold)};
        title.SetBounds(18,12,610,38); Controls.Add(title);
        var msg=new Label {Text="Закройте игру и выберите её папку. Мод использует штатный вход Steam.\r\nСтарый foc_relay, настройки и журналы останутся на месте."};
        msg.SetBounds(20,58,615,52); Controls.Add(msg);
        folder.SetBounds(20,115,495,30); folder.Text=FindGame(); Controls.Add(folder);
        var browse=new Button {Text="Обзор…"}; browse.SetBounds(525,112,105,32); Controls.Add(browse);
        browse.Click+=delegate { using (var dlg=new FolderBrowserDialog()) {
            dlg.SelectedPath=folder.Text; dlg.ShowNewFolderButton=false;
            if(dlg.ShowDialog()==DialogResult.OK) folder.Text=dlg.SelectedPath;
        }};
        status.SetBounds(20,155,610,69); Controls.Add(status);
        install.Text="Установить / исправить"; install.SetBounds(410,230,220,36); install.Click+=delegate { Run(false); };
        remove.Text="Удалить мод"; remove.SetBounds(20,230,165,36); remove.Click+=delegate { Run(true); };
        Controls.Add(install); Controls.Add(remove);
    }
    [STAThread] static int Main(string[] args) {
        if (args.Length!=0) {
            if (args.Length!=2 || (args[0]!="--install" && args[0]!="--remove")) return 2;
            try { Apply(args[1],args[0]=="--remove"); return 0; } catch { return 1; }
        }
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new PlaytestSetup()); return 0;
    }
}
