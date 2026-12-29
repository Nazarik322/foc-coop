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

sealed class PlaytestSetup : Form {
    const string TitleText = BuildInfo.Product;
    const string GameHash = "4ffb4d0a0cd9017bf7ddd5e4e8ba6e54b0b81cab76568710662a508e4252d8df";
    const string ApiHash = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da";
    static readonly string[] Names = { "dinput8.dll", @"foc_coop\FoCRelay.exe",
        @"foc_coop\steam_api.dll", @"foc_coop\manifest.txt" };

    TextBox folder = new TextBox();
    Label status = new Label();
    Button install = new Button(), remove = new Button(), logs = new Button();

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
                    Check(Digest(c.path)==c.before,T("Файл изменился во время установки: ","File changed during installation — ")+c.path);
                    if (c.next==null) File.Move(c.path,c.backup);
                    else if (c.before==null) File.Move(c.temp,c.path);
                    else File.Replace(c.temp,c.path,c.backup);
                    c.done=true;
                    Check((c.before==null || Digest(c.backup)==c.before) &&
                        (c.next==null || Same(c.path,c.next)),T("Ошибка проверки: ","Verification failed for ")+c.path);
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
                            Check(Same(c.path,c.next),T("Файл изменён извне.","A file was modified externally."));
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

    static void Menus(Plan plan,string bin,bool uninstall,bool upgrading) {
        string trans=Path.Combine(Directory.GetParent(bin).FullName,"TransGame"), cooked=Path.Combine(trans,"CookedPC");
        NoLink(trans); NoLink(cooked);
        for(int i=0;i<files.Length;i++) {
            string active=Path.Combine(cooked,files[i]);
            string current=Digest(active);
            string saved=active+".foc-coop.previous";
            string savedHash=Digest(saved);
            Check(savedHash==null || savedHash==stock[i],T("Изменена резервная копия ","Backup modified for ")+files[i]+T(". Файлы сохранены.",". Files preserved."));
            string source=current==stock[i] ? active : savedHash==stock[i] ? saved : null;
            if(source==null && upgrading) {
                string prior=active+".foc-dev109.previous";
                if(Digest(prior)==stock[i]) source=prior;
            }
            Check(source!=null,T("Нет проверенного оригинала ","No verified original for ")+files[i]+T(". Проверьте целостность игры в Steam. Файлы не изменены.",". Verify the game files in Steam. No changes were made."));
            byte[] clean=File.ReadAllBytes(source);
            Check(Hash(clean)==stock[i],T("Оригинал меню изменился.","The original menu changed."));
            bool vanilla=current==stock[i];
            byte[] updated=(!uninstall || !vanilla) ? PartyPatch.Build(clean,i) : null;
            bool ours=!vanilla && current!=null && current==Hash(updated);
            if(!vanilla && !ours && current!=null) {
                Check(upgrading && new FileInfo(active).Length<=60000000 &&
                      PartyPatch.MatchesPrevious(File.ReadAllBytes(active),i),
                      T("Неизвестное меню ","Unrecognized menu ")+files[i]+T(". Файлы сохранены.",". Files preserved."));
            }
            plan.Set(saved,savedHash,uninstall ? null : clean,false);
            plan.Set(active,current,uninstall ? clean : updated,!vanilla && !ours);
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
        bool upgrading=!managed && before[0]!=null;
        if(managed) {
            Check(Same(dest[3],data[3]),T("Опись отличается от этой сборки. Файлы сохранены.","Manifest does not match this build. Files preserved."));
            for(int i=0;i<3;i++)
                Check(before[i]==null || before[i]==Hash(data[i]),T("Изменён файл ","Modified file ")+Names[i]+T(". Перезапись отменена.",". Overwrite cancelled."));
        } else {
            Check(before[1]==null && before[2]==null,T("В foc_coop найдены файлы без описи. Сторонние файлы сохранены.","Files in foc_coop have no manifest. They were left untouched."));
            if(upgrading) {
                Check(!uninstall,T("Удалите прежнюю сборку её менеджером или обновите её.","Use the previous manager to remove the mod, or upgrade it."));
                CheckPrevious(bin,before[0]);
            }
        }
        Menus(plan,bin,uninstall,upgrading);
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
        status.Tag=null;
        status.ForeColor=Ui.Text;
        status.Text=uninstall ? T("Проверяю резервные копии и восстанавливаю меню…","Verifying backups and restoring menus…") :
            T("Проверяю игру и обновляю меню кооператива…","Checking the game and updating the Co-op menu…");
        var worker=new System.ComponentModel.BackgroundWorker();
        worker.DoWork+=delegate(object sender,System.ComponentModel.DoWorkEventArgs e) { e.Result=Apply(path,uninstall); };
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
    PlaytestSetup(string initialFolder) {
        FormClosing+=delegate(object sender, FormClosingEventArgs e) { if (!Enabled) e.Cancel=true; };
        Ui.Window(this,"FoC Co-op",680,348);
        Ui.Caption(this,T("Совместная кампания  /  1–4 игрока  /  Steam 12831",
                          "Co-op campaign  /  1–4 players  /  Steam 12831"),26,62,628,26);
        var label=Ui.Caption(this,T("Папка игры","Game folder"),26,100,620,24);
        label.ForeColor=Ui.Text;
        folder.SetBounds(26,136,502,30);
        folder.Text=initialFolder;
        folder.BackColor=BackColor;
        folder.ForeColor=Ui.Text;
        folder.Font=new Font("Segoe UI",11);
        Controls.Add(folder);
        var browse=new Button();
        Ui.Action(this,browse,T("Обзор…","Browse…"),540,129,114);
        browse.Click+=delegate { using (var dlg=new FolderBrowserDialog()) {
            dlg.SelectedPath=folder.Text; dlg.ShowNewFolderButton=false;
            if(dlg.ShowDialog()==DialogResult.OK) folder.Text=dlg.SelectedPath;
        }};
        status.SetBounds(26,183,628,84);
        status.UseMnemonic=false;
        status.ForeColor=Ui.Hint;
        status.Text=T("Закройте игру перед установкой. Исходное меню сохранится в резервной копии.\r\nДиагностика сохраняет журналы на этом ПК.",
                      "Close the game before installing. The original menus will be backed up.\r\nDiagnostics saves logs on this PC.");
        Controls.Add(status);
        Ui.Action(this,install,T("Установить / исправить","Install / repair"),391,291,263,true);
        Ui.Action(this,remove,T("Удалить мод","Remove mod"),26,291,155);
        Ui.Action(this,logs,T("Диагностика","Diagnostics"),194,291,170);
        install.Click+=delegate {Run(false);};
        remove.Click+=delegate {Run(true);};
        logs.Click+=delegate {
            try {
                string bin=Binaries(folder.Text);
                if(!File.Exists(Path.Combine(bin,"TFOC.exe"))) throw new IOException(T("Выберите папку игры или Binaries.","Select the game directory or Binaries."));
                using(var dialog=new FoCLogs(bin,Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory)))
                    dialog.ShowDialog(this);
            } catch(Exception error) {status.ForeColor=Ui.Error;status.Text=error.Message;}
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
