#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
usage() { echo 'Usage: bash start.sh [--native (Linux) | --docker (macOS)] [--setup | --doctor | --smoke | --verify | --help]'; }
mac=tools/native/posix.sh
if [[ ${1:-} == --native && $(uname -sm) == 'Linux x86_64' ]]; then
  shift
  exec bash tools/native/posix.sh linux-x64 "$@"
fi
if [[ ${1:-} == --docker && $(uname -s) == Darwin ]]; then
  mac=tools/bootstrap/macos.sh
  shift
fi
if (( $# > 1 )); then usage; exit 2; fi
case ${1:-} in
  --help) usage; exit 0 ;;
  ''|--setup|--doctor) ;;
  --verify|--smoke) [[ $(uname -s) == Darwin && $mac == tools/native/posix.sh ]] || { usage; exit 2; } ;;
  *) usage; exit 2 ;;
esac
case "$(uname -s):$(uname -m)" in
  Linux:x86_64) exec bash tools/bootstrap/linux.sh linux-x64 "$@" ;;
  Darwin:x86_64) exec bash "$mac" darwin-x64 "$@" ;;
  Darwin:arm64) exec bash "$mac" darwin-arm64 "$@" ;;
  *) echo '需要 Linux x64、macOS Intel / Apple Silicon，或在 Windows x64 使用 start.cmd。' >&2; exit 1 ;;
esac
