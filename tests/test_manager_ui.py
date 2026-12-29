"""Check both managed dialogs without looking up an installed game."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import VERSION, vcvars

DRIVER = r"""
using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

class DialogCheck {
    static readonly BindingFlags Private = BindingFlags.Instance | BindingFlags.NonPublic;
    static void WaitForExport(Button button) {
        var timer=System.Diagnostics.Stopwatch.StartNew();
        while(!button.Enabled && timer.ElapsedMilliseconds<8000) {
            Application.DoEvents();
            Thread.Sleep(10);
        }
        if(!button.Enabled)throw new Exception("Export worker did not finish");
    }
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var asm=Assembly.LoadFrom(args[0]);
        foreach(string lang in new[]{"ru-RU","en-US"}) {
            Thread.CurrentThread.CurrentUICulture=CultureInfo.GetCultureInfo(lang);
            bool ru=lang.StartsWith("ru");
            foreach(string kind in new[]{"PlaytestSetup","FoCLogs"}) {
                var type=asm.GetType(kind,true);
                string folder=Directory.CreateDirectory(lang).FullName;
                object[] ctor=kind=="FoCLogs" ? new object[]{folder,folder} : new object[]{"Games\\Fall of Cybertron"};
                using(var window=(Form)Activator.CreateInstance(type,Private,null,ctor,null)) {
                    // Render without showing the form or starting a game watcher.
                    if(kind=="FoCLogs") ((System.Windows.Forms.Timer)type.GetField("timer",Private).GetValue(window)).Stop();
                    var handle=window.Handle;
                    window.PerformLayout();
                    int buttons=0,labels=0;
                    bool localized=false;
                    foreach(Control field in window.Controls) {
                        var child=field.Handle;
                        if(!window.ClientRectangle.Contains(field.Bounds))
                            throw new Exception("Bounds: "+field.Text);
                        foreach(Control other in window.Controls)
                            if(field!=other && field.Bounds.IntersectsWith(other.Bounds))
                                throw new Exception("Overlap: "+field.Text+" / "+other.Text);
                        if(field is Label && field.Text==args[1])++labels;
                        if(field is Button) {
                            ++buttons;
                            Size text=TextRenderer.MeasureText(field.Text,field.Font);
                            if(text.Width+8>field.Width || text.Height+4>field.Height)
                                throw new Exception("Clipped control: "+field.Text);
                            string expected=kind=="FoCLogs" ? (ru?"Сохранить последнюю игру":"Save last game") :
                                (ru?"Установить / исправить":"Install / repair");
                            if(field.Text==expected)localized=true;
                        }
                    }
                    if(labels!=1 || !localized || buttons!=(kind=="FoCLogs"?1:4))throw new Exception(kind);
                    if(args.Length>2) {
                        using(var image=new Bitmap(window.Width,window.Height)) {
                            window.DrawToBitmap(image,new Rectangle(0,0,image.Width,image.Height));
                            image.Save(Path.Combine(args[2],kind+"-"+lang+".png"),System.Drawing.Imaging.ImageFormat.Png);
                        }
                    }
                    if(kind=="FoCLogs") {
                        var finish=type.GetMethod("Finish",Private);
                        var timer=(System.Windows.Forms.Timer)type.GetField("timer",Private).GetValue(window);
                        var save=(Button)type.GetField("save",Private).GetValue(window);
                        finish.Invoke(window,new object[]{"test"});
                        WaitForExport(save);
                        if(!timer.Enabled || !save.Enabled)throw new Exception("Retry disabled after missing game log");
                        File.WriteAllText(Path.Combine(folder,"foc_coop.log"),"[ 1 ms t1] partyui: build "+args[1]+"\n");
                        finish.Invoke(window,new object[]{"test"});
                        if(save.Enabled || timer.Enabled)throw new Exception("Capture active during background export");
                        finish.Invoke(window,new object[]{"duplicate"});
                        WaitForExport(save);
                        if(timer.Enabled || !save.Enabled || save.Text!=(ru?"Показать архив":"Show archive") ||
                           Directory.GetFiles(folder,"*.zip").Length!=1)throw new Exception("Show archive failed");
                    }
                }
            }
        }
    }
}
"""


def test(manager, preview=None):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root/"dialogs.cs").write_text(DRIVER, encoding="utf-8")
        csc = vcvars().parents[3] / "MSBuild/Current/Bin/Roslyn/csc.exe"
        subprocess.run([csc, "/nologo", "/platform:x86", "/codepage:65001",
                        "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", "dialogs.cs"],
                       cwd=root, check=True, timeout=60)
        args = [root/"dialogs.exe", Path(manager).resolve(), VERSION]
        if preview:
            target = Path(preview).resolve()
            target.mkdir(parents=True, exist_ok=True)
            args.append(target)
        subprocess.run(args, cwd=root, check=True, timeout=30)
    print("PASS: RU/EN manager and diagnostics, version, labels, button fit and bounds")


if __name__ == "__main__":
    test(*sys.argv[1:])
