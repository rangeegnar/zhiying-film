# ICO is a directory followed by the unchanged PNG from the installed DSH manifest.
$ErrorActionPreference = 'Stop'
$base=Split-Path $PSScriptRoot
$front=Join-Path $base 'build/frontend'
$mf=Get-Content -Raw "$front/manifest.webmanifest"|ConvertFrom-Json
if($mf.name -cne 'DeepSeek Harness' -or $mf.short_name -cne 'DSH'){throw 'Unexpected frontend manifest'}
$entry=$mf.icons|Where-Object { $_.purpose -eq 'any' -and $_.sizes -eq '192x192' -and $_.src -eq 'icon-192.png' }
if(!$entry){throw 'Missing stock icon'}
$png=[IO.File]::ReadAllBytes("$front/icon-192.png")
if([Convert]::ToHexString($png[0..7]) -ne '89504E470D0A1A0A'){throw 'Not a PNG'}
$ms=[IO.MemoryStream]::new()
$bw=[IO.BinaryWriter]::new($ms)
try{
    $bw.Write([byte[]](0,0,1,0,1,0,192,192,0,0,1,0,32,0))
    $bw.Write([int]$png.Length)
    $bw.Write([int]22)
    $bw.Write($png)
    $bw.Flush()
    [IO.File]::WriteAllBytes("$base/build/dsh-stock.ico",$ms.ToArray())
}finally{$bw.Dispose();$ms.Dispose()}
