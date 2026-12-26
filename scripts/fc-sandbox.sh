#!/bin/sh
# Runs INSIDE the Fightcade Flatpak sandbox (called by the host wrappers below).
#   fc-sandbox.sh offline      start 3S offline and load the watcher
#   fc-sandbox.sh watch        load the watcher into an FBNeo window already open in this sandbox
#   fc-sandbox.sh lab          load the frame-data lab into a running 3S window (Ken round in progress)
#   fc-sandbox.sh drill        start 3S offline with the anti-air drill dummy on P2 (watcher included)
#   fc-sandbox.sh spar         start 3S offline with the Ken sparring partner on P2 (watcher included)
export XDG_CACHE_HOME="$HOME/.var/app/com.fightcade.Fightcade/cache"  # quiets fontconfig under flatpak enter
export PATH="/app/bin:/usr/bin:$PATH"  # flatpak enter starts with a bare PATH (wine needs wineserver from /app/bin)
W="bash /app/fightcade/Fightcade/wine.sh"
# MYSTIC_WINE_SLOT=n (headless runs set it): a private wine prefix and wineserver for this run, copied once from
# Fightcade's own. All instances in one prefix share one wineserver, which keeps one foreground window for
# joystick input: a headless run took Kohl's stick away (2026-12-26). Joystick drivers are off in the private
# prefix too, so a headless run can't see a stick at all.
if [ -n "$MYSTIC_WINE_SLOT" ]; then
  . /app/bin/get-wine-prefix                                   # sets WINEPREFIX to Fightcade's prefix
  SRC="$WINEPREFIX"
  export WINEPREFIX="/var/data/mystic-wine/slot$MYSTIC_WINE_SLOT"
  if [ ! -d "$WINEPREFIX/drive_c" ]; then
    mkdir -p /var/data/mystic-wine && cp -a --reflink=auto "$SRC" "$WINEPREFIX.tmp" && mv "$WINEPREFIX.tmp" "$WINEPREFIX"
  fi
  export WINEDLLOVERRIDES="winebus.sys=d;winehid.sys=d;winejoystick.drv=d;dinput8=b;${WINEDLLOVERRIDES:-}"
  W="/app/bin/wine"
fi
REPO="$(cd "$(dirname "$0")/.." && pwd)"                       # wherever the repo was cloned
WIN="Z:$(printf '%s' "$REPO" | tr '/' '\\')"                    # the same folder as wine sees it
G="$WIN\\games\\sfiii3"
LOADER="$WIN\\tools\\fbneo-lua-load.exe"
WATCHER="$G\\watcher.lua"
LAB="$G\\lab.lua"
DRILL="$G\\drill.lua"
SPAR="$G\\spar.lua"
# MYSTIC_SCRIPT (a path under the repo, e.g. games/common/menuscan.lua) replaces spar.lua in the spar mode, and
# MYSTIC_ROMSET the game: how game-neutral tools (the menu scanner) run headless through the same wrappers.
if [ -n "$MYSTIC_SCRIPT" ]; then SPAR="$WIN\\$(printf '%s' "$MYSTIC_SCRIPT" | tr '/' '\\')"; fi
ROM="${MYSTIC_ROMSET:-sfiii3nr1}"
EMU="Z:\\app\\fightcade\\Fightcade\\emulator\\fbneo\\fcadefbneo.exe"   # full path: the loader starts it
case "$1" in
  offline)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    if [ "${MYSTIC_NO_WATCH:-0}" != 1 ]; then
      $W "$LOADER" --launch "$EMU sfiii3nr1" "$WATCHER" 60 || echo "watcher didn't load; use Game > Lua Scripting" >&2
    else
      $W fcadefbneo.exe sfiii3nr1
    fi ;;
  drill)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    # the loader starts the emulator itself and binds to that process's windows, so instances can run side by side
    $W "$LOADER" --launch "$EMU sfiii3nr1" "$DRILL" 60 || echo "drill didn't load; use Game > Lua Scripting > drill.lua" >&2 ;;
  spar)
    cd /app/fightcade/Fightcade/emulator/fbneo || exit 1
    # the loader starts the emulator itself and binds to that process's windows, so instances can run side by side
    $W "$LOADER" --launch "$EMU $ROM" "$SPAR" 60 || echo "spar didn't load; use Game > Lua Scripting > spar.lua" >&2 ;;
  lab)
    exec $W "$LOADER" "$LAB" 30 ;;
  load)   # load any script from mystic-eyes/games/sfiii3 by file name: fc-sandbox.sh load lab_probe.lua
    exec $W "$LOADER" "$G\\$2" 30 ;;
  watch)
    exec $W "$LOADER" "$WATCHER" 30 ;;
  *) echo "usage: fc-sandbox.sh offline|watch|drill|spar|lab|load <file>" >&2; exit 2 ;;
esac
