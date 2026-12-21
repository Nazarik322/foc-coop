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

[assembly: AssemblyVersion("1.0.2.0")]
[assembly: AssemblyProduct("FoC Co-op 1.0.2 Playtest")]

sealed class PlaytestSetup : Form {
    const string TitleText = "FoC Co-op 1.0.2 • Playtest";
    const string GameHash = "4ffb4d0a0cd9017bf7ddd5e4e8ba6e54b0b81cab76568710662a508e4252d8df";
    const string ApiHash = "fdafb7c65ec7d4182b42bf92cc8671c68e4dc547cc6e613899d2618a47eb65da";
    static readonly string[] Names = { "dinput8.dll", @"foc_relay\FoCRelay.exe",
        @"foc_relay\steam_api.dll", @"foc_relay\steam_appid.txt", @"foc_relay\playtest-1.0.2.txt" };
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
        files[3]=Encoding.ASCII.GetBytes("480");
        var manifest=new StringBuilder("FoC Co-op Playtest 1.0.2\n");
        for(int i=0;i<4;i++) manifest.Append(Hash(files[i])).Append("  ").Append(Names[i]).Append('\n');
        files[4]=Encoding.ASCII.GetBytes(manifest.ToString());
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
    static void Apply(string path,bool uninstall) {
        string bin=Binaries(path), relay=Path.Combine(bin,"foc_relay");
        NoLink(bin); NoLink(relay);
        if (!uninstall) VerifyGame(bin);
        Check(Process.GetProcessesByName("TFOC").Length==0 && Process.GetProcessesByName("FoCRelay").Length==0,
            "Закройте игру и FoCRelay, затем повторите.");
        var data=Payload();
        string[] dest=Array.ConvertAll(Names,n=>Path.Combine(bin,n));
        bool owned=Same(dest[4],data[4]);
        if (uninstall) Check(owned,"Установка этой сборки не найдена. Сторонние файлы сохранены.");
        for(int i=0;i<dest.Length;i++) {
            NoLink(dest[i]);
            if (Directory.Exists(dest[i]) || (File.Exists(dest[i]) && (!owned || !Same(dest[i],data[i]))))
                throw new IOException("Файл другой сборки или мода: "+Names[i]+". Удалите прежний мод его установщиком.");
        }
        bool created=!Directory.Exists(relay), committed=false;
        string stage=Path.Combine(bin,"foc-setup-"+Guid.NewGuid().ToString("N"));
        var changed=new Stack<int>();
        Directory.CreateDirectory(stage);
        try {
            if (created) Directory.CreateDirectory(relay);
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
            committed=true;
        } catch {
            while(changed.Count>0) {
                int i=changed.Pop();
                if (uninstall) File.Move(Path.Combine(stage,i.ToString()),dest[i]);
                else if (Same(dest[i],data[i])) File.Delete(dest[i]);
            }
            if (created && Directory.Exists(relay) && Directory.GetFileSystemEntries(relay).Length==0) Directory.Delete(relay);
            throw;
        } finally {
            for(int i=0;i<dest.Length;i++) {
                string tmp=Path.Combine(stage,i.ToString());
                if (File.Exists(tmp) && (!uninstall || committed) && Same(tmp,data[i]))
                    File.Delete(tmp);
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
            status.Text=uninstall?"Мод удалён. Логи и настройки сохранены.":"Готово. В главном меню нажмите CO-OP / STEAM слева внизу. Сначала гость выбирает «Получить приглашение Steam», затем ведущий приглашает его.";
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
