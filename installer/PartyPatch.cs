using System;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;

// Party UI uses only copy instructions and edited spans. The player supplies
// the Steam Build 12831 packages. Never write into a source byte array.
internal static class PartyPatch {
 public const string Stock="1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2";
 // Pinned, verified 1.0.9 base. Panel.Compose updates the mod-owned spans.
 const int FrontLength=414009;
 const string FrontMovie="1f074e5a374d69d232f5e8e82c137d6bbd0667ab6f46cf627f6d708b88a13d36";
 const string FrontPackage="1f6207f70632b225c9dbd8004511f5f71c05837ba68aa2db61d2a45918728512";
 const string MainDiff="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";
 static void Assert(bool ok,string msg=null){
  if(!ok)throw new InvalidDataException(msg??Ui.T("Ошибка проверки данных","Invalid panel data"));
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
  byte[] result=new byte[menu?FrontLength:247485];
  using(var s=new DeflateStream(new MemoryStream(Convert.FromBase64String(MainDiff)),CompressionMode.Decompress)){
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
  Assert(Hash(result)==(menu?FrontMovie:"5bf66dce75b4bf6df0649b98f587d31b7480c54da98fe3533af4ce54300529a7"));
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
 sealed class FileSpec {
  public readonly string Name,Sha,Updated;
  public readonly int Size,Offset;
  public bool Menu{get{return Sha==Stock;}}
  public int OutputSize{get{return Size+(Menu?FrontLength+980:0);}}
  public FileSpec(string name,string sha,int size,int offset,string updated){
   Name=name;Sha=sha;Size=size;Offset=offset;Updated=updated;
  }
  byte[] Assemble(byte[] before,byte[] movie){
   var after=new byte[Size+(Menu?movie.Length+980:0)];
   Copy(before,0,after,0,Size);
   if(Menu){
    const int rec=53497;
    int p=Offset-228;
    Assert(I(before,rec)==390472 && I(before,rec+4)==p && I(before,p+224)==389492);
    Copy(before,p,after,Size,228);
    W(after,Size+216,movie.Length+4);W(after,Size+224,movie.Length);
    Copy(movie,0,after,Size+228,movie.Length);
    Copy(before,p+389720,after,Size+228+movie.Length,752);
    W(after,rec,movie.Length+980);W(after,rec+4,Size);
   } else Copy(movie,0,after,Offset,movie.Length);
   return after;
  }
  public byte[] Build(byte[] raw){
   Assert(Hash(raw)==Sha,Ui.T("Неизвестный оригинал ","Unrecognized original ")+Name);
   var before=Plain(raw,Size);
   var movie=Edit(before,Offset,Menu);
   Assert(Hash(Assemble(before,movie))==Updated,Ui.T("Ошибка проверки изменений ","Could not verify changes to ")+Name);
   var after=Assemble(before,Panel.Compose(movie));
   byte[] output=Repack(raw,before,after);
   Assert(Hash(Plain(output,after.Length))==Hash(after),Ui.T("Ошибка повторной распаковки ","Repack verification failed for ")+Name);
   return output;
  }
 }
 static readonly FileSpec[] All={
  new FileSpec("UI_FrontEnd_m.xxx",Stock,25682438,5543301,FrontPackage),
  new FileSpec("UI_Lobby_m.xxx","3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",96156529,75126661,"7fee020688121699aa3cab42d724d7e18270d789c27fccb502a2dd72ce771249"),
  new FileSpec("UI_Lobby_ESC_m.xxx","3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446",6611401,748158,"0f4943ef93b8338792856be18a6388e88cdb38212fe91563da5f8dd8b4369846"),
 };
 public static byte[] Build(byte[] original,int index){
  if(index<0 || index>=All.Length)throw new ArgumentOutOfRangeException("index");
  if(index!=0) {
   Assert(Hash(original)==All[index].Sha,Ui.T("Неизвестный оригинал ","Unrecognized original ")+All[index].Name);
   return original;
  }
  return All[index].Build(original);
 }
 public static bool MatchesPrevious(byte[] raw,int index){
  if(index<0 || index>=All.Length || raw==null || raw.Length<129 || raw.Length>60000000)return false;
  FileSpec spec=All[index];
  if(index!=0)return Hash(raw)==spec.Sha;
  try {
   return Hash(Plain(raw,spec.OutputSize))==spec.Updated;
  } catch(InvalidDataException){return false;}
    catch(IOException){return false;}
    catch(ArgumentException){return false;}
    catch(IndexOutOfRangeException){return false;}
 }
}
