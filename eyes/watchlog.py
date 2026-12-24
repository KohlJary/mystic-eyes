"""Read and sanity-check a watcher log (CCCaster DllWatcher, schema 1).

A log is one header line, then one line per in-game frame. `python -m eyes.watchlog FILE`
prints a check report, which is the first thing to run on a fresh set.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# Button bits in the logged "btn" field. The watcher logs input >> 4, which undoes
# COMBINE_INPUT's << 4, so these are CCCaster's CC_BUTTON_* values unchanged (Constants.hpp).
BUTTON_BITS = {"A": 0x0010, "B": 0x0020, "C": 0x0008, "D": 0x0004,
               "E": 0x0080, "AB": 0x0040, "START": 0x0001}


@dataclass
class WatchLog:
    header: dict
    frames: list[dict] = field(default_factory=list)
    bad_lines: int = 0


def load(path: str | Path) -> WatchLog:
    header: dict | None = None
    frames: list[dict] = []
    bad = 0
    with open(path, "rb") as f:
        for raw in f:
            try:
                row = json.loads(raw)
            except json.JSONDecodeError:
                bad += 1  # a torn last line if the game was killed mid-write
                continue
            if row.get("type") == "header":
                header = row
            else:
                frames.append(row)
    if header is None:
        raise ValueError(f"{path}: no header line")
    return WatchLog(header=header, frames=frames, bad_lines=bad)


def check_report(log: WatchLog) -> dict:
    fr = log.frames
    ts = [r["t"] for r in fr]
    gaps = Counter(b - a for a, b in zip(ts, ts[1:]))
    rep: dict = {
        "schema": log.header.get("schema"),
        "build": log.header.get("build"),
        "p1": log.header.get("p1"),
        "p2": log.header.get("p2"),
        "frames": len(fr),
        "bad_lines": log.bad_lines,
        "seconds": round(len(fr) / 60, 1),
        "t_step_counts": dict(sorted(gaps.items())[:8]),
        "in_play_frames": sum(1 for r in fr if r["intro"] == 0),
    }
    for p in ("p1", "p2"):
        hp = [r[p]["hp"] for r in fr]
        xs = [r[p]["x"] for r in fr]
        dirs = Counter(r[p]["dir"] for r in fr)
        btn = Counter()
        prev = 0
        for r in fr:
            b = r[p]["btn"]
            for name, bit in BUTTON_BITS.items():
                if (b & bit) and not (prev & bit):
                    btn[name] += 1
            prev = b
        rep[p + "_stats"] = {
            "hp_range": [min(hp, default=None), max(hp, default=None)],
            "x_range": [min(xs, default=None), max(xs, default=None)],
            "distinct_seq": len({r[p]["seq"] for r in fr}),
            "dir_counts": dict(sorted(dirs.items())),
            "button_presses": dict(btn),
        }
    return rep


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m eyes.watchlog WATCH.jsonl", file=sys.stderr)
        return 2
    print(json.dumps(check_report(load(argv[1])), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
