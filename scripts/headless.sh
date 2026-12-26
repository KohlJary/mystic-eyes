#!/bin/bash
# headless.sh <seconds> <tag> : run 3s-spar (env passed through) on a free Xvfb display, then stop only what it started
SECS=$1; TAG=$2
for n in $(seq 90 120); do [ ! -e /tmp/.X11-unix/X$n ] && [ ! -e /tmp/.X$n-lock ] && { DPY=:$n; break; }; done
Xvfb $DPY -screen 0 1280x800x24 >/dev/null 2>&1 & XP=$!; sleep 2
kill -0 $XP 2>/dev/null || { echo "Xvfb failed on $DPY"; exit 1; }
BEFORE=" $(flatpak ps --columns=instance | tr '\n' ' ') "
DISPLAY=$DPY MYSTIC_RUN_TAG=$TAG 3s-spar >/dev/null 2>&1 & SP=$!
sleep $SECS
import -display $DPY -window root "${MYSTIC_SHOT_DIR:-/tmp}/shot-$TAG.png" 2>/dev/null
kill $(pstree -p $SP | grep -o "fcadefbneo.exe([0-9]*)" | tr -dc 0-9) 2>/dev/null
sleep 4; kill $XP 2>/dev/null
for i in $(flatpak ps --columns=instance); do case "$BEFORE" in *" $i "*) ;; *) flatpak kill $i 2>/dev/null;; esac; done   # only sandboxes that appeared during this run
echo "done $TAG on $DPY"
