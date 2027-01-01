#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
usage() { echo 'Usage: bash start.sh [--native | --bubblewrap (Linux) | --docker (macOS)] [--setup | --doctor | --smoke | --verify | --help]'; }
case "$(uname -s):$(uname -m)" in
  Linux:x86_64) target=linux-x64 ;;
  Darwin:x86_64) target=darwin-x64 ;;
  Darwin:arm64) target=darwin-arm64 ;;
  *) echo '需要 Linux x64、macOS Intel / Apple Silicon，或在 Windows x64 使用 start.cmd。' >&2; exit 1 ;;
esac

runner=tools/native/posix.sh
case ${1:-} in
  --native) shift ;;
  --bubblewrap)
    [[ $target == linux-x64 ]] || { usage; exit 2; }
    runner=tools/bootstrap/linux.sh
    shift ;;
  --docker)
    [[ $target == darwin-* ]] || { usage; exit 2; }
    runner=tools/bootstrap/macos.sh
    shift ;;
  *)
    # Do not silently switch users with a legacy workspace to an empty profile.
    if [[ $target == linux-x64 && ( -e build/.clone.json || -e host/archives.json || -e film-library.txt ||
          -d "$HOME/.local/share/zhiying-film/user" ) ]]; then
      runner=tools/bootstrap/linux.sh
      echo '保留现有 Linux 工作区。独立原生环境请显式使用 --native。' >&2
    fi ;;
esac
if (( $# > 1 )); then usage; exit 2; fi
case ${1:-} in
  --help) usage; exit 0 ;;
  ''|--setup|--doctor) ;;
  --verify|--smoke) [[ $runner == tools/native/posix.sh ]] || { usage; exit 2; } ;;
  *) usage; exit 2 ;;
esac
if [[ $target == linux-x64 && $# == 0 && -z ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
  echo '请在图形桌面运行；仅安装依赖请加 --setup。' >&2
  exit 1
fi
exec bash "$runner" "$target" "$@"
