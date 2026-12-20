$src = [IO.File]::ReadAllText((Join-Path $PWD 'FoC-Party-UI-0.6.4.cs')).Replace("`r`n","`n").TrimEnd()+"`n"
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$ErrorActionPreference='Stop'
$root='C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$refs=[Microsoft.CodeAnalysis.MetadataReference[]]@('mscorlib','System','System.Core','System.Windows.Forms','System.Drawing','System.IO.Compression' | ForEach-Object {[Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile("$root\$_.dll")})
$tree=[Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText($src)
$opt=[Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::WindowsApplication).WithOptimizationLevel([Microsoft.CodeAnalysis.OptimizationLevel]::Release).WithDeterministic($true).WithPlatform([Microsoft.CodeAnalysis.Platform]::X64)
$c=[Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create('FoC-Party-UI-0.6.4',[Microsoft.CodeAnalysis.SyntaxTree[]]@($tree),$refs,$opt)
$stream=[IO.MemoryStream]::new()
$resources=$c.CreateDefaultWin32Resources($true,$false,$null,$null)
$result=$c.Emit($stream,$null,$null,$resources)
$result.Diagnostics | ForEach-Object {$_.ToString()}
if(!$result.Success){throw 'build failed'}
$exe=$stream.ToArray()
$hash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($exe))
"SIZE=$($exe.Length) SHA256=$hash"
if ($hash -ne '1562B7103897975CE7A2FAF0FE6150D484D7E6BCE348EBC46530F7CC06472CED' -or $exe.Length -ne 79872) {throw 'Different build. Check Roslyn version and source bytes.'}
$destination=Join-Path $PWD 'FoC-Party-UI-0.6.4.exe'
$stream=[IO.File]::Open($destination,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
try{$stream.Write($exe,0,$exe.Length);$stream.Flush($true)} finally {$stream.Dispose()}
if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $hash){throw 'File readback failed'}
$destination
