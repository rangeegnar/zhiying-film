#!/bin/bash
set -eu
cd "$(dirname "$0")/../Resources"
export PATH="$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! docker info >/dev/null 2>&1; then
 osascript -e 'display alert "请先启动 Docker Desktop" message "Film 使用本机的 Linux 视频引擎。请启动 Docker 后重新打开。"'
 exit 1
fi
exec "$PWD/Electron.app/Contents/MacOS/Electron" "$PWD/film/app"
