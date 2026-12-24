#!/usr/bin/env bash
# Install the mystic-eyes CCCaster build into an MBAACC (Community Edition, Rev.1.4.0) folder and launch it.
#   scripts/mbaacc.sh install             copy mystic.v3.0.exe + mystic/ + DXVK d3d9 in, create mystic/watch/
#   scripts/mbaacc.sh run [cccaster args] launch under Wine (default args: --offline --training)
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
    cp -f "$CCCASTER_DIR/mystic.v3.0.exe" "$MBAACC_DIR/"
    mkdir -p "$MBAACC_DIR/mystic/watch"
    cp -f "$CCCASTER_DIR"/mystic/{hook.dll,launcher.exe,updater.exe,unzip.exe} "$MBAACC_DIR/mystic/"
    cp -f "$PROTON_DIR/files/lib/wine/dxvk/i386-windows/d3d9.dll" "$MBAACC_DIR/"
    echo "installed into $MBAACC_DIR (watch logs -> mystic/watch/)"
    ;;
  run)
    shift
    cd "$MBAACC_DIR"
    if [ $# -eq 0 ]; then set -- --offline --training; fi
    exec wine mystic.v3.0.exe "$@"
    ;;
  menu)
    # CCCaster's console menu: Controllers (map a pad/stick; the F4 overlay can't draw under Wine), Offline, etc.
    cd "$MBAACC_DIR"
    exec wine mystic.v3.0.exe
    ;;
  overlay)
    # the sensei overlay: follows the game window, fed by the watcher's live UDP stream
    cd "$(dirname "$0")/.."
    exec python3 -m sensei.overlay
    ;;
  logs)
    ls -la "$MBAACC_DIR/mystic/watch/"
    ;;
  *)
    sed -n 2,7p "$0"; exit 2 ;;
esac
