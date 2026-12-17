#!/usr/bin/env bash
# Render the six hero stills at 1920x1080 (resumable: skips stills that already exist).
# usage: scripts/stills.sh [samples] [time_limit_s]      env FORCE=1 to re-render everything
set -u
PY=${PY:-/home/user/.venv-blender/bin/python}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SPP=${1:-64}; TL=${2:-570}
OUT="$ROOT/renders/stills"; mkdir -p "$OUT"
for spec in approach garden_glass living_out kitchen primary_bed dusk_exterior:dusk; do
  cam=${spec%%:*}; light=""; [[ "$spec" == *:dusk ]] && light="--light dusk"
  f="$OUT/$cam.png"
  if [[ -s "$f" && -z "${FORCE:-}" ]]; then echo "skip $cam"; continue; fi
  "$PY" "$ROOT/scripts/render.py" --camera "$cam" --res 1920x1080 --samples "$SPP" --noise 0.01 \
        --time-limit "$TL" $light --out "$f" 2>&1 | grep -E "^rendered|Error|Traceback"
done
echo STILLS_DONE
