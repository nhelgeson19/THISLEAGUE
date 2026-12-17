#!/usr/bin/env bash
# Render the camera tour into renders/tour/frames (resumable: existing frames are skipped), then
# encode an H.264 MP4. Rebuild scene/tour.blend first with scripts/build_tour.py.
# Resolution, samples, light-path limits and noise threshold default to spec['tour']['render'].
# usage: scripts/tour.sh [res WxH] [samples] [first-last] [chunk]     e.g. scripts/tour.sh 960x540 8
set -u
PY=${PY:-/home/user/.venv-blender/bin/python}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tour() { "$PY" -c "import json;t=json.load(open('$ROOT/spec/house.json'))['tour'];print($1)"; }
RES=${1:-$(tour "t['render']['res']")}; SPP=${2:-$(tour "t['render']['samples']")}
RANGE=${3:-}; CHUNK=${4:-48}
BOUNCES=$(tour "t['render'].get('bounces','4,4,8,16')"); NOISE=$(tour "t['render'].get('noise',0.03)")
LIGHTS=$(tour "t.get('lights','none')"); FPS=$(tour "t.get('fps',24)")
FR="$ROOT/renders/tour/frames"; mkdir -p "$FR"
[[ -z "$RANGE" ]] && RANGE="1-$(tour "t['frames']")"
A=${RANGE%-*}; B=${RANGE#*-}
echo "tour: frames $A-$B at $RES, ${SPP} spp, bounces $BOUNCES, lights $LIGHTS"
for ((s=A; s<=B; s+=CHUNK)); do
  e=$((s+CHUNK-1)); ((e>B)) && e=$B
  "$PY" "$ROOT/scripts/render.py" --blend "$ROOT/scene/tour.blend" --camera tour --res "$RES" \
      --samples "$SPP" --noise "$NOISE" --bounces "$BOUNCES" --lights "$LIGHTS" --frames "$s-$e" \
      --out "$FR" 2>&1 | grep -E "^frame|Error|Traceback"
done
n=$(ls "$FR"/frame_*.png 2>/dev/null | wc -l)
echo "frames on disk: $n"
if (( n >= B - A + 1 )); then
  ffmpeg -y -loglevel error -framerate "$FPS" -start_number "$A" -i "$FR/frame_%04d.png" \
         -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart "$ROOT/renders/tour/tour.mp4" \
    && echo "encoded $ROOT/renders/tour/tour.mp4"
fi
echo TOUR_DONE
