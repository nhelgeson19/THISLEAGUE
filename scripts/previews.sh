#!/usr/bin/env bash
# Render the standard preview set for a phase: 4 perspective cams + top (roof hidden) + elevation.
# usage: scripts/previews.sh <phase_dir_name> [samples] [cams...]
set -u
PY=${PY:-/home/user/.venv-blender/bin/python}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/renders/previews/$1"; shift
SPP=${1:-24}; shift || true
CAMS=${*:-"approach garden_glass living_out kitchen"}
mkdir -p "$OUT"
for c in $CAMS; do
  "$PY" "$ROOT/scripts/render.py" --camera "$c" --res 640x360 --samples "$SPP" --out "$OUT/$c.png" 2>&1 | grep -E "^rendered|Error|error" 
done
"$PY" "$ROOT/scripts/render.py" --camera top --res 720x720 --samples 16 --hide roof,ceilings --out "$OUT/top_noroof.png" 2>&1 | grep -E "^rendered|Error"
"$PY" "$ROOT/scripts/render.py" --camera elev_north --res 640x360 --samples 16 --hide street --out "$OUT/elev_north.png" 2>&1 | grep -E "^rendered|Error"
echo PREVIEWS_DONE
