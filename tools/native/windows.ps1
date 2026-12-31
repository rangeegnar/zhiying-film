# Bootstrap from a clean Windows x64 host. No Python, WSL, or global npm required.
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Native Film needs Windows x64' }
$root = Join-Path $PWD 'cache\native'
$pin = (Get-Content -Raw "$PSScriptRoot\manifest.json" | ConvertFrom-Json).'win32-x64'.'python.tgz'
$base = Join-Path $root ('py-' + $pin[1].Substring(0,16))
$py = Join-Path $base 'python\python.exe'
if (!(Test-Path -LiteralPath $py)) {
  if ($args -contains '--doctor') { throw 'Run start.cmd --setup first' }
  $dir = Join-Path $root 'downloads'
  [IO.Directory]::CreateDirectory($dir) | Out-Null
  $file = Join-Path $dir 'win32-x64-python.tgz'
  if (!(Test-Path -LiteralPath $file) -or (Get-FileHash -LiteralPath $file).Hash -ne $pin[1]) {
    & "$env:SystemRoot\System32\curl.exe" -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 -o $file $pin[0]
    if ($LASTEXITCODE -or (Get-FileHash -LiteralPath $file).Hash -ne $pin[1]) { throw 'Python archive verification failed' }
  }
  $stage = Join-Path $root ([Guid]::NewGuid().ToString('N'))
  [IO.Directory]::CreateDirectory($stage) | Out-Null
  & "$env:SystemRoot\System32\tar.exe" -xzf $file -C $stage
  if ($LASTEXITCODE -or !(Test-Path "$stage\python\python.exe")) { throw 'Python extraction failed' }
  [IO.Directory]::Move($stage,$base)
}
& $py -I -B -X utf8 -u "$PSScriptRoot\bootstrap.py" win32-x64 @args
exit $LASTEXITCODE
