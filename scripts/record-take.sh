#!/bin/bash
# record-take.sh <out.mp4> <seconds> [display]: one sparring take on a virtual X display, recorded with ffmpeg.
# Nothing appears on the real screen. Pass the spar settings as env (MYSTIC_SPAR_DUMMY, MYSTIC_SPAR_READ, ...).
# The overlay's frame-number strip (MYSTIC_REC=1) lets tools/reel.py map every video frame to the logs.
set -u
OUT=$1; SECS=$2; DPY=${3:-}
if [ -z "$DPY" ]; then                      # first display number nobody is using
  for n in $(seq 90 120); do [ ! -e /tmp/.X11-unix/X$n ] && [ ! -e /tmp/.X$n-lock ] && { DPY=:$n; break; }; done
fi
Xvfb "$DPY" -screen 0 1280x800x24 >/dev/null 2>&1 & XP=$!
sleep 2
kill -0 $XP 2>/dev/null || { echo "Xvfb on $DPY failed to start; not recording on someone else's display" >&2; exit 1; }
DISPLAY=$DPY MYSTIC_REC=1 MYSTIC_TURBO=0 3s-spar >/dev/null 2>&1 & SP=$!
# wait for the game window, then park the Lua console offscreen
for i in $(seq 1 90); do G=$(DISPLAY=$DPY xdotool search --name "Fightcade FBNeo" 2>/dev/null | head -1); [ -n "$G" ] && break; sleep 1; done
sleep 12
for w in $(DISPLAY=$DPY xdotool search --name "Console" 2>/dev/null) $(DISPLAY=$DPY xdotool search --name "Lua Script" 2>/dev/null); do
  DISPLAY=$DPY xdotool windowmove "$w" 2000 2000 2>/dev/null
done
DISPLAY=$DPY xdotool windowmove "$G" 0 0
sleep 1
eval "$(DISPLAY=$DPY xdotool getwindowgeometry --shell "$G")"     # WIDTH HEIGHT
WIDTH=$((WIDTH / 2 * 2)); HEIGHT=$((HEIGHT / 2 * 2))
ffmpeg -hide_banner -loglevel error -y -f x11grab -draw_mouse 0 -framerate 60 -video_size ${WIDTH}x${HEIGHT} \
  -i "$DPY+0,0" -t "$SECS" -c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p "$OUT"
kill $(pstree -p $SP | grep -o "fcadefbneo.exe([0-9]*)" | tr -dc 0-9) 2>/dev/null
sleep 3; kill $XP 2>/dev/null
echo "recorded $OUT (${WIDTH}x${HEIGHT}, ${SECS}s)"
