#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
usage() { echo 'Usage: bash start.sh [--setup | --doctor | --help]'; }
if (( $# > 1 )); then usage; exit 2; fi
case ${1:-} in
  --help) usage; exit 0 ;;
  ''|--setup|--doctor) ;;
  *) usage; exit 2 ;;
esac
case "$(uname -s):$(uname -m)" in
  Linux:x86_64) exec bash tools/bootstrap/linux.sh linux-x64 "$@" ;;
  Darwin:x86_64) exec bash tools/bootstrap/macos.sh darwin-x64 "$@" ;;
  Darwin:arm64) exec bash tools/bootstrap/macos.sh darwin-arm64 "$@" ;;
  *) echo '需要 Linux x64、macOS Intel / Apple Silicon，或在 Windows x64 使用 start.cmd。' >&2; exit 1 ;;
esac
