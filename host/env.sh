# Loaded inside the private Linux workspace, never on the Windows host.
export VIRTUAL_ENV=/home/film/mon5/.venv
tools=/home/film/mon5/.local-setup
export PATH="$tools/bin:$VIRTUAL_ENV/bin:$HOME/.local/share/mon5-tools/unzip-6.0-29ubuntu1/usr/bin:$PATH"
export LD_LIBRARY_PATH="$tools/lib/usr/lib/x86_64-linux-gnu"
export FONTCONFIG_FILE="$tools/fonts.conf"
export npm_config_cache="$tools/cache/npm"
# OpenMontage uses npx, which checks prefix/bin before consulting registry metadata.
export npm_config_prefix="$tools"
export npm_config_offline=true
export npm_config_audit=false npm_config_fund=false npm_config_update_notifier=false
export HYPERFRAMES_BROWSER_PATH="$tools/bin/chrome"
export HYPERFRAMES_FFMPEG_PATH="$tools/bin/ffmpeg" HYPERFRAMES_FFPROBE_PATH="$tools/bin/ffprobe"
export HYPERFRAMES_TELEMETRY_DISABLED=1 HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1
export HYPERFRAMES_NO_AUTO_INSTALL=1 HYPERFRAMES_NO_OPTIONAL_INSTALL=1 HYPERFRAMES_NO_CAPTURE_DOTENV=1
export HYPERFRAMES_NO_ORPHAN_CLEANUP=1 HYPERFRAMES_NO_WARM_CHECK=1
export HYPERFRAMES_CHROME_ENV_PASSTHROUGH=LD_LIBRARY_PATH,FONTCONFIG_FILE
export REMOTION_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
unset tools
