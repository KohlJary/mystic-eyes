"""The eyes' move table: animation id -> move, per character, built from the lab's results.

What a person sees when the other player attacks is which move it is. The game shows that as an animation id
(perception's `anim`, the same word the watcher logs), and the lab recorded the id each move starts with. This
tool joins the newest normals run and the newest specials run per character into one table:

    knowledge/<game>/moves-anim.json  {"spec": "0.2", "game": ..., "characters": {chara: {anim: move record}}}

A move record carries the name and the traits the brain uses without caring which game it's in: kind (normal,
command, special, throw), startup (first active frame), adv_block, adv_hit, reach, top. A special input whose id
equals a normal's id didn't produce a special (the character doesn't have that motion), so it's left out.

usage: python tools/moveids.py build [--game sfiii3]
       python tools/moveids.py check <watcher.jsonl ...>   name every P1 attack start and compare with the inputs
"""
import collections
import glob
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"


def newest_runs(watch=WATCH):
    best = collections.defaultdict(dict)
    for f in sorted(glob.glob(str(watch / "lab-*.json"))):
        m = re.match(r"lab-(\d+)-(\d{8}-\d{6})(?:-(\w+))?\.json$", pathlib.Path(f).name)
        if not m:
            continue
        c, _, tag = m.groups()
        kind = "specials" if tag and tag.startswith("sp") else "normals" if not tag else None
        if kind:
            best[int(c)][kind] = f      # sorted by time, so the newest wins
    return best


def kind_of(name):
    pre = name.split(".")[0] if "." in name else ""
    if pre in ("f", "b", "df", "db"):
        return "command"
    if pre in ("st", "cr", "j", "cl", "far"):
        return "normal"
    return "special"          # qcf+LP, charge b,f+LP, or a named one like hadoken.LP


def build(game="sfiii3"):
    out = {"spec": "0.2", "game": game, "source": "lab runs (lab-<chara>-*.json): the anim id at the move's 2nd frame",
           "characters": {}}
    for c, runs in sorted(newest_runs().items()):
        table, normal_ids = {}, set()
        for kind in ("normals", "specials"):
            if kind not in runs:
                continue
            try:
                d = json.loads(pathlib.Path(runs[kind]).read_text())
            except ValueError:
                continue
            for mv in d.get("moves", []):
                a, name = mv.get("anim"), mv.get("move")
                if a is None or not name:
                    continue
                k = kind_of(name)
                if k == "special" and a in normal_ids:
                    continue                 # the motion came out as a normal: not this character's special
                if k != "special":
                    normal_ids.add(a)
                if str(a) in table:
                    continue                 # first name for an id wins (normals before specials)
                table[str(a)] = {"move": name, "kind": k, "startup": mv.get("first_active"),
                                 "adv_block": mv.get("adv_block"), "adv_hit": mv.get("adv_hit"),
                                 "reach": mv.get("reach"), "top": mv.get("top")}
        out["characters"][str(c)] = table
    p = REPO / "knowledge" / game / "moves-anim.json"
    p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"{p.relative_to(REPO)}: {sum(len(t) for t in out['characters'].values())} moves over "
          f"{len(out['characters'])} characters")
    return out


# ---- check: the eyes' names against the inputs a watcher log recorded
BTN = {1: "LP", 2: "MP", 4: "HP", 8: "LK", 16: "MK", 32: "HK"}


def pressed(hist):
    """the newest button press in the last 8 frames and the stick then: (buttons, dir, flip) or None."""
    for k in range(len(hist) - 1, max(0, len(hist) - 9), -1):
        new = hist[k]["btn"] & ~hist[k - 1]["btn"]
        if new:
            return [v for m, v in BTN.items() if new & m], hist[k]["dir"], hist[k]["flip"]
    return None


def agrees(name, kind, press, air):
    """does the named move fit what was pressed? Buttons must match; stance must match for normals."""
    btns, d, flip = press
    mb = name.split("+")[-1] if "+" in name else name.split(".")[-1]
    if mb not in btns:
        return False
    if kind == "special":
        return True                          # the motion isn't checked: the button is
    stance = "j" if air else "cr" if d in (1, 2, 3) else "st"
    pre = name.split(".")[0]
    if pre in ("f", "b", "df", "db"):
        toward = (d in (3, 6, 9)) == (flip == 1)   # flip 1: facing right (perception: facing 1 = right)
        want = "f" if pre in ("f", "df") else "b"
        return stance != "j" and (("f" if toward else "b") == want) and d not in (2, 5, 8)
    return pre == stance or (pre in ("st", "cl", "far") and stance == "st")


def check(files):
    table = json.loads((REPO / "knowledge" / "sfiii3" / "moves-anim.json").read_text())["characters"]
    n = named = ok = 0
    miss = collections.Counter()
    for f in files:
        hist = []
        for line in open(f):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if "t" not in r:
                continue
            p = r["p1"]
            if hist and p["atk"] and not hist[-1]["atk"]:
                press = pressed(hist + [p])
                if press:
                    n += 1
                    mv = table.get(str(p["chara"]), {}).get(str(p["anim"]))
                    if mv:
                        named += 1
                        if agrees(mv["move"], mv["kind"], press, p["y"] > 0):
                            ok += 1
                        else:
                            miss[(p["chara"], mv["move"], "+".join(press[0]), press[1])] += 1
                    else:
                        miss[(p["chara"], "unnamed", "+".join(press[0]), press[1])] += 1
            hist.append(p)
            hist = hist[-12:]
    print(f"attack starts with a press: {n}; named: {named} ({named / max(n, 1):.0%}); "
          f"named and agreeing with the inputs: {ok} ({ok / max(named, 1):.0%} of named)")
    for k, v in miss.most_common(15):
        print("  ", v, k)
    return n, named, ok


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        build()
    elif sys.argv[1:2] == ["check"]:
        check(sys.argv[2:])
    else:
        print(__doc__)
