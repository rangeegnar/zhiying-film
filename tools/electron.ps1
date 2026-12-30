#Requires -Version 7.0
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force cache | Out-Null
$zip='cache\electron-v45.8.3-win32-x64.zip'
$sha='ecd177071a451c969516cc945187ea1c9dcd5c95804c852081e8d36a994c7600'
if(Test-Path cache\electron){throw 'Move the existing cache/electron directory first.'}
if(!(Test-Path -LiteralPath $zip)){
    Invoke-WebRequest 'https://github.com/electron/electron/releases/download/v45.8.3/electron-v45.8.3-win32-x64.zip' -OutFile $zip
}
if((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $sha){throw 'Electron archive SHA-256 mismatch.'}
Expand-Archive -LiteralPath $zip -DestinationPath cache\electron
Get-Item cache\electron\electron.exe | Select-Object Name,Length
