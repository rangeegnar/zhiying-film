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
    launch="$target/Contents/MacOS/DSH"
    app="$target/Contents/Resources/film"
    relative='../Resources/film'
    extract=(/usr/bin/ditto -x -k film.zip)
    ;;
  Linux)
    target="$HOME/.local/share/zhiying-film/native-$version"
    app="$target/film"
    launch="$target/start"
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
[[ ! -e "$target" && ! -L "$target" ]] || { echo "Already installed: $target"; exit 1; }
mkdir -p "$(dirname "$target")"
mkdir "$target"
mkdir -p "$app" "$(dirname "$launch")"
"${extract[@]}" "$app"
if [[ $system == Darwin ]]; then
  cat > "$target/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>cn.zhiying.film.native</string>
<key>CFBundleExecutable</key><string>DSH</string>
<key>CFBundleName</key><string>DSH Film</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
XML
fi
printf '#!/bin/bash\nexec /bin/bash "$(dirname "$0")/%s/start.sh" --native "$@"\n' "$relative" > "$launch"
chmod 755 "$launch"
echo "Installed at $target; retry with $launch --setup if interrupted."
"$launch" --setup
"$launch" --doctor
if [[ $system == Linux ]]; then
  mkdir -p "$HOME/.local/share/applications"
  entry="$HOME/.local/share/applications/zhiying-film-$version.desktop"
  unsafe='["`$%\\]'
  [[ ! "$launch" =~ $unsafe && "$launch" != *$'\n'* ]] || exit 2
  ( set -C; printf '[Desktop Entry]\nType=Application\nName=DeepSeek Harness (Film)\nExec="%s"\nTerminal=false\n' "$launch" > "$entry" )
fi
echo 'Native setup complete.'
if [[ $* != --setup ]]; then "$launch"; fi
