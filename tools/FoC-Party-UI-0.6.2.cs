using System;
using System.IO;
using System.IO.Compression;
using System.Drawing;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Reflection;
using System.Collections.Generic;
[assembly:AssemblyTitle("FoC Party UI")]
[assembly:AssemblyFileVersion("0.6.2.0")]
[assembly:AssemblyVersion("0.6.2.0")]

public static class FoC {
 public const string Root=@"C:\Program Files (x86)\Steam\steamapps\common\Transformers Fall of Cybertron\TransGame\CookedPC\";
 public const string Stock="1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2";
 public const string V04="084d889c25b01347a0a882e08d9a69d473d37b9d21d8b7eb23b7f46d371525db";
 public const string Kimi="e9bbb0b8b3691dbcc714b1d69bc164a46f9ecb4a38a0470fa50a40df1cb20003";
 public const string V061="4c5b1b69b9399cc338198bbfe8579c3fffaf5e14be99d3c29447e8c73f3bd7e2";
 public const string New="0.6.2";
 // Raw DEFLATE of edit instructions only. No original SWFs or game packages.
 const string MainDiff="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";
 const string LobbyDiff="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";
 static void Assert(bool ok,string msg="Ошибка проверки данных"){
  if(!ok)throw new InvalidDataException(msg);
 }
 public static string Hash(byte[] b){
  using(var a=SHA256.Create())return BitConverter.ToString(a.ComputeHash(b)).Replace("-","").ToLowerInvariant();
 }
 static int I(byte[] b,int i){return BitConverter.ToInt32(b,i);}
 static void W(byte[] b,int i,int v){Buffer.BlockCopy(BitConverter.GetBytes(v),0,b,i,4);}
 static void Copy(byte[] b,int start,byte[] dst,int pos,int n){Buffer.BlockCopy(b,start,dst,pos,n);}
 static int Number(Stream stream){
  int value=0;
  for(int bit=0;bit<=21;bit+=7){
   int b=stream.ReadByte(); Assert(b>=0);
   value|=(b&127)<<bit;
   if(b<128)return value;
  }
  throw new InvalidDataException();
 }
 static void ReadFull(Stream stream,byte[] dst,int p,int n){
  while(n>0){int k=stream.Read(dst,p,n);Assert(k>0);p+=k;n-=k;}
 }
 static byte[] Edit(byte[] plain,int offset,bool menu){
  int extent=menu?389492:247485;
  byte[] result=new byte[menu?398212:247485];
  using(var s=new DeflateStream(new MemoryStream(Convert.FromBase64String(menu?MainDiff:LobbyDiff)),CompressionMode.Decompress)){
   int p=0,last=0;
   while(p<result.Length){
    int op=Number(s),n=op>>1;
    Assert(n>0 && n<=result.Length-p);
    if((op&1)==1)ReadFull(s,result,p,n);
    else {
     int z=Number(s),a=last+((z>>1)^-(z&1));
     Assert(a>=0 && a<=extent-n);
     Copy(plain,offset+a,result,p,n);
     last=a+n;
    }
    p+=n;
   }
   Assert(s.ReadByte()==-1 && I(result,4)==result.Length);
  }
  Assert(Hash(result)==(menu?"486cdb22528286aba71e5f7395b935060befed964b73dda0473facd727a4141a":"5bf66dce75b4bf6df0649b98f587d31b7480c54da98fe3533af4ce54300529a7"));
  return result;
 }
 static uint Adler(byte[] buf,int off,int len){
  uint a=1,b=0;
  while(len>0){
   int n=Math.Min(len,5552);
   len-=n;
   for(int i=0;i<n;i++){a+=buf[off++];b+=a;}
   a%=65521;b%=65521;
  }
  return (b<<16)|a;
 }
 const int Block=131072;
 static byte[] Plain(byte[] raw,int length){
  int count=I(raw,121),pos=129+count*16,basePos=129;
  Assert(count>0 && count<=256 && I(raw,117)==1 && I(raw,0)==unchecked((int)0x9e2a83c1));
  var d=new byte[length];Copy(raw,0,d,0,129);
  for(int k=0;k<count;k++){
   int t=125+16*k,n=I(raw,t+4),z=I(raw,t+12);
   Assert(I(raw,t)==basePos && I(raw,t+8)==pos && n>0 && n<=1048576 && n<=length-basePos && z>=24 && z<=raw.Length-pos);
   Assert(I(raw,pos)==I(raw,0) && I(raw,pos+4)==Block && I(raw,pos+12)==n);
   int blocks=(n+Block-1)/Block,j=pos+16+blocks*8;
   Assert(I(raw,pos+8)==pos+z-j);
   for(int b=0;b<blocks;b++){
    int size=I(raw,pos+16+b*8),plain=I(raw,pos+20+b*8);
    Assert(plain==Math.Min(Block,n-b*Block) && size>=8 && size<=pos+z-j);
    Assert(raw[j]==120 && (raw[j+1]&32)==0 && (raw[j]*256+raw[j+1])%31==0);
    using(var def=new DeflateStream(new MemoryStream(raw,j+2,size-6,false),CompressionMode.Decompress)){
     ReadFull(def,d,basePos,plain);Assert(def.ReadByte()==-1);
    }
    uint sum=Adler(d,basePos,plain);
    for(int q=0;q<4;q++)Assert(raw[j+size-1-q]==(byte)(sum>>(8*q)));
    basePos+=plain;j+=size;
   }
   Assert(j==pos+z);pos+=z;
  }
  Assert(pos==raw.Length && basePos==length);
  return d;
 }
 static bool Equal(byte[] x,byte[] y,int p,int n){
  if(x.Length-p<n)return false;
  for(int i=p;i<p+n;i++)if(x[i]!=y[i])return false;
  return true;
 }
 static byte[] Repack(byte[] raw,byte[] before,byte[] after){
  int count=I(raw,121);
  using(var dest=new MemoryStream(raw.Length+1048576)){
   dest.Write(raw,0,129+16*count);
   for(int k=0;k<count;k++){
    int t=125+16*k,start=I(raw,t),old=I(raw,t+4),pos=I(raw,t+8),prior=I(raw,t+12);
    int size=(k==count-1)?after.Length-start:old;
    Assert(size>0 && size<=1048576);
    int offset=(int)dest.Position;
    if(old==size && Equal(before,after,start,old))dest.Write(raw,pos,prior);
    else {
     int blocks=(size+Block-1)/Block,head=16+blocks*8;
     int oldblocks=(old+Block-1)/Block,source=pos+16+oldblocks*8;
     byte[] chunk=new byte[head];
     Copy(raw,pos,chunk,0,8);W(chunk,12,size);
     dest.Write(chunk,0,head);
     for(int b=0;b<blocks;b++){
      int at=start+Block*b,n=Math.Min(Block,size-b*Block),ptr=(int)dest.Position;
      int oldZip=b<oldblocks?I(raw,pos+16+8*b):0;
      if(b<oldblocks && I(raw,pos+20+b*8)==n && Equal(before,after,at,n))
       dest.Write(raw,source,oldZip);
      else {
       dest.WriteByte(120);dest.WriteByte(156);
       using(var def=new DeflateStream(dest,CompressionLevel.Optimal,true))def.Write(after,at,n);
       uint sum=Adler(after,at,n);
       for(int shift=24;shift>=0;shift-=8)dest.WriteByte((byte)(sum>>shift));
      }
      W(chunk,16+8*b,(int)dest.Position-ptr);W(chunk,20+8*b,n);
      source+=oldZip;
     }
     W(chunk,8,(int)dest.Position-offset-head);
     Copy(chunk,0,dest.GetBuffer(),offset,head);
    }
    W(dest.GetBuffer(),t+4,size);W(dest.GetBuffer(),t+8,offset);
    W(dest.GetBuffer(),t+12,(int)dest.Position-offset);
   }
   return dest.ToArray();
  }
 }
 public sealed class FileSpec {
  public string Name,Sha,Updated;
  public int Size,Offset;
  public string PathName{get{return Root+Name;}}
  public bool Menu{get{return Sha==Stock;}}
  public int OutputSize{get{return Size+(Menu?399192:0);}}
  public string Backup{get{return PathName+(Menu?".foc-preview02.original":".foc-ui061.original");}}
  public FileSpec(string name,string sha,int size,int offset,string updated){
   Name=name;Sha=sha;Size=size;Offset=offset;Updated=updated;
  }
  public byte[] Build(byte[] raw){
   Assert(Hash(raw)==Sha,"Неизвестный оригинал "+Name);
   var before=Plain(raw,Size);
   var movie=Edit(before,Offset,Menu);
   var after=new byte[OutputSize];
   Copy(before,0,after,0,Size);
   if(Menu){
    const int rec=53497;
    int p=Offset-228;
    Assert(I(before,rec)==390472 && I(before,rec+4)==p && I(before,p+224)==389492);
    Copy(before,p,after,Size,228);
    W(after,Size+216,movie.Length+4);W(after,Size+224,movie.Length);
    Copy(movie,0,after,Size+228,movie.Length);
    Copy(before,p+389720,after,Size+228+movie.Length,752);
    W(after,rec,399192);W(after,rec+4,Size);
   } else Copy(movie,0,after,Offset,movie.Length);
   Assert(Hash(after)==Updated,"Ошибка проверки изменений "+Name);
   byte[] output=Repack(raw,before,after);
   Assert(IsUpdated(output,raw),"Ошибка повторной распаковки "+Name);
   return output;
  }
  public bool IsUpdated(byte[] raw,byte[] source,bool prior=false){
   if(prior && !Menu)return false;
   int size=prior?Size+398792:OutputSize;
   int n=I(source,121);
   if(I(raw,121)!=n || I(raw,125+16*n)!=I(source,125+16*n))return false;
   for(int k=0;k<n;k++){
    int t=125+16*k;
    if(I(raw,t)!=I(source,t) || I(raw,t+4)!=I(source,t+4)+(k==n-1?size-Size:0))return false;
   }
   return Hash(Plain(raw,size))==(prior?V061:Updated);
  }
 }
 public static readonly FileSpec[] All={
  new FileSpec("UI_Lobby_m.xxx","3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",96156529,75126661,"7fee020688121699aa3cab42d724d7e18270d789c27fccb502a2dd72ce771249"),
  new FileSpec("UI_Lobby_ESC_m.xxx","3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446",6611401,748158,"0f4943ef93b8338792856be18a6388e88cdb38212fe91563da5f8dd8b4369846"),
  new FileSpec("UI_FrontEnd_m.xxx",Stock,25682438,5543301,"041ea50a7c47ff7b558df06636609dcd30e5d81d856d8ac08af890ded06adb15")
 };
 static string Saved(string version){return All[2].PathName+".foc-preview03.previous."+version.Substring(0,12);}
 static void Idle(){
  var procs=Process.GetProcessesByName("TFOC");
  foreach(var proc in procs)proc.Dispose();
  Assert(procs.Length==0,"Перед изменением меню закрой Fall of Cybertron.");
 }
 static void Local(string file){
  Assert(Path.GetFullPath(file)==file && Path.GetDirectoryName(file)+"\\"==Root);
  for(var d=new FileInfo(file).Directory;d!=null;d=d.Parent)
   Assert((d.Attributes&FileAttributes.ReparsePoint)==0,"Ссылка в пути игры.");
 }
 static byte[] Read(string file){
  Local(file);
  var fi=new FileInfo(file);
  Assert(fi.Exists && fi.Length>1000000 && fi.Length<60000000 && (fi.Attributes&FileAttributes.ReparsePoint)==0,"Неверный файл "+fi.Name);
  return File.ReadAllBytes(file);
 }
 static void Write(string file,byte[] content,string previous){
  Idle();Local(file);
  string temp=Root+"fc-"+Guid.NewGuid().ToString("N")+".tmp";
  bool created=false;
  try {
   using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
    created=true;stream.Write(content,0,content.Length);stream.Flush(true);
   }
   string target=Hash(content);
   Assert(Hash(Read(temp))==target,"Ошибка записи временного файла.");
   Idle();
   if(previous==null)File.Move(temp,file);
   else {
    FileSpec spec=Array.Find(All,f=>f.PathName==file);
    Assert(spec!=null && Hash(Read(spec.Backup))==spec.Sha,"Не найден проверенный оригинал.");
    Assert(Hash(Read(file))==previous,"Версия изменилась во время сборки.");
    File.Replace(temp,file,null);
   }
   created=false;
   Assert(Hash(Read(file))==target,"Ошибка итоговой проверки.");
  } finally {if(created && File.Exists(temp))File.Delete(temp);}
 }
 sealed class Swap{
  public string Path,Old,Next;
  public byte[] From,To;
  public Swap(string path,byte[] from,byte[] to){
   Path=path;From=from;To=to;Old=from==null?null:Hash(from);Next=Hash(to);
  }
 }
 static void Save(List<Swap> backups,string file,byte[] b){
  if(File.Exists(file))Assert(Hash(Read(file))==Hash(b),"Повреждена резервная копия "+Path.GetFileName(file));
  else backups.Add(new Swap(file,null,b));
 }
 static List<Swap> Plan(string want,List<Swap> backups){
  var files=new List<Swap>();
  Assert(want==V061||want==New||want==V04||want==Kimi||want==Stock);
  foreach(var f in All){
   var before=Read(f.PathName);
   var cur=Hash(before);
   bool old=f.Menu && (cur==V04 || cur==Kimi);
   var orig=cur==f.Sha?before:Read(f.Backup);
   Assert(Hash(orig)==f.Sha,"Нет проверенного оригинала "+f.Name);
   bool prior=f.Menu && !old && cur!=f.Sha && I(before,121)==I(orig,121) && f.IsUpdated(before,orig,true);
   if(cur!=f.Sha && !old && !prior)
    Assert(f.IsUpdated(before,orig),"Неизвестная версия "+f.Name);
   byte[] after;
   if(want==V061 && f.Menu){
    after=prior?before:Read(Saved(V061));
    Assert(f.IsUpdated(after,orig,true),"Ошибка проверки меню 0.6.1");
   }
   else if(want==New || want==V061)after=f.Build(orig);
   else if(!f.Menu || want==Stock)after=orig;
   else {
    after=cur==want?before:Read(Saved(want));
    Assert(Hash(after)==want,"Ошибка проверки прежнего меню.");
   }
   if(Hash(after)!=cur){
    Save(backups,f.Backup,orig);
    if(prior)Save(backups,Saved(V061),before);
    if(old)Save(backups,Saved(cur),before);
   }
   files.Add(new Swap(f.PathName,before,after));
  }
  return files;
 }
 static void Commit(List<Swap> files,Func<string,byte[]> read,Action<string,byte[],string> write){
  var done=new List<Swap>();
  try {
   foreach(var f in files){
    Assert(Hash(read(f.Path))==f.Old,"Данные игры изменились.");
    if(f.Old==f.Next)continue;
    done.Add(f);
    write(f.Path,f.To,f.Old);
    Assert(Hash(read(f.Path))==f.Next);
   }
  } catch(Exception ex){
   bool incomplete=false;
   done.Reverse();
   foreach(var f in done)try{
    var current=Hash(read(f.Path));
    if(current!=f.Old){
     Assert(current==f.Next);
     write(f.Path,f.From,current);
     Assert(Hash(read(f.Path))==f.Old);
    }
   } catch{incomplete=true;}
   throw new IOException((incomplete?"Откат неполный. Проверь резервные копии. ":"Изменённых файлов не осталось. ")+ex.Message,ex);
  }
 }
 public static string Verify(){
  var list=Plan(New,new List<Swap>());
  int changed=0;
  foreach(var f in list){
   Console.WriteLine(Path.GetFileName(f.Path)+" "+f.Old+" -> "+f.Next);
   if(f.Old!=f.Next)changed++;
  }
  // Exercise the same transaction in RAM. No disk writes in this method.
  for(int fault=0;fault<=changed*2;fault++){
   int counter=0;
   var ram=new Dictionary<string,byte[]>();
   foreach(var f in list)ram[f.Path]=f.From;
   bool fired=false,failed=false;
   try{
    Commit(list,p=>ram[p],(p,b,h)=>{
     Assert(Hash(ram[p])==h);
     if(++counter==fault){fired=true;throw new IOException();}
     ram[p]=b;
     if(++counter==fault){fired=true;throw new IOException();}
    });
   }catch(IOException){failed=true;}
   Assert(failed==(fault!=0) && fired==failed);
   foreach(var f in list)Assert(Hash(ram[f.Path])==(failed?f.Old:f.Next));
  }
  foreach(var f in list)Assert(Hash(Read(f.Path))==f.Old);
  return "Проверены 3 файла. Изменений на диске нет. Проверок отката в памяти — "+(changed*2)+".";
 }
 public static string Apply(string desired){
  Idle();
  var backups=new List<Swap>();
  var plan=Plan(desired,backups);
  foreach(var f in backups)Write(f.Path,f.To,null);
  foreach(var f in plan)if(f.Old!=f.Next){
   var spec=Array.Find(All,t=>t.PathName==f.Path);
   Assert(Hash(Read(spec.Backup))==spec.Sha);
  }
  Commit(plan,Read,Write);
  return desired==New?"Меню обновлено. Запусти игру через Steam.":"Выбранная версия восстановлена.";
 }
 public static bool Has(string h){return File.Exists(Saved(h));}
}

