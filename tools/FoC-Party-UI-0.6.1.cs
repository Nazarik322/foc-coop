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
[assembly:AssemblyFileVersion("0.6.1.0")]
[assembly:AssemblyVersion("0.6.1.0")]

public static class FoC {
 public const string Root=@"C:\Program Files (x86)\Steam\steamapps\common\Transformers Fall of Cybertron\TransGame\CookedPC\";
 public const string Stock="1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2";
 public const string V04="084d889c25b01347a0a882e08d9a69d473d37b9d21d8b7eb23b7f46d371525db";
 public const string Kimi="e9bbb0b8b3691dbcc714b1d69bc164a46f9ecb4a38a0470fa50a40df1cb20003";
 public const string New="0.6.1";
 // Raw DEFLATE of edit instructions only. No original SWFs or game packages.
 const string MainDiff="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";
 const string LobbyDiff="jTgLdBXVtXPOnrnnfjJz507m3gzJDYYQY+QTYgwhxhgpDzF8BEsxi1JeizTNwz5osaU8QcTwMSBCgBgvIUD4iICANEL4mAWCyF+kEhCBIkWIwnt8RQzIgvj2OTM3AUtZzVqZ2fecffbZ/8/UPijBXIMGZiRL0tQRMZ8uy9DTqrd4QmeOe5LXHPfkvv+JHPcfz0rFv33mj0W/69e718GrMixNpUyRWJWiqdulCEKmyX83UI0xiUU08aomGmTmUA5OpRrUpFI1S4rgr2vEZB48DZpiEfO2+8FhxcYCKr0iRaikEHy4P9GXxpkLWgX29xdLxcaHJUrfQ9dktse9N/Rnz1wqBfS9NIiYL3D0ff2MPTdl66OJil5+PiFr5ukETn+45twCQ/MpBws0H5PcXhY27Pc+YsDe5OVu9WUpgtuDP3TfhfUV2IBeKkOeTWEbytFrkADrQOBVsHOyoVYJuQpNNVEA6Sb0Sb/rygPEUC2xd5qYDnQLTKgvIUJBS71CZSuJpj5C+OZJ2eQLE4lY76H5U6Q4vr59VAieMihUHJEpJw1sE0pR3JWCOYz6YvjCfmL4YjlwkhgBP4mIxQ2ypWpCzEwTxloU0jo46EU13g/pW177yHAD2nb4Wm7eqYf3lJZzL1o0UCTZBI8TC960XqdQeomU0RacI8eJQ3jQ27o1A8btj4VnB1AWI7FSRQgzUIPUzyiF/ymLYq5lhvKDX5chcbNJ0bnWVQj3OiLvqBDauYFqHzZAKLRQkEjSfB7J3Y6NNdRuQpfthEcdsP2vFLU42jap2WIEt2N3NztMjej+TlkgnJMdjN0OMDX5ggzlqOeqFfhYXEmpaooTDcyE31XbRrtiy5OqqTGCiTTzXwKbHjOhLVIKHvdQeOJPFCCZqobY2qOYwSlSpC0qwp3EuoY5yQINYlETbLBX3POABol4+K8X3BQ+qkDVZe8CCvvTcSmTgsExy2Uvl8QSHNXK4oByXpnqkflChgaF2YLnKgzKV9JpIFOY0WSDLL46Dk3C6b6KjjFimEAcpcGYEA2MuAtvJNekTNFPDegRovpbZHg1EWQTNRiON+7zbfbLMGiRraBsDbovopQFJdZX489cwV4NmrNHrjDnVGTH6i88uQ23S6Aj14kss2ctvyrJijuN9QjBhR0g6M1Hw+4gPN+MNGFkiqDQrZaGvi8B4RvfNFG4FDp7UH7AFS7gKWWk4F5loZJ6wjEGVjuYWuC/o1uXJ4ilbrgVJZSPhNKXCdcYJXxHYkZfxcWMgNKepQf4ispSjETxlvCvHzfkidYdlO/VMpcMA6tihUgeZgmX87E6VFgat1VIeLbxtykE3i4np6YI7R0mmn54jm4dmqOrscLN4k0nonqYMKrGDvX2rJ0BceNpYI/QkYdVgwVfpFPP01LEMDGMphOvZ5AUSbQQThWeU6xBSX8aPxsdJH2+UOFQjQd6FqtAhmajfZ8SaujMJlJh4JuKBpNvEAovn1MpTMS08p711RQKNy2qfEtCsuqnmHw7h67g2sixNJrf0zWoDVHoifhpOcIs8X/rCIOsUx0hJdeWeOErsCe15hWo3UCFNKnIvsHPbmujKSvb63Lg9SQsQPs9C048qOccmkn0b1cpgWjVyTteqSRfLlPgkV63EqLlZ76yq8IFngE0Vpfcmttw65jS4znxRLYWY9wpTW/PdXHsUtcuBHiuEE5YCc3VaRc64ZXQCRacJ+pQLapXX5Fgrb4Oiby6lDpFCFd3NoJV3QgdW5alYh2N4Z7DiCTpny5XQtPbs96IeWuMdWOCrHLEjv31CXO8D3OwMsyfcx2C+gL9+IH4jm3EYh5/VPWLEAnyuTe1PlgvKsBpZO5sqE5xmFvFmWtIsK40wgM28d78Nf8O7hLu4i5ld6UsOJoc+nc5SriLI+OHM8HptOZNcncZ9Tnp1OeUURqtouZdOHYR9TH9+msurKIl01w/qaONGNNlIhHm/6vy6btn+TyBUD7lUDkxOdoYHh9/GUyhy++p7QQZBjSkUdjWRPiCTITXszCFMaZwoNV2dR2rwdddhSfUo/t3LBCnY1A+WBgWeEvdAq8CNPVlUZ27mbDwKBF7n4FmR4D6kGCr6nET1mGyfup0QNBhTg5wMyvOzgkXSB4HTFZPDRvocJDCH8vINxSsqYJVdzL2FwaMr1MoL3SZLFtgZrNUA07V2gFksmWK0Rz7o70QwuTNunlborw7G2/YqdwpNecKTFiNvH2xBgvJ+tSdB4QEx+UjB5rjIHeADT6kwZ8Qc2y5X9RoPxtlwPBNdlrfT5zyVEe8nD0XKp6/k5kh7mvA0EosFqj5n8hQk3JC5vfUotHjUsSVpYamDNEw5j/1Ysw3wtOz/HpLrH+8RFbTxd85UrpENCMx97s/0bk/ybn/QxDtQQfWgOZuLBA31hAt1ukuZaJfv+Y212z1B7o7fp/8+V5XALF4Li8ObewMgdDGvxIloOuTpslAjVN9Rdw81c/4v6ux6Z8fFibPv8xQthL3T2Sri9MgiKWw3rddE7wrrIy2ML+GajbPo4VJH2QdDHANFRZ9mKdEOJtF7Y0cA7JrsChrOop6A0VlnFaKAe//msK7R4iDth+Jt0uPdhOZpnN4qw8eKYXDPggUYo+WvkBxECpJrcJDawUaacNmmSpHYrDxGufYmfM6pfM/M9trdWdON4XVyIYNIHdT6uEe3A1B7nSHu5R7coeHv4qBylJojIGX7s1dI3Yw/a7IFAg64fJGnTpO8Npycgdzy5YTh71JOTbhb+iKnGb+tm3HQpbfTWSSTWigO1mNYSnrusBDv97TBbpVIto9eNzqhQrUoBdGIY8TW3icdQePv7gEVNmNravylVptydHwWUkdD22wPTSFlRHhop3QRTn5Rzh/5dkiurPZQEOUyDnXXIF2BJOoO4cZU6+6+OZjrITsEbp8gm1G73huCQgvS9X4czrRmqktbEBfCcS/OHacjb0JNV+wAWhgHucacS697rXgxc0xFPq3o6oqRdx8RjOhdjSFFyajDlLjZy8MZs9fGOTSVWKQ/WUFQURe8T/Ij4G5+Zg48f+X+VR9jNrtvlpEbMAfj/MJh0ItECgmVf9TVIUBpidNiuj6+9/5gXXd8Z1fXWCvryeeIr7xxkHMzC+dqzfUhGjf834pdt1p4tcie2LM1DyJPN89D2zoKDhdQPVtF11q+74cpYSsuuiCroXNPdY0NE+n+Dkbg+OWbAxCqD+FLStpdFCJ4Oz13CwvTk36a8eCXNGEdd20IWAtvuwLEE4Qc2qfuss+KMpuwHS0m3BtnXSbUDhOGM1E3RtqvegwckyoHEDhV2EaxAHXhw0yNrArSBgGRVB/BnFwjv6BwoTwOjn4dDNSGa2XIf73mGfzqNpTEFtJTfWgONJEzKDgVibu1iwjDB/nC8F48ew0H42dOA2N9sVRzOXv5FEownqqYSZCuyWkUPXPgkbevDhoO42sjYOFqRR6p9BmipmsR5jrdBbRPOlSJD50fkoIB44mfO5KEveYmqOsbBOK7CxqrJpoJLRBe9mpEitqWsNEA7avJNTv41RNdvPJEPzhaizX7KcNoftpNiZ79RpF7Sj8cA8xmy9TrpLDRDTfITHBVxPh6yEsKh1sLtYvNdTvbdUfXWrAoUyxnKZBeZaAumvQP5VysQIhN5+i4M3WWFtnoc7y+kZdYCq6/hPd7WZ1+SYCbPw2fL7aQMTSeE1/axLpHplE7F+Q3d+ZP+FX1TYKDk2Huov7cs4Y8HjmNRHFaQjfdNgoiYU6u1XdhTZr33qrqdY02XcfMR26DguhY+JV1IgDWLjZh61LX9OUf3yNWZYnk0vEq+89STL2nRRMbUaaM8wvxa2DLonXEqqp64R0w0x1jMhWaLyB8TSQ48xVk3FsXzDLRf3oBNQdx2pXkZCyOnlzGxkN9vn/WvcxmNLQKmsNWmyCsNg2mP8aetQ4R1tQgtPoL20dddNajIc7bxeK1c9IdCFjKIVlYeHw4kOKUMU29NsHUqLUYrGNK+pO4WdZYgXrkLPRZ3wUpZUVhQYOQeNaM0Pi1kXiVYqN3DP7bDutBXE4W9N/iG0V7su7aDurHCBVJuxaZmPlaGq6WDUFO8uQnckYRnFiLSQ+b53CtYuVNvolqinnpZBw04Fa1F7JWkCzQ4MVJtmjcrEBO+1uUz9fRtVxP3J6a0nZTAq56GuwO4fq1TshfsFO4Ei3YjQ4joPV2GKq9rD9NMZUPxBQlWw6PN5STaXJs03hRvv731vdL8qyBtS944bkDsLiBNvRpa6QOkoETxmmmmECmkpNGFxvN7R5GhzERAnBUvu38fqZIEwcUnUmKGYu1EFPe6Sbbsel8cZZvj//7E/3B2kQcoa/OeeD8HzuivMCZbNzbstFvnjgolhcRDTFurV9JsV2qyJAlY2+tC9fUouEq6U1vmRnF2BGyBZDYfrsEozZpLUlRBCbVB79vnWCLCu30DsmXffadaziujfqLCU4bLTxiMRoqr8Q6OlmIFbi0xuOLhZE4jH+WgumMzA2cXh4JoO2GitFLH5rnNtiepJosj1cUfzZVWs1+s7t70h0fyJdQlu9eufejzKwwpWiech7R7wWke1KII7XA+xe8624tbex2A6WOWNJ3waaJcsVK6kbllqQri++jWQK1tyWjSlNCHUvb5L5txKCI/WAkDgyb7mlVlMuZkbdXAtezijV7pbhA/XfFWIRueW3tdHqnBTxc4yHZYUNTOKbfYUhrd01StaRGsUe2CA1Vag6X1PYj8Vv+O+QLmEUl+6C+N2J9V/rjw1Eb8yM52eSPrZ8uPco63NS4U1MGgtXxnIgC9ODoebbJW1xEgTbbRLhBewaGOxw01xzxlZXu4qtLsi2J7ZzQ7TA03y2SJJ/tiJGT333YGLGtP3etN1Niu+Z50f2LEp7g6RdPUb0svkknNLjchXJnbHelbJhv6/dwWuuzPnPtUwj9e9Z/bqWGZJEJW87iYzAVcnzQpG0g0Zkzn5Osf1+rDjQelU904+tMYxHIVe/UWEEHnfmi/CJWqq488wp66kYJJ4oDh/lKxnmiUmk5xSc+XvxwQSKI0IonkD+S7fhEg4buvlmGYl7MhKdUXRr8Wy7SH82lTC8wzyxRWkryyA+e/1cWEp2d4r/x8BWfOApjqj8d4Y+r0qJfTI67Ier5rkUJS4844ziX/wjZ0AJbyoj+tW98s+pO7//ffmSZJuvdw7L9+IrjHxhetI/mqOqgpdMa8PtwLukd59eSNbVW1B0sd80U3SxEQgXODCPxzuocg17+CcYZMbDP3jISCGg21I9qr81T2nbLBVXwDj+lWTrEtlv6yErvnqLJxH1ns1lYnGccOtj50hb5u7St4Df6GZJ4nbz9BESZLK7r5gTi80vv1QUkh/eE5Hhg9brp4FyrklfEZ86eZULehQ6HxX6GHAymTpfJQrMFsDOR1n3AmwcbHKLquxhJlODmyEcS62b19zOnNHHhC69nM8gXKXYqfHoICxXTLlHiPb/";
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
  byte[] result=new byte[menu?397812:247485];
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
  Assert(Hash(result)==(menu?"48ab12488020d9801e8289cba4706ee334ab751488083127c8eaa1b0fa79f3c7":"5bf66dce75b4bf6df0649b98f587d31b7480c54da98fe3533af4ce54300529a7"));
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
  public int OutputSize{get{return Size+(Menu?398792:0);}}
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
    W(after,rec,398792);W(after,rec+4,Size);
   } else Copy(movie,0,after,Offset,movie.Length);
   Assert(Hash(after)==Updated,"Ошибка проверки изменений "+Name);
   byte[] output=Repack(raw,before,after);
   Assert(IsUpdated(output,raw),"Ошибка повторной распаковки "+Name);
   return output;
  }
  public bool IsUpdated(byte[] raw,byte[] source){
   int n=I(source,121);
   if(I(raw,121)!=n || I(raw,125+16*n)!=I(source,125+16*n))return false;
   for(int k=0;k<n;k++){
    int t=125+16*k;
    if(I(raw,t)!=I(source,t) || I(raw,t+4)!=I(source,t+4)+(k==n-1?OutputSize-Size:0))return false;
   }
   return Hash(Plain(raw,OutputSize))==Updated;
  }
 }
 public static readonly FileSpec[] All={
  new FileSpec("UI_Lobby_m.xxx","3bbeb74d5cf45d00221ac3701d65631fc72755a45791096597909c497b78aaf7",96156529,75126661,"7fee020688121699aa3cab42d724d7e18270d789c27fccb502a2dd72ce771249"),
  new FileSpec("UI_Lobby_ESC_m.xxx","3ee081f04e9e50eacfe0608a8b353e8d1d50ec1cf726f79558d10c506b865446",6611401,748158,"0f4943ef93b8338792856be18a6388e88cdb38212fe91563da5f8dd8b4369846"),
  new FileSpec("UI_FrontEnd_m.xxx",Stock,25682438,5543301,"4c5b1b69b9399cc338198bbfe8579c3fffaf5e14be99d3c29447e8c73f3bd7e2")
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
  Assert(want==New||want==V04||want==Kimi||want==Stock);
  foreach(var f in All){
   var before=Read(f.PathName);
   var cur=Hash(before);
   bool old=f.Menu && (cur==V04 || cur==Kimi);
   var orig=cur==f.Sha?before:Read(f.Backup);
   Assert(Hash(orig)==f.Sha,"Нет проверенного оригинала "+f.Name);
   if(cur!=f.Sha && !old)
    Assert(f.IsUpdated(before,orig),"Неизвестная версия "+f.Name);
   byte[] after;
   if(want==New)after=f.Build(orig);
   else if(!f.Menu || want==Stock)after=orig;
   else {
    after=cur==want?before:Read(Saved(want));
    Assert(Hash(after)==want,"Ошибка проверки прежнего меню.");
   }
   if(Hash(after)!=cur){
    Save(backups,f.Backup,orig);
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
   if(h==FoC.Kimi||h==FoC.V04)c.Visible=FoC.Has(h);
  }
 }
 public PartyForm(){
  Text="FoC · Кооператив  0.6.1";
  BackColor=ink;StartPosition=FormStartPosition.CenterScreen;
  AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
  ClientSize=new Size(582,552);MinimumSize=new Size(440,395);
  rows.AutoScroll=true;rows.Dock=DockStyle.Fill;rows.FlowDirection=FlowDirection.TopDown;rows.WrapContents=false;
  rows.Padding=new Padding(24,16,24,16);Controls.Add(rows);
  Line("FALL OF CYBERTRON    /    STEAM  12831    /    0.6.1",28,10,blue);
  Line("Кооператив  ·  Меню группы",54,21,Color.White);
  Line("Глава слева, ведущий и три места справа. Запрос лобби использует службу игры. Сетевая кампания и приглашения пока не проверены.",74,11,Color.LightSteelBlue);
  Add("Обновить меню и лобби   ·   RU / EN",FoC.New,true);
  Add("Проверить без установки",null);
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
