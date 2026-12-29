using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Windows.Forms;

internal static class Ui {
    public static string T(string ru, string en) {
        return CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "ru" ? ru : en;
    }

    // Framework worker threads can have a different language from the form.
    public static TResult Localized<TResult>(CultureInfo language,Func<TResult> action) {
        var thread=System.Threading.Thread.CurrentThread;
        var previous=thread.CurrentUICulture;
        try {
            thread.CurrentUICulture=language;
            return action();
        } finally {thread.CurrentUICulture=previous;}
    }

    static readonly bool Contrast = SystemInformation.HighContrast;
    static readonly Color Canvas = Contrast ? SystemColors.Window : Color.FromArgb(10, 23, 35);
    static readonly Color Surface = Contrast ? SystemColors.Control : Color.FromArgb(26, 49, 67);
    static readonly Color Inset = Contrast ? SystemColors.Window : Color.FromArgb(17, 36, 51);
    static readonly Color Edge = Contrast ? SystemColors.WindowText : Color.FromArgb(93, 132, 151);
    static readonly Color Accent = Contrast ? SystemColors.Highlight : Color.FromArgb(97, 226, 242);
    public static readonly Color Text = Contrast ? SystemColors.WindowText : Color.FromArgb(231, 244, 249);
    public static readonly Color Hint = Contrast ? Text : Color.FromArgb(169, 202, 217);
    public static readonly Color Success = Contrast ? Text : Color.FromArgb(126, 235, 181);
    public static readonly Color Error = Contrast ? Text : Color.FromArgb(255, 178, 126);

    public class Dialog : Form {
        internal Size DesignArea;
        bool fitted;

        protected override void OnLoad(EventArgs e) {
            using(var g=CreateGraphics())FitToScreen(Screen.FromControl(this).WorkingArea,g.DpiX/96f);
            base.OnLoad(e);
        }

        // Scale the completed layout once. Windows can cap a top-level form
        // before it sizes the children, so start from the design dimensions.
        internal void FitToScreen(Rectangle area,float dpi) {
            if(fitted)return;
            int frameX=Width-ClientSize.Width, frameY=Height-ClientSize.Height;
            int w=Math.Max(1,area.Width-frameX), h=Math.Max(1,area.Height-frameY);
            float fit=Math.Min((float)w/DesignArea.Width,(float)h/DesignArea.Height);
            if(dpi==1f && fit>=dpi && Width<=area.Width && Height<=area.Height)return;
            fitted=true; // Showing the same dialog again must not shrink it twice.
            float scale=Math.Min(dpi,Math.Max(1f,fit));
            Size content=new Size((int)Math.Round(DesignArea.Width*scale),(int)Math.Round(DesignArea.Height*scale));
            SuspendLayout();
            if(scale!=1f)Scale(new SizeF(scale,scale));
            if(scale<dpi)FitFonts(this,scale/dpi);
            ClientSize=new Size(Math.Min(content.Width,w),Math.Min(content.Height,h));
            // A desktop smaller than the 96-DPI design still needs reachable actions.
            if(ClientSize.Width<content.Width || ClientSize.Height<content.Height)
                AutoScrollMinSize=content;
            Location=new Point(area.Left+(area.Width-Width)/2,area.Top+(area.Height-Height)/2);
            ResumeLayout(true);
        }

        static void FitFonts(Control node,float ratio) {
            // Children first so inherited fonts are scaled only once.
            foreach(Control child in node.Controls)FitFonts(child,ratio);
            var old=node.Font;
            var scaled=new Font(old.FontFamily,old.SizeInPoints*ratio,old.Style);
            node.Font=scaled;
            node.Disposed+=delegate{scaled.Dispose();};
        }

        protected override bool ProcessDialogKey(Keys keys) {
            if(keys!=Keys.Escape)return base.ProcessDialogKey(keys);
            Close(); // FormClosing also guards this path during a write.
            return true;
        }
    }

    // Two links, drawn at the actual size of the control. No external icon.
    sealed class Links : Control {
        protected override void OnPaint(PaintEventArgs e) {
            var g=e.Graphics;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.ScaleTransform(Width/44f,Height/44f);
            using(var pen=new Pen(Contrast ? Ui.Text : Accent,5)) {
                g.DrawLines(pen,new[]{new Point(22,4),new Point(12,4),new Point(4,12),
                    new Point(4,24),new Point(12,32),new Point(22,32),new Point(30,24),new Point(30,18)});
                pen.Color=Ui.Text;
                g.DrawLines(pen,new[]{new Point(22,40),new Point(32,40),new Point(40,32),
                    new Point(40,20),new Point(32,12),new Point(22,12),new Point(14,20),new Point(14,26)});
            }
        }
    }

