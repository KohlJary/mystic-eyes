"""The kit map, by experiment: every move a character has, what it does, from the core.

    python tools/fastlab/kit.py sfiii3 <chara> [--sa 1|2|3] [--only discover]
        -> games/sfiii3/mystic-watch/kit-<chara>-sa<n>.json
    python tools/fastlab/kit.py build sfiii3   -> knowledge/sfiii3/kit.lua

Discovery: every input a character could have (12 normals; f/b/df/db + each button; each special motion + each
button; EX on the two-button presses; supers with a full bar) is pressed from the far state next to the same input
without its buttons. The first frame the animation differs is the move's start; a start animation already found
for a simpler input is the same move (qcf+LP that comes out as st.LP is st.LP). Meter spent marks EX and supers
apart from the plain special that shares an animation.

Then for each move, by experiment:
- frames (frames.py, the Lua lab's method): first active frame, active frames, total, advantage on block and hit
  by when each side can first jump;
- guard: blocked standing and crouching from the close state. Hit standing but blocked crouching = low; blocked
  standing but hit crouching = overhead; blocked both = mid; hit both = unblockable or a grab;
- reach: the farthest gap it touches a standing and a crouching reference character from (reach.py's ladder);
- damage: life taken by the whole move on a standing target from close, and its hit count;
- meter: bars spent.
Not yet: invincibility, cancel windows, projectile speed.
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lab as L  # noqa: E402
import frames as F  # noqa: E402
import reach as RC  # noqa: E402
from sf3 import P1, P2, STOCK  # noqa: E402

BTNS = ["LP", "MP", "HP", "LK", "MK", "HK"]
WATCH = L.REPO / "games" / "sfiii3" / "mystic-watch"


def rdp(b): return {"pre": [{"back": 1}, {"down": 1}], "press": {"down": 1, "back": 1, "btn": b}}


MOTIONS = {"qcf": L.qcf, "qcb": L.qcb, "dp": L.dp, "rdp": rdp, "hcf": L.hcf, "hcb": L.hcb, "360": L.spd,
           "charge b,f": lambda b: L.charge("back", "fwd", b), "charge d,u": lambda b: L.charge("down", "up", b)}


def candidates():
    out = []
    for st in ("st", "cr"):
        for b in BTNS:
            out.append((f"{st}.{b}", L.move_spec(f"{st}.{b}"), "normal"))
    for nm, dirs, down in (("f", {"fwd": 1}, False), ("b", {"back": 1}, False),
                           ("df", {"down": 1, "fwd": 1}, True), ("db", {"down": 1, "back": 1}, True)):
        for b in BTNS:
            out.append((f"{nm}.{b}", {"pre": [{"down": 1}] * 4 if down else [dirs], "press": dict(dirs, btn=b),
                                      "hold": {"down": 1} if down else {}}, "command"))
    for m, f in MOTIONS.items():
        for b in BTNS:
            out.append((f"{m}+{b}", f(b), "special"))
    for m, f in MOTIONS.items():
        for pair, (b1, b2) in (("P", ("LP", "MP")), ("K", ("LK", "MK"))):
            s = f(b1)
            s["press"] = dict(s["press"], btn2=b2)
            out.append((f"ex.{m}+{pair}", s, "ex"))
    for m, f in (("qcf2", L.qcf2), ("qcb2", L.qcb2)):
        for pair, b in (("P", "HP"), ("K", "HK")):
            out.append((f"{m}+{pair}", f(b), "super"))
    return out


def strip(spec):
    """the same input without its buttons: the control run"""
    def s(c): return {k: v for k, v in (c or {}).items() if k not in ("btn", "btn2")}
    return {"pre": [s(c) for c in spec.get("pre") or []], "press": s(spec["press"]), "hold": spec.get("hold") or {}}


class KitLab(F.FrameLab):
    def __init__(self, chara, p2, sa):
        super().__init__(chara, p2, sa)
        orig = self.core.load

        def load(st):                    # every run starts with a full bar: EX and supers need it, nothing else minds
            orig(st)
            self.fill_meter()
        self.core.load = load

    def trace(self, spec, st, frames=70):     # a super's bar is debited when its freeze ends (~44)
        self.core.load(st)
        s0 = self.ram.rb(STOCK)
        hold = spec.get("hold") or {}
        for c in spec.get("pre") or []:
            self.step(c, {})
        out = []
        for f in range(frames):
            self.step(spec["press"] if f == 0 else {"down": hold.get("down"), "fwd": hold.get("fwd"),
                                                    "back": hold.get("back")}, {})
            out.append(self.ram.rw(P1 + 0x202))
        return out, s0 - self.ram.rb(STOCK)

    def start_anim(self, spec):
        a, spent = self.trace(spec, self.far_state)
        b, _ = self.trace(strip(spec), self.far_state)
        for x, y in zip(a, b):
            if x != y:
                return x, spent
        return None, spent

    def damage_on_hit(self, spec):
        """life taken from a standing, non-blocking target from the close state, the whole move (every hit of it)"""
        rec = self.mrun(spec, None, "hit", None, 120)
        self.core.load(self.close_state)
        l0 = self.f(P2, "life")
        hold = spec.get("hold") or {}
        for c in spec.get("pre") or []:
            self.step(c, {})
        low = l0
        for f in range(120):
            self.step(spec["press"] if f == 0 else {"down": hold.get("down"), "fwd": hold.get("fwd"), "back": hold.get("back")}, {})
            low = min(low, self.f(P2, "life"))
        return l0 - low, max(r["h2"] for r in rec) - rec[0]["h2"]

    def guard(self, spec):
        res = {}
        for mode in ("standblock", "block"):
            rec = self.mrun(spec, None, mode, None, 90)
            h0 = rec[0]["h2"]
            ev = next((("hit" if r["h2"] > h0 else "block") for r in rec if r["h2"] > h0 or r["blk"] != 0), None)
            res[mode] = ev
        s, c = res["standblock"], res["block"]
        if s is None and c is None: return None
        if s == "block" and c == "block": return "mid"
        if s == "hit" and c == "block": return "low"
        if s == "block" and c == "hit": return "overhead"
        if s == "hit" and c == "hit": return "unblockable"
        return f"{s}/{c}"


def main(a):
    if a[:1] == ["build"]:
        return build(a[1])
    game, chara = a[0], int(a[1])
    assert game == "sfiii3", "the kit map is 3rd Strike first; the profile route comes next"
    sa = int(a[a.index("--sa") + 1]) if "--sa" in a else 1
    p2 = L.reference(game)
    t = time.time()
    lab = KitLab(chara, p2, sa)
    names = {}
    try:
        names = json.load(open(L.REPO / "knowledge" / game / "moves-anim.json"))["characters"].get(str(chara), {})
    except (OSError, ValueError, KeyError):
        pass
    seen, moves = {}, []
    for name, spec, kind in candidates():
        anim, spent = lab.start_anim(spec)
        if anim is None:
            continue
        key = (anim, spent > 0)
        if key in seen:
            continue
        seen[key] = name
        known = names.get(str(anim), {}).get("move")
        moves.append({"input": name, "kind": kind, "anim": anim, "name": known or name, "meter": spent, "spec": spec})
    print(f"{chara}: {len(moves)} moves found in {time.time() - t:.0f}s: " + ", ".join(m["name"] for m in moves), flush=True)
    if "--supers" in a:                                  # another super art: only its supers need measuring
        moves = [m for m in moves if m["kind"] == "super"]
    if "--only" not in a:
        rungs = RC.ladder(lab)
        for m in moves:
            spec = m["spec"]
            try:
                fr = lab.measure(m["name"], spec)
            except Exception as e:                       # one move's oddity mustn't lose the rest
                fr = {"error": str(e)}
            for k in ("first_active", "active", "total", "adv_block", "adv_hit", "contact", "travel"):
                m[k] = fr.get(k)
            m["guard"] = lab.guard(spec)
            m["damage"], m["hits"] = lab.damage_on_hit(spec)
            m["reach"] = {mode: RC.reach(lab, rungs, spec, mode, 90 if m["kind"] == "super" else 45)
                          for mode in ("stand", "crouchhit")}
            lab.state = lab.close_state
            print(f"  {m['name']:<14} {m['kind']:<8} start {m['first_active']} total {m['total']} "
                  f"block {m['adv_block']} hit {m['adv_hit']} dmg {m['damage']}x{m['hits']} guard {m['guard']} reach {m['reach']} meter {m['meter']}",
                  flush=True)
    out = WATCH / f"kit-{chara}-sa{sa}.json"
    json.dump({"game": game, "chara": chara, "p2": p2, "sa": sa, "moves": moves}, open(out, "w"), indent=1)
    print(f"-> {out.name} in {time.time() - t:.0f}s")


def lua_input(c):
    """{"down": 1, "btn": "LP"} -> { down = true, lp = true }"""
    parts = []
    for k, v in (c or {}).items():
        if k in ("btn", "btn2"):
            parts.append(f"{v.lower()} = true")
        elif v:
            parts.append(f"{k} = true")
    return "{ " + ", ".join(parts) + " }"


def build(game):
    """knowledge/<game>/kit.lua: [chara] = { moves }, each with its input and what the lab measured. Supers come
    from each super-art run (sa = which art they need); everything else from the SA1 run."""
    ref = L.reference(game)
    by = {}
    for f in sorted(WATCH.glob("kit-*-sa*.json")):
        r = json.load(open(f))
        if r.get("p2") != ref:
            continue
        for m in r["moves"]:
            if "guard" not in m:                         # discovery only: not measured
                continue
            if r["sa"] != 1 and m["kind"] != "super":
                continue
            m = dict(m, sa=r["sa"] if m["kind"] == "super" else None)
            by.setdefault(r["chara"], []).append(m)
    lines = ["-- generated by tools/fastlab/kit.py build: every move each character has, by experiment against chara "
             f"{ref}. start = first active", "-- frame, total = frames to recover on whiff, block/hit = advantage, "
             "guard = low/mid/overhead (blocked standing and crouching), rs/rc = reach",
             "-- vs standing/crouching (gap |x1 - x2|; nil = misses up close), dmg = life taken by the whole move, "
             "meter = bars, sa = the super art it needs.", "return {"]
    for c in sorted(by):
        lines.append(f"  [{c}] = {{")
        for m in by[c]:
            rs = (m["reach"] or {}).get("stand") or {}
            rc = (m["reach"] or {}).get("crouchhit") or {}
            sp = m["spec"]

            def v(x): return "nil" if x is None else (f'"{x}"' if isinstance(x, str) else str(x))
            pre = ", ".join(lua_input(x) for x in sp.get("pre") or [])
            lines.append(f'    {{ name = {v(m["name"])}, input = {v(m["input"])}, kind = {v(m["kind"])}, '
                         f'start = {v(m.get("first_active") or m.get("contact"))}, total = {v(m.get("total"))}, '
                         f'block = {v(m.get("adv_block"))}, hit = {v(m.get("adv_hit"))}, guard = {v(m.get("guard"))}, '
                         f'rs = {v(rs.get("gap"))}, rc = {v(rc.get("gap"))}, dmg = {v(m.get("damage"))}, '
                         f'hits = {v(m.get("hits"))}, meter = {v(m.get("meter"))}, sa = {v(m.get("sa"))},')
            lines.append(f'      pre = {{ {pre} }}, press = {lua_input(sp["press"])}, hold = {lua_input(sp.get("hold"))} }},')
        lines.append("  },")
    lines.append("}")
    out = L.REPO / "knowledge" / game / "kit.lua"
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out.relative_to(L.REPO)}: {len(by)} characters, {sum(len(x) for x in by.values())} moves")


if __name__ == "__main__":
    main(sys.argv[1:])
