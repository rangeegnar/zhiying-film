#!/bin/bash
# Online native installer; payload contains first-party sources, not a VM image.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
version=BUILD_ID
case "$(uname -s)" in
  Darwin)
    target="$HOME/Applications/DSH Film $version.app"
    app="$target/Contents/Resources/film"
    launch="$target/Contents/MacOS/DSH"
    ;;
  Linux)
    target="$HOME/.local/share/zhiying-film/native-$version"
    app="$target/film"
    launch="$target/start"
    ;;
  *) exit 2 ;;
esac
[[ ! -e "$target" && ! -L "$target" ]] || { echo "Already installed: $target"; exit 1; }
mkdir -p "$(dirname "$target")"
mkdir "$target"
mkdir -p "$app" "$(dirname "$launch")"
if [[ $(uname -s) == Darwin ]]; then
  /usr/bin/ditto -x -k film.zip "$app"
  cat > "$launch" <<'SH'
#!/bin/bash
exec /bin/bash "$(dirname "$0")/../Resources/film/start.sh" "$@"
SH
  cat > "$target/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>cn.zhiying.film.native</string>
<key>CFBundleExecutable</key><string>DSH</string>
<key>CFBundleName</key><string>DSH Film</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
XML
else
  unzip -q film.zip -d "$app"
  cat > "$launch" <<'SH'
#!/bin/bash
exec /bin/bash "$(dirname "$0")/film/start.sh" --native "$@"
SH
fi
chmod 755 "$launch"
echo "Installed at $target; retry with $launch --setup if interrupted."
"$launch" --setup
"$launch" --doctor
if [[ $(uname -s) == Linux ]]; then
  mkdir -p "$HOME/.local/share/applications"
  entry="$HOME/.local/share/applications/zhiying-film-$version.desktop"
  unsafe='["`$%\\]'
  [[ ! "$launch" =~ $unsafe && "$launch" != *$'\n'* ]] || exit 2
  ( set -C; printf '[Desktop Entry]\nType=Application\nName=DeepSeek Harness (Film)\nExec="%s"\nTerminal=false\n' "$launch" > "$entry" )
fi
echo 'Native setup complete.'
if [[ $* != --setup ]]; then "$launch"; fi