    sealed class CaptionLabel : Label {
        protected override void OnPaint(PaintEventArgs e) {
            if(Enabled || Contrast) {base.OnPaint(e);return;}
            // Disabled WinForms labels use black text on our dark background.
            TextFormatFlags flags=TextFormatFlags.NoPrefix|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
            if(TextAlign==ContentAlignment.MiddleCenter)flags|=TextFormatFlags.HorizontalCenter;
            TextRenderer.DrawText(e.Graphics,Text,Font,ClientRectangle,ForeColor,flags);
        }
    }

    public static Label Caption(Form window,string text,int x,int y,int width,int height) {
        var label=new CaptionLabel {Text=text,ForeColor=Hint,UseMnemonic=false,TextAlign=ContentAlignment.MiddleLeft};
        label.SetBounds(x,y,width,height);
        window.Controls.Add(label);
        return label;
    }

    public static void Window(Dialog window,string title,string subtitle,int width,int height) {
        window.SuspendLayout();
        window.DesignArea=new Size(width,height);
        window.AutoScaleMode=AutoScaleMode.None;
        window.Font=new Font("Segoe UI",10);
        window.BackColor=Canvas;
        window.ForeColor=Text;
        window.FormBorderStyle=FormBorderStyle.FixedDialog;
        window.ClientSize=new Size(width,height);
        window.MaximizeBox=false;
        window.ShowIcon=false;
        window.StartPosition=FormStartPosition.CenterScreen;
        window.Text=BuildInfo.Product;
        window.Controls.Add(new Links {Bounds=new Rectangle(26,23,44,44),TabStop=false,
                                       AccessibleRole=AccessibleRole.Graphic,AccessibleName="FoC Co-op"});
        var heading=Caption(window,title,82,10,width-228,42);
        heading.Font=new Font("Segoe UI",19,FontStyle.Bold);
        heading.ForeColor=Text;
        // Leave headroom for independent rounding of Y and Height at 175%.
        Caption(window,subtitle,83,54,width-109,24);
        var version=Caption(window,BuildInfo.Version,width-120,19,94,30);
        version.TextAlign=ContentAlignment.MiddleCenter;
        version.Font=new Font("Segoe UI",11,FontStyle.Bold);
        version.BackColor=Inset;
        version.ForeColor=Contrast ? Text : Accent;
        version.AccessibleName=T("Версия ","Version ")+BuildInfo.Version;
        Caption(window,"",26,91,width-52,1).BackColor=Contrast ? Text : Surface;
    }

    public static void PathField(Form form,TextBox input,string name,int x,int y,int width) {
        var frame=new System.Windows.Forms.Panel {TabIndex=0,TabStop=false,BackColor=Inset};
        frame.SetBounds(x,y,width,44);
        input.BorderStyle=BorderStyle.None;
        input.BackColor=Inset;
        input.ForeColor=Text;
        input.Font=new Font("Segoe UI",11);
        input.AccessibleName=name;
        input.TabIndex=0;
        frame.Layout+=delegate{
            int pad=frame.Height/4;
            input.SetBounds(pad,(frame.Height-input.PreferredHeight)/2,frame.Width-2*pad,input.PreferredHeight);
        };
        frame.Paint+=delegate(object sender,PaintEventArgs e){
            ControlPaint.DrawBorder(e.Graphics,frame.ClientRectangle,input.Focused ? Accent : Edge,ButtonBorderStyle.Solid);
            if(!input.Enabled && !Contrast)
                TextRenderer.DrawText(e.Graphics,input.Text,input.Font,input.Bounds,Hint,
                    TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|
                    TextFormatFlags.VerticalCenter|TextFormatFlags.PathEllipsis);
        };
        input.EnabledChanged+=delegate{if(!Contrast)input.Visible=input.Enabled;frame.Invalidate();};
        input.GotFocus+=delegate{frame.Invalidate();};
        input.LostFocus+=delegate{frame.Invalidate();};
        frame.MouseDown+=delegate{input.Focus();};
        frame.Controls.Add(input);
        form.Controls.Add(frame);
    }

