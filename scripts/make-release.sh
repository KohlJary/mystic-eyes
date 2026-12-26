#!/bin/bash
# make-release.sh <version> : a zip a volunteer can unzip and double-click. Built from the committed tree (git
# archive: nothing local, no logs, no profiles, never a ROM or savestate) plus the loader helper compiled here.
set -e
V=${1:?version, e.g. 0.1.0}
cd "$(dirname "$0")/.."
OUT=dist/mystic-eyes-$V
rm -rf "$OUT" "$OUT.zip"; mkdir -p "$OUT"
git archive HEAD | tar -x -C "$OUT"
i686-w64-mingw32-gcc -O2 -o "$OUT/tools/fbneo-lua-load.exe" tools/fbneo-lua-load.c -luser32
rm -rf "$OUT/CLAUDE.md" "$OUT/.claude" "$OUT/.daedalus"          # dev-only notes
( cd dist && zip -qr "mystic-eyes-$V.zip" "mystic-eyes-$V" )
if unzip -Z1 "$OUT.zip" | grep -Eiq '\.(zip|fs|state|nv)$|sfiii3nr1'; then echo "refusing: a ROM or savestate got in"; rm "$OUT.zip"; exit 1; fi
echo "built $OUT.zip ($(du -h "$OUT.zip" | cut -f1))"
