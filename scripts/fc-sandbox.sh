#!/bin/sh
# Runs INSIDE the Fightcade Flatpak sandbox (called by the host wrappers below).
#   fc-sandbox.sh offline      start 3S offline and load the watcher
#   fc-sandbox.sh watch        load the watcher into an FBNeo window already open in this sandbox
export PATH="/app/bin:/usr/bin:$PATH"  # flatpak enter starts with a bare PATH (wine needs wineserver from /app/bin)
W="bash /app/fightcade/Fightcade/wine.sh"
LOADER='Z:\home\jaryk\src\mystic-eyes\tools\fbneo-lua-load.exe'
WATCHER='Z:\home\jaryk\src\mystic-eyes\games\sfiii3\watcher.lua'
case "$1" in
  offline)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    $W fcadefbneo.exe sfiii3nr1 &
    if [ "${MYSTIC_NO_WATCH:-0}" != 1 ]; then
      sleep 3
      $W "$LOADER" "$WATCHER" 60 || echo "watcher didn't load; use Game > Lua Scripting" >&2
    fi
    wait ;;
  watch)
    exec $W "$LOADER" "$WATCHER" 30 ;;
  *) echo "usage: fc-sandbox.sh offline|watch" >&2; exit 2 ;;
esac
