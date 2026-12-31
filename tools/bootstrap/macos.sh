#!/usr/bin/env bash
# Native Electron uses the same linux/amd64 backend as app/mac-host.cjs.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
target=$1
mode=${2:-}
cache="$PWD/cache/clone"
fail() { echo "$*" >&2; exit 1; }
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
[[ $PWD != *','* && $PWD != *$'\n'* ]] || fail '请使用不含逗号或换行的本机目录'
docker info >/dev/null 2>&1 || fail '请安装并打开 Docker Desktop，允许访问仓库和资料目录，再重试。'
if [[ $(docker image inspect --format '{{.Architecture}}' python:3.11 2>/dev/null || true) != amd64 ]]; then
  [[ $mode != --doctor ]] || fail '缺少 linux/amd64 python:3.11 镜像，请运行 --setup。'
  docker pull --platform linux/amd64 python:3.11
fi
bootstrap() {
  local access=$1
  shift
  docker run --rm --platform linux/amd64 --security-opt no-new-privileges \
    --mount "type=bind,src=$PWD,dst=/work$access" \
    --mount "type=volume,src=film-bootstrap-cache,dst=/root/.cache/zhiying-bootstrap$access" \
    -w /work python:3.11 python3 -IBu tools/bootstrap/bootstrap.py "$target" "$@"
}
if [[ $mode == --doctor ]]; then
  docker volume inspect film-bootstrap-cache >/dev/null 2>&1 || fail '尚未初始化，请运行 --setup。'
  bootstrap ',readonly' --doctor
else
  bootstrap ''
fi
archive=$(sed -n '1p' "$cache/mac-archive")
expected=$(sed -n '2p' "$cache/mac-archive")
[[ $archive == electron-v*-"$target".zip && $archive != */* ]] || fail 'Electron 平台不匹配'
dest="$cache/$target"
if [[ ! -e $dest && $mode != --doctor ]]; then
  temp=$(mktemp -d "$cache/.extract.XXXXXXXX")
  ditto -x -k "$cache/$archive" "$temp"
  [[ -x "$temp/Electron.app/Contents/MacOS/Electron" ]] || fail 'Electron 解压失败'
  printf '%s\n' "$expected" > "$temp/.sha256"
  mv "$temp" "$dest"
fi
bin="$dest/Electron.app/Contents/MacOS/Electron"
[[ -x $bin && -f "$dest/.sha256" && $(cat "$dest/.sha256") == "$expected" ]] ||
  fail "请先移走不完整或旧版目录：$dest，再运行 --setup。"
if [[ -f film-library.txt ]]; then
  lib=$(cat film-library.txt)
else
  [[ $mode != --doctor ]] || fail '还没有项目目录，请运行 --setup。'
  lib="$HOME/DSH Film/Projects"
  if [[ ! -e $lib ]]; then
    mkdir -p "$lib"
    printf 'DSH Film projects v1\n' > "$lib/.dsh-film-library"
  fi
fi
marker="$lib/.dsh-film-library"
[[ $lib == /* && $lib != *','* && $lib != *$'\n'* && ! -L $lib && -f $marker && ! -L $marker &&
   $(cat "$marker") == 'DSH Film projects v1' ]] || fail "不接管非 Film 目录：$lib，请先备份并移走该目录。"
if [[ ! -f film-library.txt ]]; then (set -C; printf '%s\n' "$lib" > film-library.txt); fi
if [[ -z $mode ]]; then exec "$bin" "$PWD/app"; fi
