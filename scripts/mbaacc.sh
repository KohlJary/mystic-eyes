#!/usr/bin/env bash
# melty: install the mystic-eyes CCCaster build (3.1 line: KohlJary/CCCaster mystic-3.1) into an MBAACC (Community Edition, Rev.1.4.0) folder and launch it.
#   scripts/mbaacc.sh install             copy mystic.v*.exe + mystic/ + DXVK d3d9 in, create mystic/watch/
#   melty (or scripts/mbaacc.sh) menu     open the console menu; also what bare `melty` does (Netplay, Offline, Controllers)
#   scripts/mbaacc.sh menu                open the console menu (Controllers to map a stick/pad, then Offline)
#   scripts/mbaacc.sh overlay             the sensei overlay over the game window (live stream)
#   scripts/mbaacc.sh logs                list watcher logs
# Leaves the CE's own cccaster/ folder alone. Env: MBAACC_DIR, CCCASTER_DIR, WINEPREFIX, PROTON_DIR.
set -euo pipefail
MBAACC_DIR="${MBAACC_DIR:-$HOME/Downloads/MBAACC}"
CCCASTER_DIR="${CCCASTER_DIR:-$HOME/src/CCCaster}"
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine-mbaacc}"
export WINEDEBUG="${WINEDEBUG:--all}"
# DXVK (d3d9 over Vulkan) taken from Proton; plain wined3d runs MBAACC at a crawl
PROTON_DIR="${PROTON_DIR:-/media/linux-data/SteamLibrary/steamapps/common/Proton 10.0}"
export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:-d3d9=n,b}"

case "${1:-}" in
  install)
    [ -f "$MBAACC_DIR/MBAA.exe" ] || { echo "no MBAA.exe in $MBAACC_DIR" >&2; exit 1; }
    EXE=$(ls -t "$CCCASTER_DIR"/mystic.v*.exe | head -1)
    rm -f "$MBAACC_DIR"/mystic.v*.exe
    cp -f "$EXE" "$MBAACC_DIR/"
    mkdir -p "$MBAACC_DIR/mystic/watch"
    cp -f "$CCCASTER_DIR"/mystic/{hook.dll,launcher.exe,updater.exe,unzip.exe} "$MBAACC_DIR/mystic/"
    for f in relay_list.txt lobby_list.txt; do [ -f "$CCCASTER_DIR/$f" ] && cp -f "$CCCASTER_DIR/$f" "$MBAACC_DIR/"; done
    [ -d "$CCCASTER_DIR/mystic/trials" ] && cp -rf "$CCCASTER_DIR/mystic/trials" "$MBAACC_DIR/mystic/"
    cp -f "$PROTON_DIR/files/lib/wine/dxvk/i386-windows/d3d9.dll" "$MBAACC_DIR/"
    # never let CCCaster's auto-updater swap our build for an official one
    CFG="$MBAACC_DIR/mystic/config.ini"; touch "$CFG"
    grep -q '^autoCheckUpdates=' "$CFG" && sed -i 's/^autoCheckUpdates=.*/autoCheckUpdates=0/' "$CFG" || printf 'autoCheckUpdates=0\n' >> "$CFG"
    echo "installed $(basename "$EXE") into $MBAACC_DIR (watch logs -> mystic/watch/)"
    ;;
  run)
    shift
    cd "$MBAACC_DIR"
    if [ $# -eq 0 ]; then set -- --offline --training; fi
    exec wine "$(ls mystic.v*.exe | head -1)" "$@"
    ;;
  menu|"")
    # CCCaster's console menu: Controllers (map a pad/stick; the F4 overlay can't draw under Wine), Offline, etc.
    cd "$MBAACC_DIR"
    exec wine "$(ls mystic.v*.exe | head -1)"
    ;;
  overlay)
    # the sensei overlay: follows the game window, fed by the watcher's live UDP stream
    cd "$(dirname "$(readlink -f "$0")")/.."
    exec python3 -m sensei.overlay
    ;;
  logs)
    ls -la "$MBAACC_DIR/mystic/watch/"
    ;;
  *)
    sed -n 2,7p "$(readlink -f "$0")"; exit 2 ;;
esac
