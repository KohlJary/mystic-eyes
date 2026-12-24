#!/usr/bin/env bash
# Build the native Linux ha6dump against CCCaster's framedisplay parser sources.
set -euo pipefail
FD="${CCCASTER_DIR:-$HOME/src/CCCaster}/3rdparty/framedisplay"
cd "$(dirname "$0")"
g++ -O2 -std=c++11 -w -DDISABLE_LOGGING -I"$FD" -o ha6dump ha6dump.cc "$FD/mbaacc_pack.cc" "$FD/mbaacc_framedata.cc"
echo built tools/ha6dump
