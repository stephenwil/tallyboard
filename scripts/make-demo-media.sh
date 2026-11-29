#!/usr/bin/env bash
# Turn a raw Playwright recording into assets/demo.mp4 and assets/demo.gif.
#   scripts/make-demo-media.sh <recording-dir-with-webm-and-marks.json>
set -euo pipefail
DIR="$1"; ASSETS="$(cd "$(dirname "$0")/.." && pwd)/assets"
WEBM=$(ls "$DIR"/*.webm | head -1)
read -r SS TO < <(python3 -c "import json,sys; m=json.load(open(sys.argv[1])); print(max(0,m['start']), m['end'])" "$DIR/marks.json")
ffmpeg -loglevel error -y -ss "$SS" -to "$TO" -i "$WEBM" -c:v libx264 -preset slow -crf 24 \
  -pix_fmt yuv420p -movflags +faststart -an -r 30 "$ASSETS/demo.mp4"
ffmpeg -loglevel error -y -ss "$SS" -to "$TO" -i "$WEBM" \
  -vf "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" \
  "$ASSETS/demo.gif"
ls -la "$ASSETS/demo.mp4" "$ASSETS/demo.gif"
