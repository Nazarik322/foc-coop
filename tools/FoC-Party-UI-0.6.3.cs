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
[assembly:AssemblyFileVersion("0.6.3.0")]
[assembly:AssemblyVersion("0.6.3.0")]

public static class FoC {
 public static string Root {get; private set;}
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
 public const string New="0.6.3";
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
  byte[] result=new byte[menu?398252:247485];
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
  Assert(Hash(result)==(menu?"5a24b43ebb837e2d56716fbac2441ea95513fc01c5d8bb378ce5740204ae9712":"5bf66dce75b4bf6df0649b98f587d31b7480c54da98fe3533af4ce54300529a7"));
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
  public int OutputSize{get{return Size+(Menu?399232:0);}}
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
    W(after,rec,399232);W(after,rec+4,Size);
   } else Copy(movie,0,after,Offset,movie.Length);
   Assert(Hash(after)==Updated,"Ошибка проверки изменений "+Name);
   byte[] output=Repack(raw,before,after);
   Assert(IsUpdated(output,raw),"Ошибка повторной распаковки "+Name);
   return output;
  }
  public bool IsUpdated(byte[] raw,byte[] source,string prior=null){
   if(prior!=null && !Menu)return false;
   int size=prior==V061?Size+398792:prior==V062?Size+399192:OutputSize;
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
  new FileSpec("UI_FrontEnd_m.xxx",Stock,25682438,5543301,"6791ae8215de507670b48f238388cd958120b2e8829a7e28fe85285de3d25627")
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
  Assert(want==V062||want==V061||want==New||want==V04||want==Kimi||want==Stock);
  foreach(var f in All){
   var before=Read(f.PathName);
   var cur=Hash(before);
   bool old=f.Menu && (cur==V04 || cur==Kimi);
   var orig=cur==f.Sha?before:Read(f.Backup);
   Assert(Hash(orig)==f.Sha,"Нет проверенного оригинала "+f.Name);
   string previous=null;
   if(f.Menu && !old && cur!=f.Sha){
    if(f.IsUpdated(before,orig,V061))previous=V061;
    else if(f.IsUpdated(before,orig,V062))previous=V062;
   }
   bool prior=previous!=null;
   if(cur!=f.Sha && !old && !prior)
    Assert(f.IsUpdated(before,orig),"Неизвестная версия "+f.Name);
   byte[] after;
   if((want==V061||want==V062) && f.Menu){
    after=previous==want?before:Read(Saved(want));
    Assert(f.IsUpdated(after,orig,want),"Ошибка проверки резервной копии");
   }
   else if(want==New || want==V061 || want==V062)after=f.Build(orig);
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
  if(desired==New)return identical?"Версия 0.6.3 уже установлена. Все три файла проверены.":"Установлено 0.6.3. Запусти игру через Steam и выдели CO-OP.";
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
  Text="FoC Party UI  •  Установка 0.6.3";Font=new Font("Segoe UI",10);
  AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
  BackColor=Color.FromArgb(13,27,39);ForeColor=Color.White;StartPosition=FormStartPosition.CenterScreen;
  FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;ClientSize=new Size(678,368);
  Put(new Label{ForeColor=accent,Font=new Font("Segoe UI",9,FontStyle.Bold)},28,22,615,23,"FALL OF CYBERTRON     /     STEAM 12831     /     PARTY UI 0.6.3");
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
   foreach(string key in new[]{FoC.V062,FoC.V061,FoC.V04,FoC.Kimi,FoC.Stock}){
    if(key!=FoC.Stock&&!FoC.Has(key))continue;
    string name=key==FoC.Stock?"Оригинал":key==FoC.Kimi?"Кими":key==FoC.V04?"0.4.0":key==FoC.V061?"0.6.1":"0.6.2";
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
  MessageBox.Show(this,status.Text+"\n\nВ описании CO-OP должна появиться версия 0.6.3.","FoC Party UI",MessageBoxButtons.OK,MessageBoxIcon.Information);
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
