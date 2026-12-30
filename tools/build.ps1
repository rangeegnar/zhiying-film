param([string]$Label='candidate')
$ErrorActionPreference='Stop'
if($Label -notmatch '^[a-z0-9_-]+$'){throw 'Label'}
Set-Location (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force build,dist |Out-Null
& "$PSScriptRoot/stock-icon.ps1"
$base=(Get-Location).Path
$root="$base\build\$Label";if(Test-Path $root){throw 'New label required'}
mkdir $root|Out-Null
Copy-Item cache/electron/* -Destination $root -Recurse
Rename-Item "$root\electron.exe" DeepSeekHarness.exe
Remove-Item -LiteralPath "$root\resources\default_app.asar"
$bin="$root\DeepSeekHarness.exe"
& tools/vendor/node_modules/rcedit/bin/rcedit-x64.exe $bin --set-version-string ProductName "DeepSeek Harness" --set-version-string FileDescription "DeepSeek Harness" --set-version-string CompanyName "Local Film integration" --set-version-string InternalName DeepSeekHarness --set-icon build/dsh-stock.ico --set-version-string OriginalFilename DeepSeekHarness.exe --set-product-version 0.1.6.0 --set-file-version 0.1.6.0
if ($LASTEXITCODE) {throw "resource editor $LASTEXITCODE"}
Copy-Item app,host -Destination "$root\resources" -Recurse
mkdir "$root\resources\build" |Out-Null
Copy-Item build/frontend -Destination "$root\resources\build" -Recurse
foreach($name in 'montage','plugins','engine','runtime'){
 $file="build\$name.tgz"
 $output="$root\resources\build\$name.tgz"
 if((Get-FileHash -LiteralPath $file).Hash.ToLower() -ne (gc -Raw host/archives.json|ConvertFrom-Json).$name){throw $name}
 New-Item -ItemType HardLink -Path $output -Target (Resolve-Path $file).Path|Out-Null
}
Copy-Item LICENSE -Destination "$root\LICENSE.zhiying.txt"
Copy-Item THIRD_PARTY_NOTICES.md "$root\"
$manifest=Get-ChildItem $root -File -Recurse|Sort-Object FullName|ForEach-Object{(Get-FileHash -LiteralPath $_.FullName).Hash.ToLower()+'  '+[io.path]::GetRelativePath($root,$_.FullName)}
Set-Content -LiteralPath "$root\install.sha256" -Value $manifest -Encoding utf8NoBOM
$csc='C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /codepage:65001 /target:winexe /win32icon:build\dsh-stock.ico /platform:x64 /optimize+ /out:build\setup-stub.exe /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:Microsoft.CSharp.dll tools\Setup.cs
if($LASTEXITCODE){throw 'compile'}
$zip="$base\build\$Label.zip"
$stream=[IO.File]::Create($zip)
$arc=[IO.Compression.ZipArchive]::new($stream,1,$false,[Text.Encoding]::UTF8)
try{
  foreach($f in Get-ChildItem $root -Recurse -File){
    $p=[IO.Path]::GetRelativePath($root,$f.FullName).Replace('\','/')
    $method=if($p.EndsWith('.tgz')){[IO.Compression.CompressionLevel]::NoCompression}else{[IO.Compression.CompressionLevel]::Fastest}
    [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($arc,$f.FullName,$p,$method)|Out-Null
  }
}finally{$arc.Dispose();$stream.Dispose()}
$exe="$base\dist\DSH-0.1.6-win-x64-Setup.exe"
if(Test-Path $exe){throw 'Save previous installer first'}
$out=[IO.File]::Open($exe,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
try{
 foreach($file in 'build/setup-stub.exe',$zip){
    $inputFile=[IO.File]::OpenRead((Resolve-Path $file).Path)
    try{$inputFile.CopyTo($out)}finally{$inputFile.Dispose()}
 }
 $out.Write([BitConverter]::GetBytes([long](Get-Item $zip).Length))
 $out.Write([Convert]::FromHexString((Get-FileHash $zip).Hash))
}finally{$out.Dispose()}
(Get-FileHash $exe).Hash.ToLower()+'  '+(Split-Path $exe -Leaf)|Set-Content "$exe.sha256"
Get-Item $exe|Select-Object Name,Length
Get-Content "$exe.sha256"
