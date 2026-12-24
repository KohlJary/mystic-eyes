"""Habit report: in each situation, what does the player do first, and how often does it get them hit?

    python -m sensei.habits LOG.jsonl [LOG.jsonl ...] [--player p1]

State IDs are the game's own shared sequence numbers (named in its data files; see tools/ha6dump):
17/18/19 block, 26/29 knockdown, 32/33 wakeup (42 a wakeup dummy), 900-905 hit reactions.
Consent: only profile people who said yes (Kohl, for now). See PLAN.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict

from sensei.inputs import relative_dir

BLOCK = {17, 18, 19}
HIT = set(range(900, 906))
HIT_REACT = set(range(900, 1000))  # every hit-reaction state, incl. launches and blowbacks
DOWN = {26, 29}
WAKE = {32, 33, 42}
FREE = {0, 10, 11, 12, 13, 14}  # stand, walk, crouch: free to act

D_BIT = 0x04
ATTACK_BITS = 0x10 | 0x20 | 0x08 | 0x80 | 0x40  # A B C E AB

WINDOW = {"wakeup": 30, "after_block": 20, "after_hit": 20}
PUNISH_WINDOW = 40

CONSENTED = {"kohl"}


# CCCaster chara ids (netplay/CharacterSelect.cpp) and moons
CHARA = {0: "Sion", 1: "Arc", 2: "Ciel", 3: "Akiha", 4: "Maids", 5: "Hisui", 6: "Kohaku", 7: "Tohno",
         8: "Miyako", 9: "Wara", 10: "Nero", 11: "V.Sion", 12: "Warc", 13: "V.Akiha", 14: "M.Hisui",
         15: "Nanaya", 17: "Satsuki", 18: "Len", 19: "P.Ciel", 20: "Neko", 22: "Aoko", 23: "W.Len",
         25: "NAC", 28: "Kouma", 29: "S.Akiha", 30: "Ries", 31: "Roa", 33: "Ryougi", 34: "NekoMech",
         35: "KohaMech", 51: "Hime"}
MOON = {0: "C", 1: "F", 2: "H"}
# Third Strike chara ids (FGC order, as in Grouflon's 3rd_training_lua)
SF3 = ["Gill", "Alex", "Ryu", "Yun", "Dudley", "Necro", "Hugo", "Ibuki", "Elena", "Oro", "Yang", "Ken", "Sean",
       "Urien", "Akuma", "Gill", "Chun-Li", "Makoto", "Q", "Twelve", "Remy"]


def game_of(path: str) -> str:
    with open(path, "rb") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "t" not in r:
                return r.get("game", "mbaacc")
    return "mbaacc"


def rules(game: str):
    """The game's classifier: situations, first_response, got_hit_after, WINDOW."""
    if game == "sfiii3":
        from sensei import sfiii3
        return sfiii3.situations, sfiii3.first_response, sfiii3.got_hit_after, sfiii3.WINDOW
    return situations, first_response, got_hit_after, WINDOW


def character(path: str, me: str) -> str:
    """'F-Tohno' style key for the character `me` played in this log, from its header."""
    with open(path, "rb") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "t" not in r and isinstance(r.get(me), dict) and "chara" in r[me]:
                c = r[me]
                if r.get("game") == "sfiii3":
                    n = c["chara"]
                    return "3S-" + (SF3[n] if 0 <= n < len(SF3) else str(n))
                return f"{MOON.get(c.get('moon'), '?')}-{CHARA.get(c['chara'], str(c['chara']))}"
    return "unknown"


def load_frames(path: str) -> list[dict]:
    rows = []
    with open(path, "rb") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "t" in r and r.get("intro", 0) == 0:
                rows.append(r)
    return rows


FAST = 8  # frames: an attack this soon after becoming free is a mash, not a decision


def first_response(frames: list[dict], i: int, me: str, window: int) -> tuple[str, int]:
    """The first thing `me` commits to from frame i on: (kind, frame index).

    shield / attack_fast (<= FAST frames) / attack_late / block (in a guard state) / hold_back (walking or
    holding back, ready to block) / jump / forward (walking or dashing in) / nothing.
    """
    prev_btn = frames[i - 1][me]["btn"] if i else 0
    for j in range(i, min(i + window, len(frames))):
        p = frames[j][me]
        new = p["btn"] & ~prev_btn
        prev_btn = p["btn"]
        if new & D_BIT:
            return "shield", j
        if new & ATTACK_BITS:
            return ("attack_fast" if j - i <= FAST else "attack_late"), j
        if p["seq"] in BLOCK:
            return "block", j
        if p["y"] < 0 and relative_dir(p) in (7, 8, 9):
            return "jump", j
        d = relative_dir(p)
        if p["seq"] == 11 or d in (4, 1):
            return "hold_back", j
        if p["seq"] == 10 or d in (6, 3):
            return "forward", j
    return "nothing", min(i + window, len(frames)) - 1


def got_hit_after(frames: list[dict], j: int, me: str) -> bool:
    """Did `me` enter a hit reaction (the game's 900-range states) within PUNISH_WINDOW frames?
    HP loss alone isn't a hit: chip damage while blocking and knockdown ticks also lower HP."""
    was_hit = frames[j][me]["seq"] in HIT_REACT
    for k in range(j + 1, min(j + PUNISH_WINDOW, len(frames))):
        now = frames[k][me]["seq"] in HIT_REACT
        if now and not was_hit:
            return True
        was_hit = now
    return False


def situations(frames: list[dict], me: str):
    """Yield (situation, start index) for each moment the player becomes free to act out of a state."""
    for i in range(1, len(frames)):
        a, b = frames[i - 1][me]["seq"], frames[i][me]["seq"]
        if a == b:
            continue
        if a in WAKE and b not in WAKE:
            yield "wakeup", i
        elif a in BLOCK and b not in BLOCK and b not in HIT:
            yield "after_block", i
        elif a in HIT and b in FREE:
            yield "after_hit", i


def report_one(paths: list[str], me: str = "p1") -> dict:
    table: dict[str, Counter] = defaultdict(Counter)
    hit_after: dict[str, Counter] = defaultdict(Counter)
    for path in paths:
        frames = load_frames(path)
        sits, first, was_hit_after, window = rules(game_of(path))
        for sit, i in sits(frames, me):
            kind, j = first(frames, i, me, window[sit])
            table[sit][kind] += 1
            if was_hit_after(frames, j, me):
                hit_after[sit][kind] += 1
    out = {}
    for sit, c in table.items():
        n = sum(c.values())
        out[sit] = {"n": n, "responses": {k: {"count": v, "share": round(v / n, 2),
                                              "hit_within_40f": hit_after[sit][k]}
                                          for k, v in c.most_common()}}
    return out


def report(paths: list[str], me: str = "p1") -> dict:
    """Habits kept separate per character played: {'F-Tohno': {...}, 'C-P.Ciel': {...}}."""
    by_char: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        by_char[character(path, me)].append(path)
    return {ch: {"logs": len(ps), **report_one(ps, me)} for ch, ps in sorted(by_char.items())}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--player", default="p1")
    ap.add_argument("--who", default="kohl", help="whose habits; must be on the consent list")
    a = ap.parse_args(argv)
    if a.who not in CONSENTED:
        print(f"{a.who} hasn't said yes; no habit profile.", file=sys.stderr)
        return 3
    print(json.dumps(report(a.logs, a.player), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
