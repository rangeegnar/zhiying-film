#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
target=$1; shift
case $target in
  darwin-arm64) arch=aarch64; sha=4b206adc9ae9d1e0cb8047e46321f441a1161f5aa894b9ec4a9aa2a48b7b120b ;;
  darwin-x64) arch=x86_64; sha=e4d5c8d75b214febac5924dc5435dad1ec76026c0c7ce3d05615436a0a1c4386 ;;
  linux-x64) arch=x86_64; sha=b1b490d2bd4345cf064f50dbaca19ada9a98b226beb8f3c2a17d39196c1e080a ;;
  *) exit 2 ;;
esac
root="$PWD/cache/native"
base="$root/py-${sha:0:16}"
py="$base/python/bin/python3.11"
if [[ ! -x $py ]]; then
  [[ $* != *--doctor* ]] || { echo 'Run bash start.sh --setup first' >&2; exit 1; }
  mkdir -p "$root/downloads"
  file="$root/downloads/$target-python.tgz"
  abi=apple-darwin
  sum=(shasum -a 256)
  if [[ $target == linux-x64 ]]; then abi=unknown-linux-gnu; sum=(sha256sum); fi
  verify() { [[ -f $file && $("${sum[@]}" "$file" | cut -d' ' -f1) == "$sha" ]]; }
  if ! verify; then
    /usr/bin/curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 -o "$file" \
      "https://releases.astral.sh/github/python-build-standalone/releases/download/20261211/cpython-3.11.18%2B20261211-$arch-$abi-install_only_stripped.tar.gz"
    verify || { echo 'Python archive verification failed' >&2; exit 1; }
  fi
  stage=$(mktemp -d "$root/.stage-XXXXXXXX")
  /usr/bin/tar -xzf "$file" -C "$stage"
  [[ ! -e $base && -x $stage/python/bin/python3.11 ]]
  mv "$stage" "$base"
fi
exec "$py" -I -B -X utf8 -u tools/native/bootstrap.py "$target" "$@"
