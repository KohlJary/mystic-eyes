"""Combo candidates from first principles: only the lab's own measurements, no move lists, no wiki.

usage: python tools/combos.py candidates <chara>      print the MYSTIC_LAB_COMBOS string for the lab to test
       python tools/combos.py results <combos-*.json>  summarize what the lab verified
A link is worth testing when B's measured startup fits inside A's measured on-hit advantage (with slack: the
lab decides). A cancel is worth testing from every fast normal into every special the lab found. The lab's
experiment (P2 tries to jump every frame; any escape = no combo) is the only judge.
"""
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
LABS = REPO / "games" / "sfiii3" / "mystic-watch"
SLACK = 2


def merged(chara):
    moves = {}
    for f in sorted(LABS.glob(f"lab-{chara}-*.json")):
        try:
            run = json.load(open(f))
        except Exception:
            continue
        if run.get("chara") != chara:
            continue
        for m in run["moves"]:
            moves[m["move"]] = m
    return moves


def candidates(chara):
    moves = merged(chara)
    normals = {k: m for k, m in moves.items() if k[:3] in ("st.", "cr.") and m.get("first_active") and m.get("total")}
    normal_anims = {m.get("anim") for m in normals.values()}
    specials = [k for k, m in moves.items() if k not in normals and "." not in k[:3] and m.get("anim") not in normal_anims
                and m.get("total") and not k.startswith(("b.", "f."))]
    out = []
    for a, A in normals.items():
        adv = A.get("adv_hit")
        if adv is not None:
            for b, B in normals.items():
                if B["first_active"] - 1 <= adv + SLACK:                    # startup fits inside the advantage
                    out.append(f"{a}>{b}@{A['first_active'] + 1}-{A['total'] + 12}")
        if A["first_active"] - 1 <= 8:                                      # fast normals: try cancelling
            for b in specials:
                out.append(f"{a}>{b}@{A['first_active']}-{A['first_active'] + A.get('active', 3) + 14}")
    return out


def results(path):
    d = json.load(open(path))
    found = [c for c in d["combos"] if c["frames"]]
    print(f"chara {d['chara']}: {len(found)} of {len(d['combos'])} candidates combo")
    for c in sorted(found, key=lambda c: -len(c["frames"])):
        w = c["frames"]
        print(f"  {c['a']:>7} > {c['b']:<14} press B on frames {w[0]}-{w[-1]} ({len(w)}-frame window)")


if __name__ == "__main__":
    if sys.argv[1] == "candidates":
        c = candidates(int(sys.argv[2]))
        print(";".join(c))
        print(f"{len(c)} candidates", file=sys.stderr)
    else:
        results(sys.argv[2])
