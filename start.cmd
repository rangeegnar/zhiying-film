@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if /i "%~1"=="--wsl" goto legacy
if /i "%~1"=="--help" goto usage
if not "%~2"=="" goto usage
if "%~1"=="" goto native
if /i "%~1"=="--setup" goto native
if /i "%~1"=="--doctor" goto native
if /i "%~1"=="--verify" goto native
if /i "%~1"=="--smoke" goto native
goto usage

:native
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%CD%\tools\native\windows.ps1" %~1
if errorlevel 1 goto fail
exit /b 0

:legacy
shift
if not "%~2"=="" goto usage
if /i "%~1"=="--help" goto usage
if not "%~1"=="" if not "%~1"=="--setup" if not "%~1"=="--doctor" goto usage
if not "%PROCESSOR_ARCHITECTURE%"=="AMD64" (
  echo This desktop needs Windows x64. See BUILDING.md.
  goto fail
)
if not exist "%SystemRoot%\System32\wsl.exe" goto nowSL
"%SystemRoot%\System32\wsl.exe" -d Ubuntu --cd "%CD%" --exec /bin/bash -c "test -r tools/bootstrap/linux.sh"
if errorlevel 1 goto nowSL
"%SystemRoot%\System32\wsl.exe" -d Ubuntu --cd "%CD%" --exec /bin/bash tools/bootstrap/linux.sh win32-x64 %~1
if errorlevel 1 goto fail
if not "%~1"=="" exit /b 0
start "" "%CD%\cache\clone\win32-x64\electron.exe" "%CD%\app" --film-wsl
exit /b %errorlevel%

:nowSL
echo Install WSL 2 Ubuntu first: wsl --install -d Ubuntu
echo Restart if prompted, open Ubuntu, create a normal user, then retry.
echo Use a local drive, not a network path. See BUILDING.md.
:fail
if "%~1"=="" pause
exit /b 1
:usage
echo Usage: start.cmd [--setup ^| --doctor ^| --verify ^| --smoke ^| --help]
echo Legacy: start.cmd --wsl [--setup ^| --doctor]
if /i "%~1"=="--help" exit /b 0
exit /b 2
