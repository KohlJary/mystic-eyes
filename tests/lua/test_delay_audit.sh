#!/bin/sh
# Run from the repo root: the delay audit on a recorded session must pass at the real delay and catch a cheat.
W="${1:?usage: tests/lua/test_delay_audit.sh <watcher.jsonl>}"
lua tools/audit_delay.lua "$W" 15 97 "" 15 >/dev/null || { echo "FAIL: honest config"; exit 1; }
if lua tools/audit_delay.lua "$W" 15 97 "" 10 >/dev/null; then echo "FAIL: cheat not caught"; exit 1; fi
echo "delay audit: honest passes, cheat caught"