public sealed class PartyForm:Form{
 readonly FlowLayoutPanel rows=new FlowLayoutPanel();
 readonly Label hint=new Label();
 readonly Color blue=Color.FromArgb(142,247,255);
 readonly Color ink=Color.FromArgb(8,21,32);
 bool busy;
 void Line(string text,int h,float size,Color color,Label target=null){
  var l=target??new Label();
  l.Text=text;l.Height=h;l.Width=522;l.Margin=Padding.Empty;
  l.Font=new Font("Segoe UI",size);l.ForeColor=color;l.TextAlign=ContentAlignment.MiddleLeft;rows.Controls.Add(l);
 }
 void Add(string caption,string mode,bool primary=false){
  var b=new Button();
  b.Text=caption;b.Tag=mode;b.Size=new Size(520,43);b.Font=new Font("Segoe UI",11,FontStyle.Bold);
  b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
  b.ForeColor=primary?ink:Color.White;b.BackColor=primary?blue:Color.FromArgb(23,50,68);
  b.Margin=new Padding(0,4,0,4);b.Cursor=Cursors.Hand;
  b.Click+=async (sender,ev)=>{
   if(busy)return;
   if(mode!=null && MessageBox.Show(this,caption+"?\n\nТолько UI_FrontEnd_m.xxx, UI_Lobby_m.xxx и UI_Lobby_ESC_m.xxx. Оригиналы сохраняются рядом с файлами.\n\n"+FoC.Root,
          "FoC · Меню",MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return;
   busy=true;rows.Enabled=false;hint.Text="Проверяю пакеты интерфейса…";
   try{hint.Text=await Task.Run(()=>mode==null?FoC.Verify():FoC.Apply(mode));}
   catch(Exception ex){
    hint.Text="Проверка не завершена. Подробности в сообщении.";
    MessageBox.Show(this,ex.Message,"FoC · Меню",MessageBoxButtons.OK,MessageBoxIcon.Warning);
   }finally{busy=false;rows.Enabled=true;ShowBackups();}
  };
  rows.Controls.Add(b);
 }
 void ShowBackups(){
  foreach(Control c in rows.Controls){
   var h=c.Tag as string;
   if(h==FoC.V061||h==FoC.Kimi||h==FoC.V04)c.Visible=FoC.Has(h);
  }
 }
 public PartyForm(){
  Text="FoC · Кооператив  0.6.2";
  BackColor=ink;StartPosition=FormStartPosition.CenterScreen;
  AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
  ClientSize=new Size(582,552);MinimumSize=new Size(440,395);
  rows.AutoScroll=true;rows.Dock=DockStyle.Fill;rows.FlowDirection=FlowDirection.TopDown;rows.WrapContents=false;
  rows.Padding=new Padding(24,16,24,16);Controls.Add(rows);
  Line("FALL OF CYBERTRON    /    STEAM  12831    /    0.6.2",28,10,blue);
  Line("Кооператив  ·  Меню группы",54,21,Color.White);
  Line("Глава слева, ведущий и три места справа. Запрос лобби использует службу игры. Сетевая кампания и приглашения пока не проверены.",74,11,Color.LightSteelBlue);
  Add("Обновить меню и лобби   ·   RU / EN",FoC.New,true);
  Add("Проверить без установки",null);
  Add("Вернуть версию 0.6.1",FoC.V061);
  Add("Вернуть версию 0.4.0",FoC.V04);
  Add("Вернуть меню Кими",FoC.Kimi);
  Add("Вернуть оригинальный интерфейс",FoC.Stock);
  Line("Перед установкой закрой игру. Сохранения и настройки Steam не меняются.",82,10,blue,hint);
  ShowBackups();FormClosing+=(o,e)=>{if(busy)e.Cancel=true;};
 }
 [STAThread] public static int Main(string[] args){
  try{
   if(args.Length==1 && args[0]=="--check"){
    Console.WriteLine(FoC.Verify());return 0;
   }
   if(args.Length!=0)return 2;
   using(var gate=new Mutex(false,@"Local\FoCMenuPreview030")){
    try{if(!gate.WaitOne(0))return 3;}catch(AbandonedMutexException){}
    try{
     Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
     Application.Run(new PartyForm());
    }finally{gate.ReleaseMutex();}
   }
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e.ToString());return 1;}
 }
}
