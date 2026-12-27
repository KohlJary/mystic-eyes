"""A game-neutral combo search on the fast lab: every pair of normals, and every normal into each special motion,
for one character against one opponent, standing, from the close spacing. No pair list going in (3rd Strike's
combo_ext grows from verified pairs; a new game has none yet), so this is the first pass a scanned game gets.

    python tools/fastlab/combos.py <game> <chara> [--p2 <id>] [--lo 2 --hi 26]
        -> games/<game>/mystic-watch/combos-<chara>-fast-generic.json

Fast-lab finds only: they go to the engine check before they're knowledge (the pipeline is find fast, verify in
engine). One core per process: run characters as separate processes.
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lab as L  # noqa: E402

BTNS = ["LP", "MP", "HP", "LK", "MK", "HK"]
NORMALS = [f"{s}.{b}" for s in ("st", "cr") for b in BTNS]
SPECIALS = sorted(L.GENERIC)


def candidates(lo, hi):
    items = [f"{a}>{b}@{lo}-{hi}" for a in NORMALS for b in NORMALS]
    items += [f"{a}>{b}@{lo}-{hi}" for a in NORMALS for b in SPECIALS]
    return items


def main(a):
    if len(a) < 2:
        print(__doc__); return
    game, chara = a[0], int(a[1])
    opt = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    p2, lo, hi = opt("--p2", None), opt("--lo", 2), opt("--hi", 26)
    P = L.load_profile(game)
    t = time.time()
    lab = L.ReplayLab(P, chara, p2)
    res = L.search(lab, candidates(lo, hi), "hit", False)
    out = L.REPO / "games" / game / "mystic-watch" / f"combos-{chara}-fast-generic.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"game": game, "chara": chara, "p2": "hit", "p2_chara": lab.chara[1], "meter": False,
               "engine": "fbneo-libretro (fast lab)", "gap": lab.gap, "combos": res}, open(out, "w"))
    found = sum(1 for r in res if r["frames"])
    print(f"{game} {chara}: {found} of {len(res)} combo, {time.time() - t:.0f}s -> {out}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
