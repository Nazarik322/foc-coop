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
[assembly:AssemblyFileVersion("0.6.6.0")]
[assembly:AssemblyVersion("0.6.6.0")]

public static class FoC {
 public static string Root {get; private set;}
 public const string V065="157fca751364853282dcf271b754650a2c7a357b06e74dfeedbbbf96eb425378";
 public const string V064="301852849116dbf35706aba337cd87d108725e952add2630fff1c73b29e717b8";
 public const string V063="6791ae8215de507670b48f238388cd958120b2e8829a7e28fe85285de3d25627";
 public const string V062="041ea50a7c47ff7b558df06636609dcd30e5d81d856d8ac08af890ded06adb15";
 public static void SelectGame(string folder){
  var game=SteamGame.Resolve(folder);
  Assert(game!=null,"Выбери папку игры с Binaries\\TFOC.exe и TransGame\\CookedPC.");
  Root=Path.Combine(game,@"TransGame\CookedPC")+"\\";
 }
 public const string Stock="1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2";
 public const string V04="084d889c25b01347a0a882e08d9a69d473d37b9d21d8b7eb23b7f46d371525db";
 public const string Kimi="e9bbb0b8b3691dbcc714b1d69bc164a46f9ecb4a38a0470fa50a40df1cb20003";
 public const string V061="4c5b1b69b9399cc338198bbfe8579c3fffaf5e14be99d3c29447e8c73f3bd7e2";
 public const string New="0.6.6";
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
  byte[] result=new byte[menu?399179:247485];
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
  Assert(Hash(result)==(menu?"bc18e68bc59fefa4a5aa8abb6ef06acc629a32fcf7992ecd2afe0841fc9bc590":"5bf66dce75b4bf6df0649b98f587d31b7480c54da98fe3533af4ce54300529a7"));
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
  public int OutputSize{get{return Size+(Menu?400159:0);}}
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
    W(after,rec,400159);W(after,rec+4,Size);
   } else Copy(movie,0,after,Offset,movie.Length);
   Assert(Hash(after)==Updated,"Ошибка проверки изменений "+Name);
   byte[] output=Repack(raw,before,after);
   Assert(IsUpdated(output,raw),"Ошибка повторной распаковки "+Name);
   return output;
  }
  public bool IsUpdated(byte[] raw,byte[] source,string prior=null){
   if(prior!=null && !Menu)return false;
   int size=prior==V061?Size+398792:prior==V065?Size+397492:prior==V064?Size+399163:prior==V063?Size+399232:prior==V062?Size+399192:OutputSize;
   int n=I(source,121);
   if(I(raw,121)!=n || I(raw,125+16*n)!=I(source,125+16*n))return false;
   for(int k=0;k<n;k++){
    int t=125+16*k;
    if(I(raw,t)!=I(source,t) || I(raw,t+4)!=I(source,t+4)+(k==n-1?size-Size:0))return false;
   }
   return Hash(Plain(raw,size))==(prior??Updated);
  }
 }
 public static readonly FileSpec[] All={
  new FileSpec("UI_Lobby_m.xxx","3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",96156529,75126661,"7fee020688121699aa3cab42d724d7e18270d789c27fccb502a2dd72ce771249"),
  new FileSpec("UI_Lobby_ESC_m.xxx","3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446",6611401,748158,"0f4943ef93b8338792856be18a6388e88cdb38212fe91563da5f8dd8b4369846"),
  new FileSpec("UI_FrontEnd_m.xxx",Stock,25682438,5543301,"3a5779e5585b4a6643a5451950c80902eee5864ae680559c09e1a7279d9f4923")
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
  Assert(want==V065||want==V064||want==V063||want==V062||want==V061||want==New||want==V04||want==Kimi||want==Stock);
  foreach(var f in All){
   var before=Read(f.PathName);
   var cur=Hash(before);
   bool old=f.Menu && (cur==V04 || cur==Kimi);
   var orig=cur==f.Sha?before:Read(f.Backup);
   Assert(Hash(orig)==f.Sha,"Нет проверенного оригинала "+f.Name);
   string previous=null;
   if(f.Menu && !old && cur!=f.Sha){
    if(f.IsUpdated(before,orig,V061))previous=V061;
    else if(f.IsUpdated(before,orig,V065))previous=V065;
    else if(f.IsUpdated(before,orig,V064))previous=V064;
    else if(f.IsUpdated(before,orig,V063))previous=V063;
    else if(f.IsUpdated(before,orig,V062))previous=V062;
   }
   bool prior=previous!=null;
   if(cur!=f.Sha && !old && !prior)
    Assert(f.IsUpdated(before,orig),"Неизвестная версия "+f.Name);
   byte[] after;
   if((want==V061||want==V065||want==V064||want==V063||want==V062) && f.Menu){
    after=previous==want?before:Read(Saved(want));
    Assert(f.IsUpdated(after,orig,want),"Ошибка проверки резервной копии");
   }
   else if(want==New || want==V061 || want==V065||want==V064||want==V063||want==V062)after=f.Build(orig);
   else if(!f.Menu || want==Stock)after=orig;
   else {
    after=cur==want?before:Read(Saved(want));
    Assert(Hash(after)==want,"Ошибка проверки прежнего меню.");
   }
   if(Hash(after)!=cur){
    Save(backups,f.Backup,orig);
    if(prior)Save(backups,Saved(previous),before);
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
  bool identical=plan.TrueForAll(f=>f.Old==f.Next);
  if(desired==New)return identical?"Версия 0.6.6 уже установлена. Все три файла проверены.":"Установлено 0.6.6. Запусти игру через Steam и выдели CO-OP.";
  return "Выбранная версия восстановлена.";
 }
 public static bool Has(string h){return File.Exists(Saved(h));}
}


public static class SteamGame {
 const string Name="Transformers Fall of Cybertron";
 public static string Resolve(string input){
  try{
   if(String.IsNullOrWhiteSpace(input))return null;
   string path=Path.GetFullPath(input.Trim().Trim('"'));
   if(File.Exists(path))path=Path.GetDirectoryName(path);
   var info=new DirectoryInfo(path);
   if(info.Name.Equals("CookedPC",StringComparison.OrdinalIgnoreCase))info=info.Parent;
   if(info.Name.Equals("Binaries",StringComparison.OrdinalIgnoreCase)||info.Name.Equals("TransGame",StringComparison.OrdinalIgnoreCase))info=info.Parent;
   string game=info.FullName;
   if(!File.Exists(Path.Combine(game,@"Binaries\TFOC.exe")))return null;
   foreach(var spec in FoC.All)
    if(!File.Exists(Path.Combine(game,@"TransGame\CookedPC",spec.Name)))return null;
   return game;
  }catch{return null;}
 }
 static string RegistryPath(string key,string name){
  try{return Microsoft.Win32.Registry.GetValue(key,name,null) as string;}catch{return null;}
 }
 static string TextOf(string file){
  try{if(File.Exists(file)&&new FileInfo(file).Length<4194304)return File.ReadAllText(file);}catch{}
  return "";
 }
 static List<string> Values(string file,string key){
  var values=new List<string>();
  foreach(System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(TextOf(file),"(?im)^\\s*\"(?:"+key+")\"\\s*\"([^\"\\r\\n]+)\""))
    values.Add(m.Groups[1].Value.Replace(@"\\",@"\"));
  return values;
 }
 public static List<string> Find(params string[] roots){
  var libs=new List<string>();
  var games=new List<string>();
  foreach(string steam in roots){
   if(String.IsNullOrWhiteSpace(steam))continue;
   try{
    libs.Add(steam);
    libs.AddRange(Values(Path.Combine(steam,@"steamapps\libraryfolders.vdf"),@"path|\d+"));
   }catch{}
  }
  foreach(string lib in new HashSet<string>(libs,StringComparer.OrdinalIgnoreCase)){
   try{
    if(!Path.IsPathRooted(lib)||lib.StartsWith(@"\\"))continue;
    string apps=Path.Combine(lib,"steamapps");
    var names=Values(Path.Combine(apps,"appmanifest_213120.acf"),"installdir");
    names.Add(Name);
    foreach(string folder in names){
     if(Path.GetFileName(folder)!=folder||folder==".."||folder==".")continue;
     string found=Resolve(Path.Combine(apps,"common",folder));
     if(found!=null&&!games.Exists(g=>String.Equals(g,found,StringComparison.OrdinalIgnoreCase)))games.Add(found);
    }
   }catch{}
  }
  return games;
 }
 public static List<string> Detect(){
  return Find(RegistryPath(@"HKEY_CURRENT_USER\Software\Valve\Steam","SteamPath"),
    RegistryPath(@"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam","InstallPath"),
    RegistryPath(@"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam","InstallPath"),
    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),"Steam"));
 }
}

public sealed class PartyForm:Form{
 readonly ComboBox folder=new ComboBox();
 readonly Button browse=new Button(),install=new Button(),restore=new Button();
 readonly Label status=new Label();
 readonly ProgressBar bar=new ProgressBar();
 bool busy;
 readonly Color accent=Color.FromArgb(109,233,218);
 void Put(Control c,int x,int y,int width,int height,string title){
  c.SetBounds(x,y,width,height);c.Text=title;Controls.Add(c);
 }
 void ActionButton(Button b,int x,int y,int w,string caption){
  b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderColor=Color.FromArgb(64,92,108);
  b.BackColor=Color.FromArgb(27,48,62);b.Cursor=Cursors.Hand;
  Put(b,x,y,w,42,caption);
 }
 public PartyForm(){
  Text="FoC Party UI  •  Установка 0.6.6";Font=new Font("Segoe UI",10);
  AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
  BackColor=Color.FromArgb(13,27,39);ForeColor=Color.White;StartPosition=FormStartPosition.CenterScreen;
  FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;ClientSize=new Size(678,368);
  Put(new Label{ForeColor=accent,Font=new Font("Segoe UI",9,FontStyle.Bold)},28,22,615,23,"FALL OF CYBERTRON     /     STEAM 12831     /     PARTY UI 0.6.6");
  Put(new Label{Font=new Font("Segoe UI",20,FontStyle.Bold)},25,46,620,48,"Установка меню кооператива");
  Put(new Label(),28,112,620,25,"Папка игры");
  folder.DropDownWidth=810;folder.MaxDropDownItems=6;
  Put(folder,30,147,501,32,"");
  ActionButton(browse,540,139,108,"Обзор…");
  Put(status,28,193,620,58,"Поиск библиотек Steam…");status.ForeColor=Color.LightSteelBlue;
  Put(bar,30,254,618,5,"");bar.Visible=false;
  Put(new Label{ForeColor=Color.LightSteelBlue,Font=new Font("Segoe UI",9)},28,326,628,32,"Оригиналы сохраняются рядом с файлами игры. Сетевая игра пока не подтверждена.");
  ActionButton(restore,30,275,166,"Восстановить ▾");
  ActionButton(install,420,275,228,"Установить");
  install.BackColor=accent;install.ForeColor=BackColor;install.Font=new Font(Font,FontStyle.Bold);
  AcceptButton=install;
  browse.Click+=(o,e)=>{
   using(var d=new FolderBrowserDialog{Description="Выбери папку Transformers Fall of Cybertron",ShowNewFolderButton=false}){
    if(Directory.Exists(folder.Text))d.SelectedPath=folder.Text;
    if(d.ShowDialog(this)==DialogResult.OK)folder.Text=d.SelectedPath;
   }
  };
  folder.TextChanged+=(o,e)=>{if(!busy)RefreshPath();};
  install.Click+=async(o,e)=>await Run(FoC.New);
  restore.Click+=(o,e)=>{
   if(!RefreshPath())return;
   var menu=new ContextMenuStrip();
   foreach(string key in new[]{FoC.V065,FoC.V064,FoC.V063,FoC.V062,FoC.V061,FoC.V04,FoC.Kimi,FoC.Stock}){
    if(key!=FoC.Stock&&!FoC.Has(key))continue;
    string name=key==FoC.Stock?"Оригинал":key==FoC.Kimi?"Кими":key==FoC.V04?"0.4.0":key==FoC.V065?"0.6.5":key==FoC.V064?"0.6.4":key==FoC.V063?"0.6.3":key==FoC.V061?"0.6.1":"0.6.2";
    menu.Items.Add(name,null,async(a,b)=>{
     if(MessageBox.Show(this,"Восстановить меню «"+name+"»?","FoC",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)await Run(key);
    });
   }
   menu.Show(restore,0,restore.Height);
  };
  FormClosing+=(o,e)=>{if(busy)e.Cancel=true;};
  var games=SteamGame.Detect();
  foreach(string path in games)folder.Items.Add(path);
  if(games.Count==1)folder.SelectedIndex=0;
  else{RefreshPath();if(games.Count>1)status.Text="Найдено несколько копий. Выбери нужную в списке.";}
 }
 bool RefreshPath(){
  string path=SteamGame.Resolve(folder.Text);
  install.Enabled=restore.Enabled=path!=null;
  if(path==null){status.Text="Выбери папку с Binaries\\TFOC.exe и TransGame\\CookedPC.";return false;}
  FoC.SelectGame(path);
  status.Text="Файлы игры найдены. Закрой игру и нажми «Установить».";
  return true;
 }
 async Task Run(string key){
  if(busy||!RefreshPath())return;
  busy=true;folder.Enabled=browse.Enabled=install.Enabled=restore.Enabled=false;
  bar.Style=ProgressBarStyle.Marquee;bar.Visible=true;
  status.Text="Проверяю файлы, резервные копии и версию меню…";
  try{
   status.Text=await Task.Run(()=>FoC.Apply(key));
   if(key==FoC.New){AcceptButton=null;CloseOnSuccess();}
  }catch(Exception ex){
   status.Text="Установка не завершена.";
   MessageBox.Show(this,ex is UnauthorizedAccessException?"Нет доступа к папке. Проверь права на запись и повтори установку.":ex.Message,"FoC Party UI",MessageBoxButtons.OK,MessageBoxIcon.Warning);
  }finally{busy=false;bar.Visible=false;folder.Enabled=browse.Enabled=install.Enabled=restore.Enabled=true;}
 }
 void CloseOnSuccess(){
  MessageBox.Show(this,status.Text+"\n\nВ описании CO-OP должна появиться версия 0.6.6.","FoC Party UI",MessageBoxButtons.OK,MessageBoxIcon.Information);
  BeginInvoke(new Action(Close));
 }
 [STAThread] public static int Main(string[] args){
  try{
   if((args.Length==1||args.Length==2) && args[0]=="--check"){
    var choices=SteamGame.Detect();
    if(args.Length==1&&choices.Count!=1)throw new IOException("Specify game folder");
    FoC.SelectGame(args.Length==2?args[1]:choices[0]);
    Console.WriteLine(FoC.Root);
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
