using System;
using static Ui;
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

sealed class PlaytestSetup : Ui.Dialog {
    const string TitleText = BuildInfo.Product;
    const string GameHash = "4ffb4d0a0cd9017bf7ddd5e4e8ba6e54b0b81cab76568710662a508e4252d8df";
    const string ApiHash = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da";
    // Keep an exact set per manager. Matching a version string or mixing
    // recognized files from different builds does not establish ownership.
    sealed class PreviousBuild {
        public readonly string Version,Manifest,Front;
        public readonly string[] Payload;
        public PreviousBuild(string version,string manifest,string front,string proxy,string relay){
            Version=version;Manifest=manifest;Front=front;
            Payload=new[]{proxy,relay,ApiHash};
        }
    }
    static readonly PreviousBuild[] PreviousBuilds = {
        new PreviousBuild("1.1.1",
            "fc14421fdbcccbb103b501578cf6671d79d8e07e728a77b0ebbe62ab993467c6",
            "6ced4c5ad6d4f945b137fd48cda2c3854dbf6be998acc115e99c728e97d31990",
            "e86a88e5d79a5c6f69f8d28cc82edc2ae0b834748bedb6ccae98695eea6d47e0",
            "6389a04d1cd23e5b3d3449243c211e659edcb89157deb87fc00fc2f6b5ea3ded"),
        new PreviousBuild("1.1.0",
            "657eb6757687d51ecbfc60f7706d04dc25cf8dbc4db66330a11fda42a8be9f9c",
            "880170f37719812fa5215df3c0aeab41fc667e0591a7de22b9fdedc302f375ea",
            "1a6e55a6b109dd07e0c00bf01a551f25846129b8c726f28b133eb01da1f1edeb",
            "300a1256a812bc57aaf12a7ab4b5269bb59ba64ac8c4fed85380a8ca016231b1")
    };
    static readonly string[] Names = { "dinput8.dll", @"foc_coop\FoCRelay.exe",
        @"foc_coop\steam_api.dll", @"foc_coop\manifest.txt" };

