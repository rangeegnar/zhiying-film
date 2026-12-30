#!/usr/bin/env bash
# Read trusted local inputs only. This script does not install or modify upstream code.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd)
out=$root/build
om=$(realpath "${MONTAGE:?Set MONTAGE to the OpenMontage checkout}")
runner=$(realpath "${DSH_RUNNER:?Set DSH_RUNNER to the DSH installation prefix}")
share=${XDG_DATA_HOME:-"$HOME/.local/share"}
src="$om/.local-setup"
frontend="$runner/node_modules/@deepseek-ai/dsh-web-frontend/dist"
ref=cdf36a075870201b164c1d865c00dbf7243c9ac0
git -C "$om" cat-file -e "$ref^{commit}"
for f in "$frontend/index.html" "$runner/node_modules/.bin/dsh" "$src/node/bin/node" \
    "$src"/bin/{ffmpeg,ffprobe,chrome,hyperframes} "$src"/{npm,lib,cache/npm/_npx} \
    "$om/.venv/bin/python" "$om/remotion-composer/node_modules" \
    "$share/uv/python/cpython-3.11.18-linux-x86_64-gnu/bin/python3.11" "$share/mon5-tools"; do
  [[ -e "$f" ]] || { echo "Missing: $f" >&2; exit 1; }
done
mkdir -p "$out"
for name in frontend montage.tgz runtime.tgz engine.tgz; do
  [[ ! -e "$out/$name" ]] || { echo "Preserve or move build/$name before rebuilding." >&2; exit 1; }
done
tmp=$(mktemp -d "$out/.pack-XXXXXXXX")
zipper=(gzip -3)
if command -v pigz >/dev/null; then zipper=(pigz -3 -p 4); fi
cp -a "$frontend" "$tmp/frontend"
git -C "$om" archive --format=tar "$ref" | "${zipper[@]}" > "$tmp/montage.tgz"
tar --exclude='node_modules/.package-lock.json' -cf - -C "$src" node -C "$runner" node_modules \
  | "${zipper[@]}" > "$tmp/runtime.tgz"
tar --exclude='__pycache__' --exclude='*.pyc' --exclude='*/.env*' --exclude='*/.npmrc' \
  --exclude='node_modules/.cache' -cf - -C "$om" .venv remotion-composer/node_modules \
  .local-setup/{bin,npm,lib,cache/npm/_npx} -C "$share" uv/python/cpython-3.11.18-linux-x86_64-gnu mon5-tools \
  | "${zipper[@]}" > "$tmp/engine.tgz"
mv -n "$tmp"/{frontend,montage.tgz,runtime.tgz,engine.tgz} "$out/"
rmdir "$tmp"
cd "$root"
python3 -I -B tools/prepare.py
