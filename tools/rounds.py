"""Round results by experiment arm, scored from the life values each round_end event logs.

    python tools/rounds.py <spar-log.jsonl>...      on/off wins, the difference and its z

Until 2026-12-26 spar.lua read life as a signed byte, so a fighter above 127 life (a full bar is 160) read negative
and a round its winner ended above 127 was scored for the other side (224 of 3,882 logged rounds). The event keeps the
raw values, so this scores every round again from them, unsigned.
"""
import math
import re
import sys

PAT = re.compile(r'round_end_\d+_[a-z_]+?_(on|off)_bot_(won|lost|draw)_life_(-?\d+)_(-?\d+)')


def score(paths):
    arms = {"on": [0, 0, 0], "off": [0, 0, 0]}          # won, rounds, rescored (flipped vs the logged result)
    for p in paths:
        for m in PAT.finditer(open(p, errors="replace").read()):
            arm, logged, l1, l2 = m.groups()
            l1, l2 = int(l1) % 256, int(l2) % 256
            res = "won" if l2 > l1 else "lost" if l1 > l2 else "draw"
            a = arms[arm]
            a[0] += res == "won"
            a[1] += 1
            a[2] += res != logged
    return arms


if __name__ == "__main__":
    arms = score(sys.argv[1:])
    on, off = arms["on"], arms["off"]
    if not (on[1] and off[1]):
        sys.exit(f"need both arms: on {on[1]} rounds, off {off[1]}")
    p1, p2 = on[0] / on[1], off[0] / off[1]
    p = (on[0] + off[0]) / (on[1] + off[1])
    z = (p1 - p2) / math.sqrt(p * (1 - p) * (1 / on[1] + 1 / off[1])) if 0 < p < 1 else 0
    print(f"on  {on[0]}/{on[1]} {p1:.1%}\noff {off[0]}/{off[1]} {p2:.1%}\n"
          f"difference {100 * (p1 - p2):+.1f} points, z {z:.2f}; {on[2] + off[2]} rounds rescored from the logged result")
