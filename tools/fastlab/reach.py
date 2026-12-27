"""Reach by experiment: for each ground move, the farthest spacing (centre to centre, game units) at which it still
touches the opponent, standing and crouching. Spacing is what positioning runs on: where to stand so their poke
whiffs and mine lands. The Fightcade lab measures a move's attack box from the attacker (reach); the gap it hits
from is reach plus the target's own width, which the hands guessed at 25 (BODY in spar_ken.lua). This measures
the gap itself, per opponent, so the guess can go.

    python tools/fastlab/reach.py <game> <chara> [--p2 <id>]
        -> games/<game>/mystic-watch/reach-<chara>-vs-<p2>.json

How: from the close state P1 walks back to the wall, saving a state at every new gap (a ladder of spacings);
each move is binary-searched on the ladder for the last rung it hits from. P2 stands still (or holds down).
Fast-lab finds: the engine check confirms before anything becomes knowledge. One core per process.
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lab as L  # noqa: E402

BTNS = ["LP", "MP", "HP", "LK", "MK", "HK"]
NORMALS = [f"{s}.{b}" for s in ("st", "cr") for b in BTNS]
COMMAND = ["b.MK", "f.MK", "f.HK"]


def make_lab(game, chara, p2):
    if game == "sfiii3":
        import sf3
        return sf3.Lab(chara, 11 if p2 is None else p2)
    return L.ReplayLab(L.load_profile(game), chara, p2)


def ladder(lab):
    """(gap, state) from the close state out to the wall, one rung per new gap"""
    lab.load()
    rungs, best, still = [(lab.gap, lab.state)], lab.gap, 0
    for _ in range(900):
        lab.step({"back": 1})
        g = abs(lab.x(lab.P1) - lab.x(lab.P2))
        if g > best:
            best, still = g, 0
            rungs.append((g, lab.core.save()))
        else:
            still += 1
            if still > 20:
                break                                   # the wall
    return rungs


def touches(lab, mv, mode, frames=45):
    rec = lab.run(mv, mode, frames)
    h0, l0 = rec[0][0], rec[0][2]
    return any(r[0] != h0 or lab.damage(l0, r[2]) > 0 for r in rec)


def reach(lab, rungs, mv, mode):
    """the farthest rung this move touches from (None if it misses even up close)"""
    def at(i):
        lab.state = rungs[i][1]
        return touches(lab, mv, mode)
    if not at(0):
        return None
    lo, hi = 0, len(rungs) - 1
    if at(hi):
        return {"gap": rungs[hi][0], "wall": True}      # reaches across everything we could test (a projectile)
    while hi - lo > 1:
        m = (lo + hi) // 2
        lo, hi = (m, hi) if at(m) else (lo, m)
    return {"gap": rungs[lo][0], "miss_at": rungs[hi][0]}


def main(a):
    if len(a) < 2:
        print(__doc__); return
    game, chara = a[0], int(a[1])
    p2 = int(a[a.index("--p2") + 1]) if "--p2" in a else None
    t = time.time()
    lab = make_lab(game, chara, p2)
    close = lab.state
    rungs = ladder(lab)
    moves = NORMALS + COMMAND
    out = {}
    for name in moves:
        mv = L.move_spec(name)
        if not mv:
            continue
        out[name] = {mode: reach(lab, rungs, mv, mode) for mode in ("stand", "crouchhit")}
        lab.state = close
    p2id = getattr(lab, "p2", p2)
    if isinstance(getattr(lab, "chara", None), tuple):
        p2id = lab.chara[1]
    res = {"game": game, "chara": chara, "p2_chara": p2id, "close_gap": rungs[0][0], "far_gap": rungs[-1][0],
           "rungs": len(rungs),
           "method": "P1 walks back from the close state to the wall, a state saved at each new gap; each move "
                     "binary-searched for the farthest gap it touches P2 from (hit counter or life drop within 45 "
                     "frames), P2 standing or holding down. gap = |x1 - x2|. Fast lab, not engine-checked.",
           "moves": out}
    d = L.REPO / "games" / game / "mystic-watch"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"reach-{chara}-vs-{p2id}.json"
    json.dump(res, open(f, "w"), indent=1)
    print(f"{game} {chara} vs {p2id}: {len(out)} moves, gaps {rungs[0][0]}-{rungs[-1][0]} ({len(rungs)} rungs), "
          f"{time.time() - t:.0f}s -> {f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
