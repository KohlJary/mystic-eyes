"""Third Strike adapter for the habit report: the same situations and responses as the Melty classifier,
read from games/sfiii3/watcher.lua's raw fields.

Field meanings follow the FGC's mapping (Grouflon's 3rd_training_lua): `block` 1-4 is guarding, `conn` 0xFFF1
on the defender is a parry, `hits` counts hits taken, posture 0x26 is knocked down, `flip` 1 faces right.
v0: "free to act" is approximated (not attacking, not guarding, not thrown, no hitstop, not busy); validate
it against a labeled session before trusting fine numbers.
"""
from __future__ import annotations

DOWN = 0x26          # posture while knocked down / getting up
PARRY = 0xFFF1       # received-connection marker for a parry
LP, MP, HP, LK, MK, HK = 1, 2, 4, 8, 16, 32
ATTACK_BITS = LP | MP | HP | LK | MK | HK
FAST = 8             # frames: an attack this soon after becoming free is a mash, not a decision

WINDOW = {"wakeup": 30, "after_block": 20, "after_hit": 20}
PUNISH_WINDOW = 40


def guarding(p: dict) -> bool:
    return 1 <= p["block"] <= 4


def free(p: dict) -> bool:
    return (p["atk"] == 0 and p["atkx"] == 0 and not guarding(p) and p["thrown"] == 0
            and p["freeze"] == 0 and (p["busy"] & 0xFF) == 0 and p["posture"] != DOWN)


def relative_dir(p: dict) -> int:
    """Numpad direction as seen by the player: 6 is toward the opponent. Logged dirs are absolute."""
    d = p["dir"]
    if p["flip"] == 1:  # facing right: absolute = relative
        return d
    mirror = {1: 3, 3: 1, 4: 6, 6: 4, 7: 9, 9: 7}
    return mirror[d] if d in mirror else d


def situations(frames: list[dict], me: str):
    """(situation, index) at the first free frame after getting up, after blocking, after being hit."""
    pending = None
    for i in range(1, len(frames)):
        a, b = frames[i - 1][me], frames[i][me]
        if a["posture"] == DOWN and b["posture"] != DOWN:
            pending = "wakeup"
        elif guarding(a) and not guarding(b) and b["hits"] == a["hits"]:
            pending = pending or "after_block"
        elif b["hits"] > a["hits"]:
            pending = "after_hit"  # a hit overrides a block in progress; a knockdown will turn it into wakeup
        if pending and free(b):
            if b["posture"] != DOWN:
                yield pending, i
            pending = None


def first_response(frames: list[dict], i: int, me: str, window: int) -> tuple[str, int]:
    """parry / attack_fast / attack_late / block / jump / hold_back / forward / nothing."""
    prev_btn = frames[i - 1][me]["btn"] if i else 0
    for j in range(i, min(i + window, len(frames))):
        p = frames[j][me]
        new = p["btn"] & ~prev_btn
        prev_btn = p["btn"]
        if p["conn"] == PARRY:
            return "parry", j
        if new & ATTACK_BITS:
            return ("attack_fast" if j - i <= FAST else "attack_late"), j
        if guarding(p):
            return "block", j
        d = relative_dir(p)
        if p["y"] > 0 and d in (7, 8, 9):
            return "jump", j
        if d in (4, 1):
            return "hold_back", j
        if d in (6, 3):
            return "forward", j
    return "nothing", min(i + window, len(frames)) - 1


def got_hit_after(frames: list[dict], j: int, me: str) -> bool:
    """Did `me` take a hit (the hits-taken counter went up) within PUNISH_WINDOW frames?"""
    base = frames[j][me]["hits"]
    return any(frames[k][me]["hits"] > base for k in range(j + 1, min(j + PUNISH_WINDOW, len(frames))))
