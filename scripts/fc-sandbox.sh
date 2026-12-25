#!/bin/sh
# Runs INSIDE the Fightcade Flatpak sandbox (called by the host wrappers below).
#   fc-sandbox.sh offline      start 3S offline and load the watcher
#   fc-sandbox.sh watch        load the watcher into an FBNeo window already open in this sandbox
#   fc-sandbox.sh lab          load the frame-data lab into a running 3S window (Ken round in progress)
#   fc-sandbox.sh drill        start 3S offline with the anti-air drill dummy on P2 (watcher included)
#   fc-sandbox.sh spar         start 3S offline with the Ken sparring partner on P2 (watcher included)
export XDG_CACHE_HOME="/home/jaryk/.var/app/com.fightcade.Fightcade/cache"  # quiets fontconfig under flatpak enter
export PATH="/app/bin:/usr/bin:$PATH"  # flatpak enter starts with a bare PATH (wine needs wineserver from /app/bin)
W="bash /app/fightcade/Fightcade/wine.sh"
LOADER='Z:\home\jaryk\src\mystic-eyes\tools\fbneo-lua-load.exe'
WATCHER='Z:\home\jaryk\src\mystic-eyes\games\sfiii3\watcher.lua'
LAB='Z:\home\jaryk\src\mystic-eyes\games\sfiii3\lab.lua'
DRILL='Z:\home\jaryk\src\mystic-eyes\games\sfiii3\drill.lua'
SPAR='Z:\home\jaryk\src\mystic-eyes\games\sfiii3\spar.lua'
case "$1" in
  offline)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    $W fcadefbneo.exe sfiii3nr1 &
    if [ "${MYSTIC_NO_WATCH:-0}" != 1 ]; then
      sleep 3
      $W "$LOADER" "$WATCHER" 60 || echo "watcher didn't load; use Game > Lua Scripting" >&2
    fi
    wait ;;
  drill)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    $W fcadefbneo.exe sfiii3nr1 &
    sleep 3
    $W "$LOADER" "$DRILL" 60 || echo "drill didn't load; use Game > Lua Scripting > drill.lua" >&2
    wait ;;
  spar)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    $W fcadefbneo.exe sfiii3nr1 &
    sleep 3
    $W "$LOADER" "$SPAR" 60 || echo "spar didn't load; use Game > Lua Scripting > spar.lua" >&2
    wait ;;
  lab)
    exec $W "$LOADER" "$LAB" 30 ;;
  load)   # load any script from mystic-eyes/games/sfiii3 by file name: fc-sandbox.sh load lab_probe.lua
    exec $W "$LOADER" "Z:\\home\\jaryk\\src\\mystic-eyes\\games\\sfiii3\\$2" 30 ;;
  watch)
    exec $W "$LOADER" "$WATCHER" 30 ;;
  *) echo "usage: fc-sandbox.sh offline|watch|drill|spar|lab|load <file>" >&2; exit 2 ;;
esac
