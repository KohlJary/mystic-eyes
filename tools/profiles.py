"""Build knowledge/sfiii3/profiles.lua: a sparring profile per character, from the newest lab run of each.

usage: python tools/profiles.py <mystic-watch dir>
A profile picks the poke, anti-air and sweep normals, and a fireball / dragon-punch input if the lab found one.
Choices are rules over measured numbers (stated below), not hand-picked per character.
"""
import json
import pathlib
import sys

NAMES = {1: "Alex", 2: "Ryu", 3: "Yun", 4: "Dudley", 5: "Necro", 6: "Hugo", 7: "Ibuki", 8: "Elena", 9: "Oro",
         10: "Yang", 11: "Ken", 12: "Sean", 13: "Urien", 14: "Akuma", 16: "Chun-Li", 17: "Makoto", 18: "Q",
         19: "Twelve", 20: "Remy"}
KEN_POKE_REACH = 84          # Ken's cr.MK reach (lab run 2026-12-25): the brain's range bands were tuned around it
OUT = pathlib.Path(__file__).resolve().parent.parent / "knowledge" / "sfiii3" / "profiles.lua"


def normal(moves, name):
    m = moves.get(name)
    if not m or m.get("first_active") is None or m.get("total") is None:
        return None
    return {"name": name, "btn": name[3:], "down": name.startswith("cr."), "startup": m["first_active"] - 1,
            "total": m["total"], "reach": m.get("reach") or 0, "top": m.get("top") or 0}


def build(run):
    moves = {m["move"]: m for m in run["moves"]}
    normal_anims = {m.get("anim") for k, m in moves.items() if k[:3] in ("st.", "cr.")}
    # poke: fast (startup <= 8) mid/low normal with the best reach, 2 units of reach per frame of startup
    pokes = [n for n in (normal(moves, k) for k in ("cr.MK", "cr.MP", "st.MK", "cr.LK", "st.MP")) if n and n["startup"] <= 8]
    poke = max(pokes, key=lambda n: n["reach"] - 2 * n["startup"], default=None)
    # anti-air: quick (startup <= 10) normal whose box reaches highest, 3 units per frame of startup
    aas = [n for n in (normal(moves, k) for k in ("cr.HP", "st.HP", "st.MP", "st.MK", "st.HK", "cr.MP")) if n and n["startup"] <= 10]
    aa = max(aas, key=lambda n: n["top"] - 3 * n["startup"], default=None)
    sweep = normal(moves, "cr.HK")

    def special(k):
        m = moves.get(k)
        return m and m.get("anim") is not None and m["anim"] not in normal_anims and m.get("total")

    # a ranged tool, by effect: from the far gap (beyond any normal) it still touches a standing-blocking P2, and
    # I didn't travel there (that's a rush). Runs before the far probe fall back to the old, looser test.
    probed = any("far_contact" in m for m in moves.values())
    def ranged(k):
        m = moves[k]
        if probed:
            return m.get("far_contact") is not None and (m.get("first_active") is None or (m.get("travel") or 0) < 60)
        return m.get("first_active") is None and m.get("contact") is not None
    cands = [k for k in moves if special(k) and ranged(k)]
    fireball = min(cands, key=lambda k: (moves[k].get("far_contact") or 99, moves[k]["total"]), default=None)
    rushes = [k for k in moves if special(k) and moves[k].get("first_active") is not None
              and (moves[k].get("travel") or 0) >= 60 and k not in cands]
    rush = min(rushes, key=lambda k: moves[k]["first_active"], default=None)
    dp = next((k for k in ("dp+LP", "shoryu.LP") if special(k) and moves[k].get("first_active") is not None
               and moves[k]["first_active"] - 1 <= 5 and (moves[k].get("top") or 0) >= 110), None)
    # a command grab, by effect: a special with no attack box that still took hold of P2 from the close state.
    # The simplest input that does it wins (a half circle before a 360: no prejump to risk).
    grab = next((k for k in ("hcb+LP", "hcf+LP", "hcb+LK", "hcf+LK", "360+LP", "360+LK")
                 if special(k) and moves[k].get("first_active") is None and moves[k].get("contact") is not None), None)
    def as_input(k):   # Ken's lab names his specials; the brain wants inputs
        if not k:
            return k
        for nm, motion in (("hadoken.", "qcf+"), ("shoryu.", "dp+"), ("tatsu.", "qcb+")):
            if k.startswith(nm):
                return motion + k[len(nm):]
        return k
    dp, fireball, rush = as_input(dp), as_input(fireball), as_input(rush)
    return {"poke": poke, "aa": aa, "sweep": sweep, "fireball": fireball, "rush": rush, "dp": dp, "grab": grab,
            "scale": round((poke["reach"] if poke else KEN_POKE_REACH) / KEN_POKE_REACH, 3)}


def lua(v):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v)
    items = [f'{k} = {lua(x)}' for k, x in v.items() if x is not None]
    return "{ " + ", ".join(items) + " }"


def main(d):
    newest = {}
    for f in sorted(pathlib.Path(d).glob("lab-*.json")):
        try:
            run = json.load(open(f))
        except Exception:
            continue
        if not any("reach" in m or "far_contact" in m for m in run["moves"]):
            continue                      # runs before reach was measured
        # runs merge per character, newest move wins: a specials-only rerun updates specials, keeps normals
        name, old = newest.get(run["chara"], (None, None))
        if old:
            byname = {m["move"]: m for m in old["moves"]}
            byname.update({m["move"]: m for m in run["moves"]})
            run = dict(run, moves=list(byname.values()))
            f = pathlib.Path(f"{name}+{f.name}")
        newest[run["chara"]] = (f.name, run)
    lines = ["-- generated by tools/profiles.py from lab runs; do not edit by hand. One sparring profile per character.",
             "return {"]
    for c in sorted(newest):
        name, run = newest[c]
        p = build(run)
        lines.append(f"  [{c}] = {lua(p)},  -- {NAMES.get(c, c)} ({name})")
        print(f"{NAMES.get(c, c):8} poke {p['poke'] and p['poke']['name']} aa {p['aa'] and p['aa']['name']} "
              f"fireball {p['fireball']} dp {p['dp']} grab {p['grab']} scale {p['scale']}")
    lines.append("}")
    OUT.write_text("\n".join(lines) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