    TextBox folder = new TextBox();
    Label status = new Ui.Notice();
    Button install = new Ui.CommandButton(), remove = new Ui.CommandButton(),
           browse = new Ui.CommandButton(), logs = new Ui.CommandButton();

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
        Check(Hash(files[2])==ApiHash,T("Неверная библиотека Steam.","Invalid Steam library."));
        var manifest=new StringBuilder(TitleText+"\n");
        for(int i=0;i<3;i++) manifest.Append(Hash(files[i])).Append("  ").Append(Names[i]).Append('\n');
        files[3]=Encoding.ASCII.GetBytes(manifest.ToString());
        return files;
    }
    static string Binaries(string path) {
        path=path.Trim().Trim('"');
        Check(path.Length!=0,T("Выберите папку игры.","Select the game directory."));
        string full=Path.GetFullPath(path);
        return File.Exists(Path.Combine(full,"TFOC.exe")) ? full : Path.Combine(full,"Binaries");
    }
    static void NoLink(string path) {
        if (File.Exists(path) || Directory.Exists(path))
            Check((File.GetAttributes(path)&FileAttributes.ReparsePoint)==0,T("Ссылка вместо файла или папки: ","Expected a regular file or directory at ")+path);
    }
    static void VerifyGame(string bin) {
        string exe=Path.Combine(bin,"TFOC.exe");
        Check(File.Exists(exe),T("Не найден Binaries\\TFOC.exe. Выберите папку игры или Binaries.","Binaries\\TFOC.exe was not found. Select the game folder or Binaries."));
        NoLink(exe);
        using (var stream=File.OpenRead(exe))
        using (var reader=new BinaryReader(stream)) {
            Check(stream.Length>=1024+16121344 && reader.ReadUInt16()==0x5a4d,T("Неверный TFOC.exe.","Invalid TFOC.exe."));
            stream.Position=60; stream.Position=reader.ReadUInt32();
            Check(reader.ReadUInt32()==0x4550 && reader.ReadUInt16()==0x14c,T("Требуется TFOC.exe для x86.","An x86 build of TFOC.exe is required."));
            stream.Position=1024;
            Check(Hash(reader.ReadBytes(16121344))==GameHash,T("Неподдерживаемая версия TFOC.exe. Требуется Steam 12831.","This game version is unsupported. Steam build 12831 is required."));
        }
    }
    static bool Same(string path,byte[] data) {
        return File.Exists(path) && new FileInfo(path).Length==data.Length && Hash(File.ReadAllBytes(path))==Hash(data);
    }
    // Only the pinned Steam 12831 originals can supply the menu.
        static readonly string[] files={"UI_FrontEnd_m.xxx","UI_Lobby_m.xxx","UI_Lobby_ESC_m.xxx"};
        static readonly string[] stock={
            "1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2",
            "3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",
            "3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446"};
    static bool Exists(string path) {
        NoLink(path);
        Check(!Directory.Exists(path),T("Ожидался файл: ","Expected a file at ")+path);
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
        public string path, before, after, source, backup, temp;
        public byte[] next;
        public bool keep, done;
    }
    sealed class Plan {
        readonly List<Change> changes=new List<Change>();
        public void Set(string file,string expected,byte[] next,bool keep) {
            string after=next==null?null:Hash(next);
            if (expected==after) return;
            changes.Add(new Change {path=file,before=expected,after=after,next=next,keep=keep});
        }
        public void CopyStock(string file,string expected,string source,string hash) {
            if (expected==hash) return;
            changes.Add(new Change {path=file,before=expected,after=hash,source=source});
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
                    if (c.after!=null) {
                        c.temp=Path.Combine(stage,n+".new");
                        using (FileStream f=File.Open(c.temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                            if(c.source==null) f.Write(c.next,0,c.next.Length);
                            else {
                                NoLink(c.source);
                                using (var original=File.OpenRead(c.source)) original.CopyTo(f);
                            }
                        }
                        if(c.source!=null) Check(Digest(c.temp)==c.after,T("Оригинал меню изменился.","The original menu changed."));
                    }
                }
                foreach(Change c in changes) {
                    Check(Digest(c.path)==c.before,T("Файл изменился во время установки: ","File changed during installation — ")+c.path);
                    if (c.after==null) File.Move(c.path,c.backup);
                    else if (c.before==null) File.Move(c.temp,c.path);
                    else File.Replace(c.temp,c.path,c.backup);
                    c.done=true;
                    Check((c.before==null || Digest(c.backup)==c.before) &&
                        Digest(c.path)==c.after,T("Ошибка проверки: ","Verification failed for ")+c.path);
                }
                success=true;
            } catch (Exception error) {
                bool failed=false;
                for(int i=changes.Count-1;i>=0;i--) {
                    Change c=changes[i];
                    if(!c.done) continue;
                    try {
                        if(c.after==null) File.Move(c.backup,c.path);
                        else {
                            Check(Digest(c.path)==c.after,T("Файл изменён извне.","A file was modified externally."));
                            if(c.before==null) File.Move(c.path,c.temp);
                            else File.Replace(c.backup,c.path,c.temp);
                        }
                        if(Digest(c.path)!=c.before) failed=true;
                    } catch { failed=true; }
                }
                if(failed) throw new IOException(T("Откат неполный. Сохраните копии: ","Rollback incomplete. Keep the backups in ")+stage,error);
                if(error is IOException) throw new IOException(T("Изменения отменены. Закройте игру и программы, использующие файлы мода. ","Changes reverted. Close the game and any programs using the mod. ")+error.Message,error);
                throw;
            } finally {
                // Cleanup must never undo a successful transaction or hide a
                // rollback error. Only discard verified, reproducible bytes.
                foreach(Change c in changes) try {
                    if(c.temp!=null && Digest(c.temp)==c.after) File.Delete(c.temp);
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

    // Cache only the digest of the front menu generated from verified stock
    // by this process. Always hash live files, including both lobby menus.
    static string builtFront;
    static void Menus(Plan plan,string bin,bool uninstall,bool upgrading109,PreviousBuild previous) {
        string trans=Path.Combine(Directory.GetParent(bin).FullName,"TransGame"), cooked=Path.Combine(trans,"CookedPC");
        NoLink(trans); NoLink(cooked);
        for(int i=0;i<files.Length;i++) {
            string active=Path.Combine(cooked,files[i]);
            string current=Digest(active);
            string saved=active+".foc-coop.previous";
            string savedHash=Digest(saved);
            Check(savedHash==null || savedHash==stock[i],T("Изменена резервная копия ","Backup modified for ")+files[i]+T(". Файлы сохранены.",". Files preserved."));
            if(previous!=null)
                Check(savedHash==stock[i] && current==(i==0?previous.Front:stock[i]),
                    T("Не удалось подтвердить меню и копию версии ","Could not verify the menu and backup for ")+
                    previous.Version+T(". Файлы сохранены.",". Files preserved."));
            string source=current==stock[i] ? active : savedHash==stock[i] ? saved : null;
            if(source==null && upgrading109) {
                string prior=active+".foc-dev109.previous";
                if(Digest(prior)==stock[i]) source=prior;
            }
            Check(source!=null,T("Нет проверенного оригинала ","No verified original for ")+files[i]+T(". Проверьте целостность игры в Steam. Файлы не изменены.",". Verify the game files in Steam. No changes were made."));
            bool vanilla=current==stock[i];
            if(uninstall) plan.Set(saved,savedHash,null,false);
            else plan.CopyStock(saved,savedHash,source,stock[i]);
            // Both native lobby menus stay stock. Stream their backups
            // directly to staging instead of allocating whole package arrays.
            if(i!=0) {
                Check(vanilla || current==null,T("Неизвестное меню ","Unrecognized menu ")+files[i]);
                plan.CopyStock(active,current,source,stock[i]);
                continue;
            }
            if(uninstall && vanilla) continue;
            bool ours=current!=null && current==builtFront;
            byte[] updated=null;
            if(!ours && !(uninstall && previous!=null)) {
                updated=PartyPatch.Build(File.ReadAllBytes(source),i);
                builtFront=Hash(updated);
                ours=current==builtFront;
            }
            if(!vanilla && !ours && current!=null) {
                Check(previous!=null || (upgrading109 && new FileInfo(active).Length<=60000000 &&
                      PartyPatch.MatchesPrevious(File.ReadAllBytes(active),i)),
                      T("Неизвестное меню ","Unrecognized menu ")+files[i]+T(". Файлы сохранены.",". Files preserved."));
            }
            if(uninstall) plan.CopyStock(active,current,source,stock[i]);
            else if(!ours) plan.Set(active,current,updated,!vanilla);
        }
    }

    // Only accept a complete 1.0.9 installation. Older or modified files
    // are never used as payloads. Leave its logs and relay in place.
    static void CheckPrevious(string bin,string proxyHash) {
        string found=null;
        foreach(string name in new[]{"foc_relay_109","foc_relay"}) {
            string old=Path.Combine(bin,name);
            NoLink(old);
            string marker=Path.Combine(old,"dev-1.0.9.txt");
            if(!Exists(marker)) continue;
            string relayHash=Digest(Path.Combine(old,"FoCRelay.exe"));
            string apiHash=Digest(Path.Combine(old,"steam_api.dll"));
            if(relayHash==null || apiHash!=ApiHash) continue;
            string expected="FoC Co-op Dev 1.0.9\n"+proxyHash+"  dinput8.dll\n"+
                relayHash+"  "+name+"\\FoCRelay.exe\n"+apiHash+"  "+name+"\\steam_api.dll\n";
            if(!Same(marker,Encoding.ASCII.GetBytes(expected))) continue;
            Check(found==null,T("Найдено несколько подходящих установок. Файлы сохранены.","Multiple matching installations found. Files preserved."));
            found=marker;
        }
        Check(found!=null,T("Неизвестный dinput8.dll или изменена прежняя установка. Файлы сохранены.","Unknown dinput8.dll or modified installation. Files preserved."));
    }

    static string Apply(string path,bool uninstall) {
        string bin=Binaries(path).TrimEnd('\\','/');
        string relay=Path.Combine(bin,"foc_coop");
        NoLink(Directory.GetParent(bin).FullName); NoLink(bin); NoLink(relay);
        VerifyGame(bin);
        Check(Process.GetProcessesByName("TFOC").Length==0 && Process.GetProcessesByName("FoCRelay").Length==0,
            T("Закройте игру и FoCRelay, затем повторите.","Close the game and FoCRelay and try again."));
        if(!uninstall) {
            Check(!Exists(Path.Combine(bin,"steam_appid.txt")) && !Exists(Path.Combine(relay,"steam_appid.txt")),
                T("В Binaries или foc_coop найден сторонний steam_appid.txt. Файлы сохранены.","Unexpected steam_appid.txt in Binaries or foc_coop. Files preserved."));
            Check(relay.Length<220,T("Слишком длинный путь для запуска мода. Выберите более короткий путь Steam.","The game path is too long. Select a shorter Steam path."));
        }
        byte[][] data=Payload();
        string[] dest=Array.ConvertAll(Names,n=>Path.Combine(bin,n));
        var plan=new Plan();
        string[] before=Array.ConvertAll(dest,Digest);
        bool managed=before[3]!=null;
        bool upgrading109=!managed && before[0]!=null;
        PreviousBuild previous=null;
        if(managed) {
            if(before[3]!=Hash(data[3])) {
                previous=Array.Find(PreviousBuilds,build=>build.Manifest==before[3]);
                Check(previous!=null,T("Опись отличается от этой сборки. Файлы сохранены.","Manifest does not match this build. Files preserved."));
            }
            for(int i=0;i<3;i++)
                Check(previous!=null ? before[i]==previous.Payload[i] : before[i]==null || before[i]==Hash(data[i]),
                    T("Файл изменён или отсутствует — ","Modified or missing file — ")+Names[i]+T(". Перезапись отменена.",". Overwrite cancelled."));
        } else {
            Check(before[1]==null && before[2]==null,T("В foc_coop найдены файлы без описи. Сторонние файлы сохранены.","Files in foc_coop have no manifest. They were left untouched."));
            if(upgrading109) {
                Check(!uninstall,T("Удалите прежнюю сборку её менеджером или обновите её.","Use the previous manager to remove the mod, or upgrade it."));
                CheckPrevious(bin,before[0]);
            }
        }
        Menus(plan,bin,uninstall,upgrading109,previous);
        for(int i=0;i<dest.Length;i++)
            plan.Set(dest[i],before[i],uninstall?null:data[i],!uninstall && (upgrading109 || previous!=null));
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
        status.Tag=null;
        status.ForeColor=Ui.Text;
        status.Text=uninstall ? T("Проверяю резервные копии и восстанавливаю меню…","Verifying backups and restoring menus…") :
            T("Проверяю игру и обновляю меню кооператива…","Checking the game and updating the Co-op menu…");
        var language=System.Globalization.CultureInfo.CurrentUICulture;
        var worker=new System.ComponentModel.BackgroundWorker();
        worker.DoWork+=delegate(object sender,System.ComponentModel.DoWorkEventArgs e) {
            e.Result=Ui.Localized(language,()=>Apply(path,uninstall));
        };
        worker.RunWorkerCompleted+=delegate(object sender,System.ComponentModel.RunWorkerCompletedEventArgs result) {
            worker.Dispose();
            Enabled=true;
            status.Tag=result.Error==null;
            status.ForeColor=result.Error==null ? Ui.Success : Ui.Error;
            status.Text=result.Error!=null ? result.Error.Message :
                (uninstall ? T("Мод удалён. Исходное меню Steam восстановлено.","Mod removed. Original Steam menus restored.") :
                 T("Мод установлен. Запустите игру из Steam и выберите «Кооператив».","Mod installed. Launch from Steam and select Co-op."))+
                (result.Result==null ? "" : T("\r\nКопии прежних файлов в Binaries\\","\r\nPrevious files saved in Binaries\\")+Path.GetFileName((string)result.Result));
        };
        worker.RunWorkerAsync();
    }
    void RefreshFolder() {
        bool selected=!String.IsNullOrWhiteSpace(folder.Text.Trim().Trim('"'));
        install.Enabled=logs.Enabled=remove.Enabled=selected;
        status.Tag=null;
        status.ForeColor=Ui.Hint;
        status.Text=selected ?
            T("Перед установкой закройте игру. Менеджер сохранит копию меню.\r\nВ разделе «Диагностика» можно собрать журналы в ZIP.",
              "Close the game before installing. The original menus will be backed up.\r\nUse Diagnostics to save game logs as a ZIP file.") :
            T("Выберите папку игры или Binaries через «Обзор» (Ctrl+O).\r\nМожно также вставить путь в поле выше.",
              "Choose the game folder or Binaries using Browse (Ctrl+O).\r\nYou can also paste the path into the field above.");
    }
    protected override bool ProcessCmdKey(ref Message msg,Keys keys) {
        if(keys==(Keys.Control|Keys.O)) {browse.PerformClick();return true;}
        if(keys==(Keys.Control|Keys.D)) {logs.PerformClick();return true;}
        return base.ProcessCmdKey(ref msg,keys);
    }
    PlaytestSetup(string initialFolder) {
        FormClosing+=delegate(object sender, FormClosingEventArgs e) { if (!Enabled) e.Cancel=true; };
        Ui.Window(this,"FoC Co-op",T("Совместная кампания   /   1–4 игрока   /   Steam 12831",
                                    "Co-op campaign   /   1–4 players   /   Steam 12831"),680,350);
        var label=Ui.Caption(this,T("Папка игры","Game folder"),23,104,628,24);
        label.Font=new Font(Font,FontStyle.Bold);
        label.ForeColor=Ui.Text;
        Ui.PathField(this,folder,label.Text,26,136,498);
        folder.Text=initialFolder;
        Ui.Action(this,browse,T("Обзор…","Browse…"),1,536,136,118);
        browse.AccessibleDescription=T("Выбрать папку игры (Ctrl+O)","Choose the game folder (Ctrl+O)");
        browse.Click+=delegate { using (var dlg=new FolderBrowserDialog()) {
            dlg.Description=label.Text;
            dlg.SelectedPath=folder.Text.Trim().Trim('"'); dlg.ShowNewFolderButton=false;
            if(dlg.ShowDialog(this)==DialogResult.OK) folder.Text=dlg.SelectedPath;
        }};
        status.SetBounds(26,198,628,68);
        status.TabIndex=5;
        Controls.Add(status);
        Ui.Action(this,install,T("Установить / исправить","Install / repair"),2,391,284,263,true);
        Ui.Action(this,remove,T("Удалить мод","Remove mod"),4,26,284,155);
        Ui.Action(this,logs,T("Диагностика","Diagnostics"),3,193,284,170);
        logs.AccessibleDescription=T("Собрать журналы игры (Ctrl+D)","Collect game logs (Ctrl+D)");
        folder.TextChanged+=delegate{RefreshFolder();};
        RefreshFolder();
        install.Click+=delegate {Run(false);};
        remove.Click+=delegate {Run(true);};
        logs.Click+=delegate {
            try {
                string bin=Binaries(folder.Text);
                if(!File.Exists(Path.Combine(bin,"TFOC.exe"))) throw new IOException(T("Выберите папку игры или Binaries.","Select the game directory or Binaries."));
                using(var dialog=new FoCLogs(bin,Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory)))
                    dialog.ShowDialog(this);
            } catch(Exception error) {status.Tag=false;status.ForeColor=Ui.Error;status.Text=error.Message;}
        };
        ResumeLayout(true);
    }
    [STAThread] static int Main(string[] args) {
        if(args.Length>0 && (args[0]=="--self-test" || args[0]=="--export")) return FoCLogs.Command(args);
        if (args.Length!=0) {
            if (args.Length!=2 || (args[0]!="--install" && args[0]!="--remove")) return 2;
            try { Apply(args[1],args[0]=="--remove"); return 0; } catch { return 1; }
        }
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new PlaytestSetup(FindGame())); return 0;
    }
}
