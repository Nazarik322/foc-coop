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

[assembly: AssemblyVersion("1.0.3.0")]
[assembly: AssemblyProduct("FoC Co-op 1.0.3 Dev")]

sealed class PlaytestSetup : Form {
    const string TitleText = "FoC Co-op 1.0.3 • Dev";
    const string GameHash = "4ffb4d0a0cd9017bf7ddd5e4e8ba6e54b0b81cab76568710662a508e4252d8df";
    const string ApiHash = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da";
    static readonly string[] Names = { "dinput8.dll", @"foc_relay\FoCRelay.exe",
        @"foc_relay\steam_api.dll", @"foc_relay\dev-1.0.3.txt" };
    const string LegacyId = @"foc_relay\steam_appid.txt", LegacyMarker = @"foc_relay\playtest-1.0.2.txt";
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
        var manifest=new StringBuilder("FoC Co-op Dev 1.0.3\n");
        for(int i=0;i<3;i++) manifest.Append(Hash(files[i])).Append("  ").Append(Names[i]).Append('\n');
        files[3]=Encoding.ASCII.GetBytes(manifest.ToString());
        return files;
    }
    // Only migrate a complete, unmodified 1.0.2 installation. Never accept paths from disk.
    static byte[][] Legacy(string[] old) {
        var data=new byte[old.Length][];
        var manifest=new StringBuilder("FoC Co-op Playtest 1.0.2\n");
        for(int i=0;i<4;i++) {
            Check(File.Exists(old[i]) && new FileInfo(old[i]).Length<=16777216,"Неполная установка 1.0.2.");
            data[i]=File.ReadAllBytes(old[i]);
            manifest.Append(Hash(data[i])).Append("  ").Append(i==3?LegacyId:Names[i]).Append('\n');
        }
        data[4]=Encoding.ASCII.GetBytes(manifest.ToString());
        Check(Hash(data[2])==ApiHash && Encoding.ASCII.GetString(data[3])=="480" && Same(old[4],data[4]),
            "Файлы 1.0.2 изменены. Установка отменена.");
        return data;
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
    sealed class MenuMigration {
        static readonly string[] files={"UI_FrontEnd_m.xxx","UI_Lobby_m.xxx","UI_Lobby_ESC_m.xxx"};
        static readonly string[] stock={
            "1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2",
            "3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",
            "3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446"};
        static readonly string[] party={
            "3e19a89077565e6098d35694e85c057dcb5272f3a502a9d5502075c16266db72",
            "7cb38adf8fbd916c37ea0fe4a43a8b3f1e6c5bf328493a28db5bf571084ce40c",
            "ee9a731f010ffc2d320fef856d83da6a4bf6a18e3ae06d181e043e8bd472b7df"};
        readonly string[] active=new string[3], saved=new string[3], original=new string[3], temp=new string[3];
        readonly bool undo, enabled;
        int swapped;
        static string Digest(string path) {
            NoLink(path);
            using (var stream=File.OpenRead(path))
            using (var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        public MenuMigration(string bin,string stage,bool uninstall,bool owned) {
            undo=uninstall;
            string game=Directory.GetParent(Path.GetFullPath(bin).TrimEnd('\\','/')).FullName;
            string trans=Path.Combine(game,"TransGame"), cooked=Path.Combine(trans,"CookedPC");
            NoLink(trans); NoLink(cooked);
            int backups=0, clean=0, legacy=0;
            for(int i=0;i<3;i++) {
                active[i]=Path.Combine(cooked,files[i]);
                original[i]=active[i]+(i==0?".foc-preview02.original":".foc-ui061.original");
                saved[i]=active[i]+".foc-dev103.previous";
                temp[i]=Path.Combine(stage,"menu"+i);
                NoLink(saved[i]);
                if (File.Exists(saved[i]) || Directory.Exists(saved[i])) backups++;
            }
            if (undo && backups==0) return;
            if (!Directory.Exists(cooked) && backups==0) return;
            for(int i=0;i<3;i++) {
                string hash=Digest(active[i]);
                if (hash==stock[i]) clean++;
                if (hash==party[i]) legacy++;
            }
            if (backups!=0) {
                Check(owned && backups==3 && clean==3,"Изменены файлы меню или резервные копии Dev.");
                for(int i=0;i<3;i++) Check(Digest(saved[i])==party[i],"Повреждена копия меню 0.6.6.");
                enabled=undo;
            } else if (clean!=3) {
                Check(legacy==3,"Неизвестный набор файлов меню. Проверьте целостность игры в Steam.");
                for(int i=0;i<3;i++) Check(Digest(original[i])==stock[i],"Неверный оригинал "+files[i]);
                enabled=true;
            }
        }
        public void Run() {
            if (!enabled) return;
            for(int i=0;i<3;i++) {
                if (!undo) File.Copy(original[i],temp[i]);
                string src=undo?saved[i]:temp[i], backup=undo?temp[i]:saved[i];
                string before=undo?stock[i]:party[i], after=undo?party[i]:stock[i];
                Check(Digest(src)==after && Digest(active[i])==before && !File.Exists(backup),"Меню изменилось при установке.");
                File.Replace(src,active[i],backup);
                swapped++;
                Check(Digest(active[i])==after && Digest(backup)==before,"Ошибка проверки "+files[i]);
            }
        }
        public void Rollback() {
            while(swapped>0) {
                int i=--swapped;
                File.Replace(undo?temp[i]:saved[i],active[i],undo?saved[i]:null);
            }
        }
        public void Cleanup(bool committed) {
            if (undo && !committed) return;
            for(int i=0;i<3;i++) if (File.Exists(temp[i]) && Digest(temp[i])==stock[i]) File.Delete(temp[i]);
        }
    }
    static void Apply(string path,bool uninstall) {
        string bin=Binaries(path), relay=Path.Combine(bin,"foc_relay");
        NoLink(bin); NoLink(relay);
        if (!uninstall) VerifyGame(bin);
        Check(Process.GetProcessesByName("TFOC").Length==0 && Process.GetProcessesByName("FoCRelay").Length==0,
            "Закройте игру и FoCRelay, затем повторите.");
        var data=Payload();
        string[] dest=Array.ConvertAll(Names,n=>Path.Combine(bin,n));
        var old=new[]{dest[0],dest[1],dest[2],Path.Combine(bin,LegacyId),Path.Combine(bin,LegacyMarker)};
        foreach(string file in old) NoLink(file);
        NoLink(dest[3]);
        bool owned=Same(dest[3],data[3]);
        bool upgrade=!uninstall && !File.Exists(dest[3]) && File.Exists(old[4]);
        byte[][] previous=upgrade?Legacy(old):null;
        if (!uninstall) {
            string id=Path.Combine(bin,"steam_appid.txt");
            Check(!File.Exists(id) && !Directory.Exists(id),"Обнаружен steam_appid.txt в Binaries. Проверьте установку Steam.");
            Check(upgrade || (!File.Exists(old[3]) && !File.Exists(old[4]) && !Directory.Exists(old[3]) && !Directory.Exists(old[4])),
                "Сторонние файлы в foc_relay. Установка отменена.");
        }
        if (uninstall) Check(owned,"Установка этой сборки не найдена. Сторонние файлы сохранены.");
        for(int i=0;i<dest.Length;i++) {
            if (upgrade && i<3) continue;
            if (Directory.Exists(dest[i]) || (File.Exists(dest[i]) && (!owned || !Same(dest[i],data[i]))))
                throw new IOException("Файл другой сборки или мода: "+Names[i]+". Удалите прежний мод его установщиком.");
        }
        bool created=!Directory.Exists(relay), committed=false;
        string stage=Path.Combine(bin,"foc-setup-"+Guid.NewGuid().ToString("N"));
        var menu=new MenuMigration(bin,stage,uninstall,owned);
        var changed=new Stack<int>();
        int saved=0;
        Directory.CreateDirectory(stage);
        try {
            if (created) Directory.CreateDirectory(relay);
            if (upgrade) {
                for(int i=0;i<old.Length;i++) {
                    string backup=Path.Combine(stage,"old"+i);
                    File.Move(old[i],backup); saved++;
                    Check(Same(backup,previous[i]),"Файл изменился во время обновления.");
                }
            }
            for(int i=0;i<dest.Length;i++) {
                string tmp=Path.Combine(stage,i.ToString());
                if (uninstall) {
                    if (!File.Exists(dest[i])) continue;
                    File.Move(dest[i],tmp); changed.Push(i);
                    Check(Same(tmp,data[i]),"Файл изменился во время удаления.");
                } else if (!File.Exists(dest[i])) {
                    File.WriteAllBytes(tmp,data[i]);
                    File.Move(tmp,dest[i]); changed.Push(i);
                    Check(Same(dest[i],data[i]),"Ошибка проверки "+Names[i]);
                }
            }
            menu.Run();
            committed=true;
        } catch {
            try { menu.Rollback(); }
            finally {
                while(changed.Count>0) {
                    int i=changed.Pop();
                    if (uninstall) File.Move(Path.Combine(stage,i.ToString()),dest[i]);
                    else if (Same(dest[i],data[i])) File.Delete(dest[i]);
                }
                while(saved>0) {
                    int i=--saved;
                    File.Move(Path.Combine(stage,"old"+i),old[i]);
                }
                if (created && Directory.Exists(relay) && Directory.GetFileSystemEntries(relay).Length==0) Directory.Delete(relay);
            }
            throw;
        } finally {
            menu.Cleanup(committed);
            for(int i=0;i<dest.Length;i++) {
                string tmp=Path.Combine(stage,i.ToString());
                if (File.Exists(tmp) && (!uninstall || committed) && Same(tmp,data[i]))
                    File.Delete(tmp);
            }
            if (committed) for(int i=0;i<saved;i++) {
                string backup=Path.Combine(stage,"old"+i);
                if (Same(backup,previous[i])) File.Delete(backup);
            }
            if (Directory.GetFileSystemEntries(stage).Length==0) Directory.Delete(stage);
        }
        if (uninstall && Directory.GetFileSystemEntries(relay).Length==0) Directory.Delete(relay);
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
        try {
            Apply(folder.Text,uninstall);
            status.ForeColor=Color.DarkGreen;
            status.Text=uninstall?"Мод удалён. Логи и настройки сохранены.":"Готово. Запустите игру из библиотеки Steam и выберите «Кооператив / Co-op».";
        } catch (Exception e) { status.ForeColor=Color.Firebrick; status.Text=e.Message; }
    }
    PlaytestSetup() {
        Text=TitleText; Font=new Font("Segoe UI",10); ClientSize=new Size(650,285);
        StartPosition=FormStartPosition.CenterScreen; FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false;
        var title=new Label {Text=TitleText,Font=new Font("Segoe UI",16,FontStyle.Bold)};
        title.SetBounds(18,12,610,38); Controls.Add(title);
        var msg=new Label {Text="Тестовая сборка. У всех игроков должна быть одна версия.\r\nЗакройте игру и выберите папку Transformers Fall of Cybertron."};
        msg.SetBounds(20,58,615,52); Controls.Add(msg);
        folder.SetBounds(20,115,495,30); folder.Text=FindGame(); Controls.Add(folder);
        var browse=new Button {Text="Обзор…"}; browse.SetBounds(525,112,105,32); Controls.Add(browse);
        browse.Click+=delegate { using (var dlg=new FolderBrowserDialog()) {
            dlg.SelectedPath=folder.Text; dlg.ShowNewFolderButton=false;
            if(dlg.ShowDialog()==DialogResult.OK) folder.Text=dlg.SelectedPath;
        }};
        status.SetBounds(20,155,610,69); Controls.Add(status);
        install.Text="Установить"; install.SetBounds(465,230,165,36); install.Click+=delegate { Run(false); };
        remove.Text="Удалить мод"; remove.SetBounds(20,230,150,36); remove.Click+=delegate { Run(true); };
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
