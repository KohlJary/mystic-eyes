"""Combo candidates from first principles: only the lab's own measurements, no move lists, no wiki.

usage: python tools/combos.py candidates <chara>      print the MYSTIC_LAB_COMBOS string for the lab to test
       python tools/combos.py results <combos-*.json>  summarize what the lab verified
       python tools/combos.py build <chara> <file>...  write knowledge/sfiii3/combos.lua from lab results
                                                       (combos-*.json, or lab-progress logs' "combo A > B k,k" lines)
A link is worth testing when B's measured startup fits inside A's measured on-hit advantage (with slack: the
lab decides). A cancel is worth testing from every fast normal into every special the lab found. The lab's
experiment (P2 holds up from the first hit on; any escape before the last hit = no combo) is the only judge.

Not tested as cancels: charge specials. The lab writes B's inputs before frame k over A's, and a charge is 50 frames
of back (or down) before the press, so it would overwrite A's own press on frame 1: the test can't hold a charge
through A. Throws aren't specials. Motion specials start no earlier than their motion allows (the motion's first
frame must come after A's press).

usage: python tools/combos.py build-all <combos-*.json>...   build every character found in the files (chara from each)
A multi-hit A can "combo" with no help from B (its own second hit lands after k): for those only frames past A's
last attack-box frame count.
"""
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
LABS = REPO / "games" / "sfiii3" / "mystic-watch"
SLACK = 2
# frames of motion before the press, for the lab's move specs (games/sfiii3/lab.lua qcf/qcb/dp/hcb/hcf/spd)
MOTION = {"qcf": 2, "qcb": 2, "dp": 3, "hcb": 4, "hcf": 4, "360": 6, "hadoken": 2, "shoryu": 3, "tatsu": 2}


def motion_len(name):
    return MOTION.get(name.split("+")[0].split(".")[0])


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
                and m.get("total") and not k.startswith(("b.", "f.", "j.", "charge")) and motion_len(k) is not None]
    out = []
    for a, A in normals.items():
        adv = A.get("adv_hit")
        if adv is not None:
            for b, B in normals.items():
                if B["first_active"] - 1 <= adv + SLACK:                    # startup fits inside the advantage
                    out.append(f"{a}>{b}@{A['first_active'] + 1}-{A['total'] + 12}")
        if A["first_active"] - 1 <= 8:                                      # fast normals: try cancelling
            for b in specials:
                lo = max(A["first_active"], motion_len(b) + 2)
                out.append(f"{a}>{b}@{lo}-{A['first_active'] + A.get('active', 3) + 14}")
    return out


def results(path):
    d = json.load(open(path))
    found = [c for c in d["combos"] if c["frames"]]
    print(f"chara {d['chara']}: {len(found)} of {len(d['combos'])} candidates combo")
    for c in sorted(found, key=lambda c: -len(c["frames"])):
        w = c["frames"]
        print(f"  {c['a']:>7} > {c['b']:<14} press B on frames {w[0]}-{w[-1]} ({len(w)}-frame window)")


def read_results(files):
    found = {}
    for f in files:
        if f.endswith(".json"):
            for c in json.load(open(f))["combos"]:
                found[(c["a"], c["b"])] = c["frames"]
        else:
            for line in open(f, errors="replace"):
                parts = line.split()
                if len(parts) >= 4 and parts[0] == "combo" and parts[2] == ">":
                    ks = [int(x) for x in parts[4].split(",")] if len(parts) > 4 and parts[4] else []
                    found[(parts[1], parts[3])] = ks
    return found


def own_hits_until(chara):
    """A multi-hit normal (a gap in its attack-box frames) can pass the lab's test alone: its own second hit lands
    after k. For those, a frame k only counts once A's boxes are all done (k past its last box frame)."""
    out = {}
    for name, m in merged(chara).items():
        bf = m.get("box_frames") or []
        if any(b - a > 1 for a, b in zip(bf, bf[1:])):
            out[name] = bf[-1]
    return out


def build_all(files):
    by_chara = {}
    for f in files:
        by_chara.setdefault(json.load(open(f))["chara"], []).append(f)
    for chara in sorted(by_chara):
        build(chara, by_chara[chara])


def build(chara, files):
    """the press frame is the middle of the longest unbroken run of frames that combo: margin both ways."""
    out = REPO / "knowledge" / "sfiii3" / "combos.lua"
    table = {}
    if out.exists():
        for line in out.read_text().splitlines():
            if line.startswith("  ["):
                table[int(line[3:line.index("]")])] = line
    rows = []
    own = own_hits_until(chara)
    for (a, b), ks in sorted(read_results(files).items()):
        ks = [k for k in ks if k > own.get(a, 0)]
        if not ks:
            continue
        runs, cur = [], [ks[0]]
        for k in ks[1:]:
            if k == cur[-1] + 1:
                cur.append(k)
            else:
                runs.append(cur)
                cur = [k]
        runs.append(cur)
        best = max(runs, key=len)
        rows.append(f'{{ a = "{a}", b = "{b}", k = {best[len(best) // 2]}, window = {len(best)} }}')
    if rows:
        table[chara] = f"  [{chara}] = {{ {', '.join(rows)} }},"
    else:
        table.pop(chara, None)
    out.write_text("-- generated by tools/combos.py from lab combo searches; do not edit by hand.\n"
                   "-- a, b: moves; k: frame to press b (a pressed on frame 1); window: frames that combo around k.\n"
                   "return {\n" + "\n".join(table[c] for c in sorted(table)) + "\n}\n")
    print(f"chara {chara}: {len(rows)} verified combos -> {out.relative_to(REPO)}")


if __name__ == "__main__":
    if sys.argv[1] == "build-all":
        build_all(sys.argv[2:])
        sys.exit()
    if sys.argv[1] == "build":
        build(int(sys.argv[2]), sys.argv[3:])
        sys.exit()
    if sys.argv[1] == "candidates":
        c = candidates(int(sys.argv[2]))
        print(";".join(c))
        print(f"{len(c)} candidates", file=sys.stderr)
    else:
        results(sys.argv[2])
