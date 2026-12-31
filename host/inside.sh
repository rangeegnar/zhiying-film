#!/bin/bash
set -eo pipefail
export FILM_ENGINE_ROOT="$PWD"
source ./.local-setup/env.sh
export PATH="/opt/run/node/bin:/opt/run/node_modules/.bin:$PATH"
export DSH_TELEMETRY_MODE=DISABLED CHATECNU_API_KEY=local-gateway
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2
export LANG=C.UTF-8 LANGUAGE=zh_CN:zh
exec dsh web --patch /opt/zhiying/desktop.yml --no-open --host 127.0.0.1 --port 30791
