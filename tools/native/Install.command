#!/bin/bash
# Online native installer; payload contains first-party sources, not a VM image.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
version=BUILD_ID
system=$(uname -s)
[[ -f film.zip ]] || { echo "Missing film.zip; extract the whole installer first." >&2; exit 1; }
case "$system" in
  Darwin)
    target="$HOME/Applications/DSH Film $version.app"
    launch=Contents/MacOS/DSH
    app=Contents/Resources/film
    relative='../Resources/film'
    extract=(/usr/bin/ditto -x -k film.zip)
    ;;
  Linux)
    target="$HOME/.local/share/zhiying-film/native-$version"
    app=film
    launch=start
    relative='film'
    # Resolve prerequisites before reserving a version-specific install path.
    if command -v unzip >/dev/null; then
      extract=(unzip -q film.zip -d)
    elif command -v python3 >/dev/null; then
      extract=(python3 -IB -m zipfile -e film.zip)
    else
      echo "Install unzip and retry. No files have been installed." >&2
      exit 1
    fi
    ;;
  *) exit 2 ;;
esac
if [[ -e $target || -L $target ]]; then
  echo "Destination already exists; nothing was replaced: $target" >&2
  if [[ ! -L $target && -d "$target/$app/.install-pending" ]]; then
    printf 'To finish your interrupted install, run: %q --setup\n' "$target/$launch" >&2
  fi
  exit 1
fi

# Validate in a private sibling. No final path or venv exists during extraction.
parent=$(dirname "$target")
mkdir -p "$parent"
stage=$(mktemp -d "$parent/.film-stage.XXXXXXXX")
[[ $stage == "$parent/.film-stage."???????? && -d $stage && ! -L $stage ]] || exit 1
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/$app" "$(dirname "$stage/$launch")"
"${extract[@]}" "$stage/$app"
script="$stage/$app/start.sh"
[[ -f $script && -s $script && ! -L $script ]] || { echo 'Invalid film.zip: missing start.sh' >&2; exit 1; }
/bin/bash -n "$script"
if [[ $system == Darwin ]]; then
  cat > "$stage/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>cn.zhiying.film.native</string>
<key>CFBundleExecutable</key><string>DSH</string>
<key>CFBundleName</key><string>DSH Film</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
XML
fi
# First install and recovery use the same launcher in the final location.
# Never resume by executing an arbitrary pre-existing destination from this installer.
mkdir "$stage/$app/.install-pending"
printf '#!/bin/bash\napp=%s\n' "$relative" > "$stage/$launch"
cat >> "$stage/$launch" <<'SH'
set -euo pipefail
cd "$(dirname "$0")"
if [[ -d "$app/.install-pending" && ( $# == 0 || ( $# == 1 && ${1:-} == --setup ) ) ]]; then
  umask 077
  /bin/bash "$app/start.sh" --native --setup
  /bin/bash "$app/start.sh" --native --doctor
  if [[ $app == film ]]; then
    mkdir -p "$HOME/.local/share/applications"
    entry="$HOME/.local/share/applications/zhiying-film-BUILD_ID.desktop"
    unsafe='["`$%\\]'
    [[ ! "$PWD" =~ $unsafe && "$PWD" != *$'\n'* ]] || exit 2
    [[ ! -e $entry && ! -L $entry ]] || { echo "Menu entry already exists: $entry" >&2; exit 1; }
    ( set -C; printf '[Desktop Entry]\nType=Application\nName=DeepSeek Harness (Film)\nExec="%s"\nTerminal=false\n' "$PWD/start" > "$entry" )
  fi
  rmdir "$app/.install-pending"
  if (( $# )); then exit 0; fi
fi
exec /bin/bash "$app/start.sh" --native "$@"
SH
chmod 755 "$stage/$launch"

# mkdir is the exclusive claim, even if another installer won during extraction.
mkdir "$target"
if [[ $system == Darwin ]]; then
  mv "$stage/Contents" "$target/"
else
  mv "$stage/film" "$stage/start" "$target/"
fi
rmdir "$stage"
trap - EXIT
printf 'If interrupted, finish setup with: %q --setup\n' "$target/$launch"
"$target/$launch" --setup
echo 'Native setup complete.'
if [[ $* != --setup ]]; then "$target/$launch"; fi
