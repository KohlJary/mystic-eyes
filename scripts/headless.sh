#!/bin/bash
# headless.sh <seconds> <tag> : run 3s-spar (env passed through) on a free Xvfb display, then stop only what it started
SECS=$1; TAG=$2
# a display is free if nothing holds it; a lock left by a server that died doesn't count (Xvfb replaces it)
held() { local l=/tmp/.X$1-lock; [ -e "$l" ] && kill -0 "$(tr -dc 0-9 < "$l")" 2>/dev/null && return 0
         [ ! -e "$l" ] && [ -e /tmp/.X11-unix/X$1 ] && return 0; return 1; }
for n in $(seq 90 120); do held $n || { DPY=:$n; break; }; done
Xvfb $DPY -screen 0 1280x800x24 >/dev/null 2>&1 & XP=$!; sleep 2
kill -0 $XP 2>/dev/null || { echo "Xvfb failed on $DPY"; exit 1; }
BEFORE=" $(flatpak ps --columns=instance | tr '\n' ' ') "
DISPLAY=$DPY MYSTIC_RUN_TAG=$TAG MYSTIC_WINE_SLOT=${MYSTIC_WINE_SLOT:-${DPY#:}} 3s-spar >/dev/null 2>&1 & SP=$!
# wait up to SECS, but stop early when the game closes itself (a set ended) or the job's done-file says done
# (MYSTIC_DONE_FILE, e.g. the lab's progress file), instead of always waiting out the cap
for ((w = 0; w < SECS; w += 2)); do
  sleep 2
  kill -0 $SP 2>/dev/null || break
  [ -n "$MYSTIC_DONE_FILE" ] && [ "$(tail -n1 "$MYSTIC_DONE_FILE" 2>/dev/null | tr -d "\r")" = "done" ] && { sleep 3; break; }
done
import -display $DPY -window root "${MYSTIC_SHOT_DIR:-/tmp}/shot-$TAG.png" 2>/dev/null
kill $(pstree -p $SP | grep -o "fcadefbneo.exe([0-9]*)" | tr -dc 0-9) 2>/dev/null
sleep 4; kill $XP 2>/dev/null
# close only the sandbox this run launched: a new one whose environment carries this run's tag (flatpak renames DISPLAY inside).
# (It once closed every sandbox that appeared during the run, which closed Kohl's game when they launched one.)
flatpak ps --columns=instance,child-pid | while read -r i c; do
  case "$BEFORE" in *" $i "*) continue;; esac
  env=$(tr '\0' '\n' < /proc/$c/environ 2>/dev/null)
  if [ -n "$TAG" ] && grep -qx "MYSTIC_RUN_TAG=$TAG" <<<"$env"; then flatpak kill $i 2>/dev/null
  else echo "left sandbox $i alone (not this run's)"; fi
done
echo "done $TAG on $DPY"
