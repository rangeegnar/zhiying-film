#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
die(){ printf '\n安装未完成：%s\n' "$1" >&2;exit 1; }
[ "$(uname -s)" = Darwin ] || die "请在 macOS 上运行"
case "$(uname -m)" in
 arm64) shellzip=arm64.zip;;
 x86_64) shellzip=x64.zip;;
 *) die "需要 Apple Silicon 或 Intel Mac";;
esac
command -v docker >/dev/null || die "请先安装 Docker Desktop。视频引擎需要 Linux/amd64 容器。"
docker info >/dev/null 2>&1 || die "请先启动 Docker Desktop。"
echo 'DeepSeek Harness · Film 0.1.7  本地集成版'
echo '软件安装到所选目录的 DSH Film.app；项目目录保存原件副本、分镜、配音、工程和成片。'
echo '运行时与设置使用独立 Docker 卷 dsh-film-storage，不会修改原生 Harness。'
parent=$(osascript -e 'POSIX path of (choose folder with prompt "选择软件安装目录（将创建 DSH Film.app）" default location (path to applications folder))')
lib=$(osascript -e 'POSIX path of (choose folder with prompt "选择独立的空文件夹或已有 DSH 项目库；保存附件、脚本和成片" default location (path to documents folder))')
parent=$(cd "$parent" && pwd -P)
lib=$(cd "$lib" && pwd -P)
app="$parent/DSH Film.app"
case "$app$lib" in *','*|*$'\n'*)die "目录不能含逗号或换行符";;esac
case "$app/" in "$lib/"*)die "请将项目和软件分开放置";;esac
[ ! -e "$app" ] && [ ! -L "$app" ] || die "安装目录已有 DSH Film.app，请改选其他位置。"
[ "$lib" != "/" ] && [ "$lib" != "$HOME" ] || die "请使用独立的项目目录。"
marker="$lib/.dsh-film-library"
if [ -n "$(find "$lib" -mindepth 1 -maxdepth 1 ! -name .DS_Store -print -quit)" ];then
 [ -f "$marker" ] && [ ! -L "$marker" ] && [ "$(cat "$marker")" = 'DSH Film projects v1' ] || die "请另选空文件夹；已保留原目录。"
fi
if [ "$(docker image inspect --format '{{.Architecture}}' python:3.11 2>/dev/null || true)" != amd64 ];then
 echo '准备 x86_64 运行环境，Apple Silicon 需要启用 Docker 的 amd64 模拟。'
 docker pull --platform linux/amd64 python:3.11
fi
tmp=$(mktemp -d "$parent/.DSH-Install.XXXXXXXX")
bundle="$tmp/DSH Film.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
res="$bundle/Contents/Resources"
ditto -x -k "$shellzip" "$res"
test -x "$res/Electron.app/Contents/MacOS/Electron" || die "客户端解压失败"
ditto resources "$res/film"
if [ ! -f "$marker" ];then printf 'DSH Film projects v1\n' > "$marker";fi
printf '%s\n' "$lib" > "$res/film/film-library.txt"
cp launch-mac.sh "$bundle/Contents/MacOS/DSH"
chmod 755 "$bundle/Contents/MacOS/DSH"
cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>DSH</string>
<key>CFBundleIdentifier</key><string>local.dsh.film.desktop</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleName</key><string>DSH Film</string>
<key>CFBundleVersion</key><string>17</string>
<key>CFBundleShortVersionString</key><string>0.1.7</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
plutil -lint "$bundle/Contents/Info.plist"
mv -n "$bundle" "$app"
rmdir "$tmp"
echo "软件：$app"
echo "资料：$lib"
open "$parent"