    // Most messages fit on two lines. Preserve long exception messages and
    // paths in a keyboard-selectable, scrollable read-only field on overflow.
    public sealed class Notice : Label {
        const TextFormatFlags Flags=TextFormatFlags.NoPrefix|TextFormatFlags.WordBreak|TextFormatFlags.NoPadding;
        TextBox details;
        Rectangle ContentBox {
            get { return new Rectangle(Padding.Left,Padding.Top,Width-Padding.Horizontal,Height-Padding.Vertical); }
        }
        public Notice() {
            UseMnemonic=false;
            BackColor=Inset;
            Padding=new Padding(18,9,14,9);
            AccessibleRole=AccessibleRole.StatusBar;
            AccessibleName=T("Состояние","Status");
        }
        protected override void OnTextChanged(EventArgs e) {
            base.OnTextChanged(e);
            AccessibleDescription=Text;
            PerformLayout();
        }
        protected override void OnLayout(LayoutEventArgs e) {
            base.OnLayout(e);
            var area=ContentBox;
            if(area.Width<=0 || area.Height<=0)return;
            var size=TextRenderer.MeasureText(Text,Font,new Size(area.Width,int.MaxValue),Flags);
            if(size.Width<=area.Width && size.Height<=area.Height) {
                if(details!=null) {
                    var old=details;
                    details=null;
                    old.Dispose();
                }
                return;
            }
            if(details==null) {
                details=new TextBox {Multiline=true,ReadOnly=true,BorderStyle=BorderStyle.None,
                    BackColor=Inset,ScrollBars=ScrollBars.Vertical,AccessibleName=AccessibleName};
                Controls.Add(details);
            }
            area.Height=Math.Max(1,(Height-2)/Font.Height)*Font.Height;
            area.Y=(Height-area.Height)/2;
            details.Bounds=area;
            details.ForeColor=ForeColor;
            details.Text=Text;
        }
        protected override void OnPaint(PaintEventArgs e) {
            using(var bar=new SolidBrush(ForeColor==Hint ? Accent : ForeColor))
                e.Graphics.FillRectangle(bar,0,0,Math.Max(2,Padding.Left/6),Height);
            if(details!=null)return;
            var area=ContentBox;
            var size=TextRenderer.MeasureText(Text,Font,new Size(area.Width,int.MaxValue),Flags);
            area.Y+=Math.Max(0,(area.Height-size.Height)/2);
            TextRenderer.DrawText(e.Graphics,Text,Font,area,ForeColor,Flags);
        }
    }

    public sealed class CommandButton : Button {
        protected override void OnPaint(PaintEventArgs e) {
            if(Enabled || Contrast) {
                base.OnPaint(e);
                if(Focused && ShowFocusCues && !Contrast) {
                    var box=ClientRectangle;
                    box.Inflate(-3,-3);
                    ControlPaint.DrawBorder(e.Graphics,box,ForeColor,ButtonBorderStyle.Solid);
                }
                return;
            }
            e.Graphics.Clear(Inset);
            ControlPaint.DrawBorder(e.Graphics,ClientRectangle,Surface,ButtonBorderStyle.Solid);
            TextRenderer.DrawText(e.Graphics,Text,Font,ClientRectangle,Hint,
                TextFormatFlags.NoPrefix|TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
        }
    }

    public static void Action(Form form,Button button,string text,int tab,int x,int y,int width,bool primary=false) {
        button.SetBounds(x,y,width,44);
        button.TabIndex=tab;
        button.Text=text;
        button.UseMnemonic=false;
        button.Cursor=Cursors.Hand;
        button.UseVisualStyleBackColor=false;
        button.FlatStyle=Contrast ? FlatStyle.System : FlatStyle.Flat;
        button.FlatAppearance.BorderSize=1;
        button.FlatAppearance.BorderColor=primary ? Accent : Edge;
        button.FlatAppearance.MouseOverBackColor=Contrast ? SystemColors.Control :
            primary ? Color.FromArgb(152,243,255) : Color.FromArgb(36,74,96);
        button.FlatAppearance.MouseDownBackColor=primary ? Color.FromArgb(61,188,207) : Color.FromArgb(44,91,117);
        button.BackColor=primary ? Accent : Surface;
        button.ForeColor=primary ? (Contrast ? SystemColors.HighlightText : Canvas) : Text;
        button.Font=new Font("Segoe UI",10,primary ? FontStyle.Bold : FontStyle.Regular);
        form.Controls.Add(button);
    }
}
