"""Check both managed dialogs without looking up an installed game."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import VERSION, vcvars

DRIVER = r"""
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

class DialogCheck {
    static readonly BindingFlags Private = BindingFlags.Instance | BindingFlags.NonPublic;
    static void WaitForWorker(Control control) {
        var timer=System.Diagnostics.Stopwatch.StartNew();
        while(!control.Enabled && timer.ElapsedMilliseconds<8000) {
            Application.DoEvents();
            Thread.Sleep(10);
        }
        if(!control.Enabled)throw new Exception("Background worker did not finish");
    }
    static T Field<T>(Form window,string name) {
        return (T)window.GetType().GetField(name,Private).GetValue(window);
    }
    static void CheckClose(Form window,bool blocked) {
        var result=window.GetType().GetMethod("ProcessDialogKey",Private).Invoke(window,new object[]{Keys.Escape});
        if(!true.Equals(result) || window.IsDisposed==blocked)throw new Exception("Escape / write protection");
    }
    static double Luminance(Color color) {
        Func<double,double> linear=c=>c<=0.04045 ? c/12.92 : Math.Pow((c+0.055)/1.055,2.4);
        return .2126*linear(color.R/255d)+.7152*linear(color.G/255d)+.0722*linear(color.B/255d);
    }
    static void CheckBounds(Control parent) {
        var handle=parent.Handle;
        foreach(Control field in parent.Controls) {
            CheckBounds(field);
            if(!parent.ClientRectangle.Contains(field.Bounds))
                throw new Exception("Bounds: "+field.GetType()+" "+field.Bounds+" in "+parent.ClientSize);
            foreach(Control other in parent.Controls)
                if(field!=other && field.Bounds.IntersectsWith(other.Bounds))
                    throw new Exception("Overlap: "+field.Text+" / "+other.Text);
            if(field.Text.Length==0)continue;
            if(field is Button || (field is Label && field.AccessibleRole!=AccessibleRole.StatusBar)) {
                Size text=TextRenderer.MeasureText(field.Text,field.Font);
                if(text.Width+(field is Button ? 8 : 0)>field.Width || text.Height+2>field.Height)
                    throw new Exception("Clipped control: "+field.Text);
                if(!field.Enabled && !SystemInformation.HighContrast)CheckDisabledText(field);
            }
            if(!SystemInformation.HighContrast && field.Enabled) {
                double a=Luminance(field.ForeColor), b=Luminance(field.BackColor);
                if((Math.Max(a,b)+.05)/(Math.Min(a,b)+.05)<4.5)
                    throw new Exception("Low text contrast: "+field.Text);
            }
        }
    }
    static void CheckDisabledText(Control field) {
        using(var image=new Bitmap(field.Width,field.Height)) {
            field.DrawToBitmap(image,field.ClientRectangle);
            // Text inside the border should remain visible while writing.
            for(int y=4;y<image.Height-4;y++)
                for(int x=4;x<image.Width-4;x++)
                    if(Luminance(image.GetPixel(x,y))>.25)return;
        }
        throw new Exception("Unreadable busy state: "+field.Text);
    }
    static void Capture(Form window,string directory,string name) {
        window.PerformLayout();
        CheckBounds(window);
        if(directory==null)return;
        using(var image=new Bitmap(window.Width,window.Height)) {
            window.DrawToBitmap(image,new Rectangle(0,0,image.Width,image.Height));
            image.Save(Path.Combine(directory,name+".png"),System.Drawing.Imaging.ImageFormat.Png);
        }
    }
    static void ScaleFonts(Control node,float factor,List<Font> fonts) {
        // Children first so inherited fonts are scaled only once.
        foreach(Control child in node.Controls)ScaleFonts(child,factor,fonts);
        var prior=node.Font;
        var scaled=new Font(prior.FontFamily,prior.SizeInPoints*factor,prior.Style);
        node.Font=scaled;
        fonts.Add(scaled);
    }
    static void CheckScreen(Form window,int percent,int width) {
        var area=Screen.FromControl(window).WorkingArea;
        if(width!=0) {
            // Simulate a smaller monitor to the left of the primary screen.
            area=new Rectangle(-width,12,width,width==800?560:720);
        }
        var fit=window.GetType().GetMethod("FitToScreen",Private);
        object[] args={area,percent/100f};
        fit.Invoke(window,args);
        if(window.Width>area.Width || window.Height>area.Height || window.AutoScroll)
            throw new Exception("Dialog does not fit "+area+" at "+percent+"%: "+window.Bounds);
        var action=Field<Button>(window,window.GetType().Name=="FoCLogs"?"save":"install");
        var bounds=action.Bounds;
        float points=action.Font.SizeInPoints;
        fit.Invoke(window,args);
        if(action.Bounds!=bounds || action.Font.SizeInPoints!=points)
            throw new Exception("Repeated layout shrank the action: "+action.Text);
    }
    static void CheckScroll(Form window,string version) {
        var area=new Rectangle(16,12,540,260);
        window.GetType().GetMethod("FitToScreen",Private).Invoke(window,new object[]{area,1f});
        if(!area.Contains(window.Bounds) || !window.HorizontalScroll.Visible || !window.VerticalScroll.Visible)
            throw new Exception("Missing compact desktop scrollbars: "+window.Bounds);
        foreach(Control field in window.Controls) {
            if(!window.DisplayRectangle.Contains(field.Bounds))throw new Exception("Unreachable "+field.Text);
        }
        foreach(Control field in window.Controls)
            if(field is Label && field.Text==version)window.ScrollControlIntoView(field);
        if(window.DisplayRectangle.Left>=0)throw new Exception("Cannot scroll to version");
    }
    static void CheckTab(Form window,string[] names) {
        int index=0;
        for(Control field=window.GetNextControl(null,true);field!=null;field=window.GetNextControl(field,true)){
            if(!field.TabStop || !field.Enabled)continue;
            if(index>=names.Length || field!=Field<Control>(window,names[index++]))
                throw new Exception("Unexpected keyboard order: "+field.GetType()+" "+field.Text);
        }
        if(index!=names.Length)throw new Exception("Incomplete keyboard order");
    }
    static void CheckOverflow(Form window,string directory,string name,bool ru) {
        var status=Field<Label>(window,"status");
        if(status.UseMnemonic || status.Controls.Count!=0 || String.IsNullOrEmpty(status.AccessibleName))
            throw new Exception("Ordinary message clipped or not accessible");
        string text=status.Text;
        string message=(ru?"Не удалось прочитать файл ":"Could not read the file ")+
            @"D:\Data & Games\Кампания\"+new string('W',200)+@"\foc_coop.log";
        status.Text=message;
        Capture(window,directory,name+"-details");
        var details=status.Controls.Count==1 ? status.Controls[0] as TextBox : null;
        if(details==null || !details.ReadOnly || !details.TabStop || !details.Multiline ||
           details.ScrollBars!=ScrollBars.Vertical || details.Text!=message || status.AccessibleDescription!=message)
            throw new Exception("Long status is inaccessible");
        details.SelectAll();
        if(details.SelectedText!=message)throw new Exception("Incomplete status selection");
        status.Text=text;
        if(status.Controls.Count!=0)throw new Exception("Details leaked into the next state");
    }
    static void CheckSetup(Form window,string directory,string name,bool ru) {
        var folder=Field<TextBox>(window,"folder");
        var install=Field<Button>(window,"install");
        var status=Field<Label>(window,"status");
        if(folder.AccessibleName!=(ru?"Папка игры":"Game folder") || folder.Multiline ||
           folder.Height<folder.Font.Height || window.AcceptButton!=null)throw new Exception("Unsafe path field");
        CheckTab(window,new[]{"folder","browse","install","logs","remove"});
        string initial=folder.Text;
        folder.Text="  \"\"  ";
        CheckTab(window,new[]{"folder","browse"});
        folder.Text="";
        CheckTab(window,new[]{"folder","browse"});
        Capture(window,directory,name+"-empty");
        folder.Text=@"D:\Data & Games\Кампания\"+new string('W',190)+@"\Fall of Cybertron";
        folder.SelectAll();
        if(folder.SelectedText!=folder.Text || !install.Enabled)throw new Exception("Long folder path");
        folder.SelectionStart=folder.TextLength;
        folder.SelectionLength=0;
        folder.ScrollToCaret();
        Capture(window,directory,name+"-path");
        folder.Text=initial;
        // Relative to the empty, temporary driver directory. VerifyGame must
        // reject this path before process checks, writes or game interaction.
        if(Path.IsPathRooted(initial) || Directory.Exists(initial))throw new Exception("Invalid UI fixture");
        window.GetType().GetMethod("Run",Private).Invoke(window,new object[]{false});
        if(window.Enabled)throw new Exception("Repeated install allowed");
        CheckClose(window,true);
        Capture(window,directory,name+"-busy");
        WaitForWorker(window);
        if(!false.Equals(status.Tag) || !status.Text.Contains("TFOC.exe") ||
           !status.Text.Contains(ru?"Не найден":"was not found"))throw new Exception("Missing localized game status");
        Capture(window,directory,name+"-error");
        folder.Text="Games";
        if(status.Tag!=null || status.Text.Contains("TFOC.exe"))throw new Exception("Stale path error");
    }
    static void CheckLogs(Form window,string directory,string name,bool ru,string folder,string version) {
        var timer=Field<System.Windows.Forms.Timer>(window,"timer");
        var save=Field<Button>(window,"save");
        var status=Field<Label>(window,"status");
        var finish=window.GetType().GetMethod("Finish",Private);
        string caption=save.Text;
        CheckTab(window,new[]{"save"});
        finish.Invoke(window,new object[]{"test"});
        WaitForWorker(save);
        if(!timer.Enabled || !save.Enabled || save.Text!=caption)throw new Exception("Retry disabled after missing game log");
        timer.Stop();
        if(!status.Text.Contains(ru?"не найден":"No foc_coop.log"))throw new Exception("Missing localized retry message");
        Capture(window,directory,name+"-error");
        // A live process stands in for a recording. Point it at this driver
        // only; Watch must never enumerate or interact with installed games.
        var game=window.GetType().GetField("game",Private);
        using(var self=System.Diagnostics.Process.GetCurrentProcess()) {
            game.SetValue(window,self);
            string error=status.Text;
            window.GetType().GetMethod("Watch",Private).Invoke(window,new object[]{null,EventArgs.Empty});
            if(status.Text!=error)throw new Exception("Timer erased export error");
            game.SetValue(window,null);
        }
        File.WriteAllText(Path.Combine(folder,"foc_coop.log"),"[ 1 ms t1] partyui: build "+version+"\n");
        finish.Invoke(window,new object[]{"test"});
        if(save.Enabled || timer.Enabled)throw new Exception("Capture active during background export");
        CheckClose(window,true);
        Capture(window,directory,name+"-busy");
        finish.Invoke(window,new object[]{"duplicate"});
        WaitForWorker(save);
        string[] archives=Directory.GetFiles(folder,"*.zip");
        if(timer.Enabled || !save.Enabled || save.Text!=(ru?"Показать архив":"Show archive") ||
           archives.Length!=1 || !status.Text.Contains(Path.GetFileName(archives[0])))throw new Exception("Show archive failed");
        Capture(window,directory,name+"-saved");
        // Move only our generated fixture. The command must offer a new save
        // instead of opening Explorer on a missing archive.
        File.Move(archives[0],archives[0]+".moved");
        typeof(Button).GetMethod("OnClick",Private).Invoke(save,new object[]{EventArgs.Empty});
        if(save.Text!=caption || Field<string>(window,"output")!=null)throw new Exception("Missing ZIP recovery");
        finish.Invoke(window,new object[]{"retry"});
        WaitForWorker(save);
        if(Directory.GetFiles(folder,"*.zip").Length!=1)throw new Exception("Failed to re-save ZIP");
    }
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var asm=Assembly.LoadFrom(args[0]);
        foreach(string lang in new[]{"ru-RU","en-US"}) {
            Thread.CurrentThread.CurrentUICulture=CultureInfo.GetCultureInfo(lang);
            bool ru=lang.StartsWith("ru");
            foreach(string kind in new[]{"PlaytestSetup","FoCLogs"})
            foreach(int percent in new[]{100,125,150,175,200})
            foreach(int width in percent==100 ? new[]{0} : new[]{0,800,1024}) {
                var type=asm.GetType(kind,true);
                string folder=Directory.CreateDirectory(lang).FullName;
                object[] ctor=kind=="FoCLogs" ? new object[]{folder,folder} : new object[]{"Games\\Fall of Cybertron"};
                string directory=args.Length>2 ? args[2] : null;
                string name=kind+"-"+lang+(percent==100?"":"-"+percent)+(width==0?"":"-w"+width);
                var fonts=new List<Font>();
                using(var window=(Form)Activator.CreateInstance(type,Private,null,ctor,null)) {
                    // Render without showing the form or starting a game watcher.
                    if(kind=="FoCLogs")Field<System.Windows.Forms.Timer>(window,"timer").Stop();
                    var handle=window.Handle;
                    if(percent==100) {
                        using(var g=window.CreateGraphics())
                            Console.WriteLine(name+" "+window.ClientSize.Width+"x"+window.ClientSize.Height+" "+g.DpiX+" DPI");
                    } else {
                        // Approximate physical font sizes without changing Windows.
                        // The dialog itself scales controls to the available space.
                        float scale=percent/100f;
                        if(window.AutoScaleMode!=AutoScaleMode.None)throw new Exception("Double scaling");
                        window.SuspendLayout();
                        ScaleFonts(window,scale,fonts);
                        window.ResumeLayout(true);
                        CheckScreen(window,percent,width);
                    }
                    Capture(window,directory,name);
                    int buttons=0,labels=0;
                    bool localized=false;
                    foreach(Control field in window.Controls) {
                        if(field is Label && field.Text==args[1])++labels;
                        if(field is Button) {
                            ++buttons;
                            string expected=kind=="FoCLogs" ? (ru?"Сохранить журналы в ZIP":"Save logs as ZIP") :
                                (ru?"Установить / исправить":"Install / repair");
                            if(field.Text==expected)localized=true;
                        }
                    }
                    if(labels!=1 || !localized || buttons!=(kind=="FoCLogs"?1:4))throw new Exception(kind);
                    CheckOverflow(window,percent==100?directory:null,name,ru);
                    if(percent==100) {
                        if(kind=="FoCLogs")CheckLogs(window,directory,name,ru,folder,args[1]);
                        else CheckSetup(window,directory,name,ru);
                        CheckScroll(window,args[1]);
                    }
                    CheckClose(window,false);
                }
                foreach(var font in fonts)font.Dispose();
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
    print("PASS: RU/EN dialogs, bounds/contrast, Tab/Esc, long paths, retries, simulated 125/150/175/200%, 800/1024 px")


if __name__ == "__main__":
    test(*sys.argv[1:])
