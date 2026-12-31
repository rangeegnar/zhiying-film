#!/bin/bash
set -eo pipefail
export FILM_ENGINE_ROOT="$PWD"
source ./.local-setup/env.sh
export PATH="/opt/run/node/bin:/opt/run/node_modules/.bin:$PATH"
export DSH_TELEMETRY_MODE=DISABLED CHATECNU_API_KEY=local-gateway
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2
export LANG=C.UTF-8 LANGUAGE=zh_CN:zh
# Compose a per-process overlay. Never write into the user's DSH profile.
patch=$(mktemp --suffix=.yml /tmp/film-desktop.XXXXXXXX)
cat /opt/zhiying/desktop.yml > "$patch"
addons="$HOME/.dsh/local-plugins"
register() {
  [[ -f "$addons/$2" ]] || return 0
  printf '\n- insert:\n    - id: %s\n      name: %s\n' "$1" "$addons/$2" >> "$patch"
}
if [[ ${FILM_DESIGN:-1} == 1 ]]; then register ecnu-design dsh-ecnu-design/host.js; fi
if [[ ${FILM_INTRO:-1} == 1 ]]; then register ecnu-intro dsh-ecnu-intro/lib/index.js; fi
exec dsh web --patch "$patch" --no-open --host 127.0.0.1 --port 30791
