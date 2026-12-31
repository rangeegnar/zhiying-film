#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=$1
mode=${2:-}
fail() { echo "$*" >&2; exit 1; }
[[ "$(uname -m)" == x86_64 && $EUID != 0 ]] || fail '请用 Linux 或 WSL 2 x64 普通用户运行'
if [[ $target == linux-x64 && $mode == '' && -z ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
  fail '需要图形桌面；只准备依赖请加 --setup。Windows 请直接运行 start.cmd。'
fi

missing=()
for t in python3 curl tar gzip dpkg-deb bwrap; do
  if ! command -v "$t" >/dev/null; then
    case "$t" in
      bwrap) missing+=(bubblewrap) ;;
      dpkg-deb) missing+=(dpkg) ;;
      *) missing+=("$t") ;;
    esac
  fi
done
if ! /usr/bin/python3 -Ic 'import yaml' 2>/dev/null; then missing+=(python3-yaml); fi
if [[ ! -f /etc/ssl/certs/ca-certificates.crt ]]; then missing+=(ca-certificates); fi
if [[ ! -d /etc/fonts ]]; then missing+=(fontconfig); fi
if [[ $target == linux-x64 ]] && command -v apt-get >/dev/null; then
  libs=$(/sbin/ldconfig -p)
  for spec in libgtk-3.so.0:libgtk-3-0 libasound.so.2:libasound2 libnss3.so:libnss3 libgbm.so.1:libgbm1 libXss.so.1:libxss1; do
    if [[ $libs != *"${spec%:*} "* ]]; then
      pkg=${spec#*:}
      if apt-cache show "${pkg}t64" >/dev/null 2>&1; then pkg="${pkg}t64"; fi
      missing+=("$pkg")
    fi
  done
fi
if (( ${#missing[@]} )); then
  echo "缺少系统依赖（Debian/Ubuntu）：${missing[*]}"
  echo "sudo apt-get update && sudo apt-get install ${missing[*]}"
  if [[ $mode == --doctor || ! -t 0 ]] || ! command -v apt-get >/dev/null; then exit 1; fi
  read -r -p '允许使用 sudo 安装上面列出的系统包吗？[y/N] ' ok
  [[ $ok == [yY] ]] || exit 1
  sudo apt-get update
  sudo apt-get install -y "${missing[@]}"
fi
/usr/bin/python3 -Ic 'import sys;sys.exit(sys.version_info < (3,11))' ||
  fail '系统 Python 需要 3.11 或更高版本，建议使用 Ubuntu 24.04+ 或 Debian 12+。'
options=()
if [[ $mode == --doctor ]]; then options+=(--doctor); fi
/usr/bin/python3 -IBu tools/bootstrap/bootstrap.py "$target" "${options[@]}"
if [[ $target == linux-x64 ]]; then
  exe="$PWD/cache/clone/linux-x64/electron"
  [[ -x $exe ]] || fail "请检查执行权限：$exe"
  libs=$(ldd "$exe")
  if [[ $libs == *'not found'* ]]; then
    echo "$libs" | grep 'not found' >&2
    fail '请安装以上 Electron 依赖，再重试。'
  fi
  if [[ -z $mode ]]; then exec "$exe" "$PWD/app"; fi
fi
