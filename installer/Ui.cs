using System.Drawing;
using System.Globalization;
using System.Windows.Forms;

internal static class Ui {
    public static string T(string ru, string en) {
        return CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "ru" ? ru : en;
    }

    static readonly bool Contrast = SystemInformation.HighContrast;
    static readonly Color Canvas = Contrast ? SystemColors.Window : Color.FromArgb(9, 23, 35);
    static readonly Color Surface = Contrast ? SystemColors.Control : Color.FromArgb(23, 47, 66);
    static readonly Color Accent = Contrast ? SystemColors.Highlight : Color.FromArgb(97, 226, 242);
    public static readonly Color Text = Contrast ? SystemColors.WindowText : Color.FromArgb(231, 244, 249);
    public static readonly Color Hint = Contrast ? Text : Color.FromArgb(169, 202, 217);
    public static readonly Color Success = Contrast ? Text : Color.FromArgb(126, 235, 181);
    public static readonly Color Error = Contrast ? Text : Color.FromArgb(255, 178, 126);

    public static Label Caption(Form window,string text,int x,int y,int width,int height) {
        var label=new Label {Text=text,ForeColor=Hint,UseMnemonic=false,TextAlign=ContentAlignment.MiddleLeft};
        label.SetBounds(x,y,width,height);
        window.Controls.Add(label);
        return label;
    }

    public static void Window(Form window,string title,int width,int height) {
        window.SuspendLayout();
        window.AutoScaleDimensions=new SizeF(96,96);
        window.AutoScaleMode=AutoScaleMode.Dpi;
        window.Font=new Font("Segoe UI",10);
        window.BackColor=Canvas;
        window.ForeColor=Text;
        window.ClientSize=new Size(width,height);
        window.FormBorderStyle=FormBorderStyle.FixedDialog;
        window.MaximizeBox=false;
        window.StartPosition=FormStartPosition.CenterScreen;
        window.Text=BuildInfo.Product;
        Caption(window,"",0,0,width,4).BackColor=Accent;
        var heading=Caption(window,title,22,17,width-188,44);
        heading.Font=new Font("Segoe UI",20,FontStyle.Bold);
        heading.ForeColor=Text;
        var version=Caption(window,BuildInfo.Version,width-158,20,132,38);
        version.TextAlign=ContentAlignment.MiddleRight;
        version.Font=new Font("Segoe UI",13,FontStyle.Bold);
        version.ForeColor=Contrast ? Text : Accent;
        Caption(window,"",26,height-76,width-52,1).BackColor=Surface;
    }

    public static void Action(Form form,Button button,string text,int x,int y,int width,bool primary=false) {
        button.SetBounds(x,y,width,40);
        button.Text=text;
        button.Cursor=Cursors.Hand;
        button.UseVisualStyleBackColor=false;
        button.FlatStyle=FlatStyle.Flat;
        button.FlatAppearance.BorderSize=1;
        button.FlatAppearance.BorderColor=primary ? Accent : (Contrast ? Text : Color.FromArgb(58,92,111));
        button.FlatAppearance.MouseOverBackColor=Contrast ? SystemColors.Control :
            primary ? Color.FromArgb(152,243,255) : Color.FromArgb(36,74,96);
        button.BackColor=primary ? Accent : Surface;
        button.ForeColor=primary ? (Contrast ? SystemColors.HighlightText : Canvas) : Text;
        button.Font=new Font("Segoe UI",10,primary ? FontStyle.Bold : FontStyle.Regular);
        form.Controls.Add(button);
    }
}
