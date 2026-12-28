"""The fast lab, game-neutral: a game's profile (games/<id>/fastlab.json: RAM layout, player structs, fields, meter,
buttons, core options) plus a boot route, and the combo test and search run on any game the core plays.

A game adds a profile and a boot (how to get from power-on to a round with the characters it wants, walked in to the
close spacing); everything after that (stepping with facing-relative directions, the run, the chain test, the
search) lives here. games/sfiii3 + sf3.py is the first; the scan (scan.py) is what writes the next one's profile.

Same rules as the Lua lab: P1 does the chain from the close state, P2 holds up from the first hit on (crouching until
then for "crouchhit"), a chain combos when P2 stays grounded to the last hit, the first hit lands before the second
press, every later move lands after its own press, and a super or EX move spends stock.
"""
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import retro  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
PAD = {"B": retro.B, "Y": retro.Y, "SELECT": retro.SELECT, "START": retro.START, "A": retro.A, "X": retro.X,
       "L": retro.L, "R": retro.R, "L2": retro.L2, "R2": retro.R2, "L3": retro.L3, "R3": retro.R3}
CORES = {"fbneo": "~/.config/retroarch/cores/fbneo_libretro.so"}
ROM_DIRS = ["~/.var/app/com.fightcade.Fightcade/data/ROMs/fbneo"]


def _num(v):
    return int(v, 16) if isinstance(v, str) and v.startswith("0x") else v


def load_profile(game):
    """games/<game>/fastlab.json, with hex strings as numbers and the core and ROM resolved to local files"""
    d = json.load(open(REPO / "games" / game / "fastlab.json"))
    def conv(x):
        if isinstance(x, dict): return {k: conv(v) for k, v in x.items() if not k.startswith("_")}
        if isinstance(x, list): return [conv(v) for v in x]
        return _num(x)
    p = conv(d)
    env = "MYSTIC_" + game.upper() + "_ROM"
    p["core_path"] = os.path.expanduser(os.environ.get("MYSTIC_FBNEO_CORE", CORES[p.get("core", "fbneo")]))
    rom = os.environ.get(env) or os.environ.get("MYSTIC_ROM")
    if not rom:
        dirs = ROM_DIRS + [x for x in os.environ.get("MYSTIC_ROM_DIRS", "").split(":") if x]
        rom = next((os.path.join(os.path.expanduser(r), p["rom"]) for r in dirs
                    if os.path.exists(os.path.join(os.path.expanduser(r), p["rom"]))), p["rom"])
    p["rom_path"] = os.path.expanduser(rom)
    return p


# ---- the reference target per game: measurements are made against one character, and the others' widths are
# taken relative to it. 3rd Strike: Ken (11). A game without one uses whoever its round boots with on P2.
REFERENCE = {"sfiii3": 11}


def reference(game, d=None):
    """the reference id: the table above, else the P2 most of games/<game>/mystic-watch/<kind>-*-vs-*.json share"""
    if game in REFERENCE:
        return REFERENCE[game]
    import collections
    import re as _re
    d = d or (REPO / "games" / game / "mystic-watch")
    c = collections.Counter(int(m.group(1)) for f in d.glob("*-vs-*.json")
                            for m in [_re.search(r"-vs-(\d+)", f.name)] if m)
    return c.most_common(1)[0][0] if c else None


def throw_spec(game):
    """forward throw, where a miss whiffs: 3rd Strike's f + LP+LK. Games that throw with f + HP (Vampire Savior) give
    a standing HP out of range, which hits from farther, so "touched" can't tell grab from strike: no spec until the
    lab can see a grab (None: reach.py skips the throw)."""
    if game == "sfiii3":
        return {"press": {"fwd": 1, "btn": "LP", "btn2": "LK"}, "hold": {}}
    return None


# ---- move specs (lab.lua's notation; the motions are the same in every Capcom-style game) -------------------------
def cmd(d, b): return {"pre": [{d: 1}], "press": {d: 1, "btn": b}}
def qcf(b): return {"pre": [{"down": 1}, {"down": 1, "fwd": 1}], "press": {"fwd": 1, "btn": b}}
def qcb(b): return {"pre": [{"down": 1}, {"down": 1, "back": 1}], "press": {"back": 1, "btn": b}}
def hcb(b): return {"pre": [{"fwd": 1}, {"down": 1, "fwd": 1}, {"down": 1}, {"down": 1, "back": 1}], "press": {"back": 1, "btn": b}}
def hcf(b): return {"pre": [{"back": 1}, {"down": 1, "back": 1}, {"down": 1}, {"down": 1, "fwd": 1}], "press": {"fwd": 1, "btn": b}}
def spd(b): return {"pre": [{"fwd": 1}, {"down": 1, "fwd": 1}, {"down": 1}, {"down": 1, "back": 1}, {"back": 1}, {"up": 1, "back": 1}],
                    "press": {"up": 1, "btn": b}}
def dp(b): return {"pre": [{"fwd": 1}, {"down": 1}, {"down": 1, "fwd": 1}], "press": {"down": 1, "fwd": 1, "btn": b}}
def charge(d1, d2, b): return {"pre": [{d1: 1}] * 50, "press": {d2: 1, "btn": b}}
def qcf2(b): return {"pre": [{"down": 1}, {"down": 1, "fwd": 1}, {"fwd": 1}, {}, {"down": 1}, {"down": 1, "fwd": 1}], "press": {"fwd": 1, "btn": b}}
def qcb2(b): return {"pre": [{"down": 1}, {"down": 1, "back": 1}, {"back": 1}, {}, {"down": 1}, {"down": 1, "back": 1}], "press": {"back": 1, "btn": b}}
def ex(m, b, b2):
    s = m(b)
    s["press"] = dict(s["press"], btn2=b2)
    return s


EXTRA = {"b.MK": cmd("back", "MK"), "f.MK": cmd("fwd", "MK"), "f.HK": cmd("fwd", "HK"),
         "hadoken.LP": qcf("LP"), "hadoken.HP": qcf("HP"), "shoryu.LP": dp("LP"), "shoryu.MP": dp("MP"), "shoryu.HP": dp("HP"),
         "tatsu.LK": qcb("LK"), "tatsu.MK": qcb("MK"), "tatsu.HK": qcb("HK")}
GENERIC = {"qcf+LP": qcf("LP"), "qcf+HP": qcf("HP"), "qcf+LK": qcf("LK"), "qcf+HK": qcf("HK"),
           "qcb+LP": qcb("LP"), "qcb+LK": qcb("LK"), "qcb+HK": qcb("HK"), "dp+LP": dp("LP"), "dp+LK": dp("LK"),
           "charge b,f+LP": charge("back", "fwd", "LP"), "charge b,f+LK": charge("back", "fwd", "LK"),
           "charge d,u+LK": charge("down", "up", "LK"), "charge d,u+LP": charge("down", "up", "LP"),
           "hcb+LP": hcb("LP"), "hcb+LK": hcb("LK"), "hcf+LP": hcf("LP"), "hcf+LK": hcf("LK"), "360+LP": spd("LP"), "360+LK": spd("LK")}
SUPERS = {"qcf2+P": qcf2("HP"), "qcf2+K": qcf2("HK"), "qcb2+P": qcb2("HP"), "qcb2+K": qcb2("HK"),
          "ex.qcf+P": ex(qcf, "LP", "MP"), "ex.qcf+K": ex(qcf, "LK", "MK"), "ex.qcb+P": ex(qcb, "LP", "MP"),
          "ex.qcb+K": ex(qcb, "LK", "MK"), "ex.dp+P": ex(dp, "LP", "MP"), "ex.dp+K": ex(dp, "LK", "MK")}
SPECS = {**EXTRA, **GENERIC, **SUPERS}


def move_spec(name):
    if name in SPECS:
        return SPECS[name]
    if len(name) == 5 and name[2] == "." and name[:2] in ("st", "cr"):
        d = name[:2] == "cr"
        return {"pre": [{"down": 1}] * 4 if d else [], "press": {"down": d, "btn": name[3:]}, "hold": {"down": d} if d else {}}
    return None


class Lab:
    """One game on the core. Subclasses supply boot(), which must leave self.state (the close state) and self.gap."""

    def __init__(self, profile, workdir=None):
        self.P = profile
        wd = workdir or f"/tmp/mystic-fastlab-{os.getpid()}"
        self.core = retro.Core(profile["core_path"], profile["rom_path"], wd, options=profile.get("options"))
        ram = profile["ram"]
        self.ram = retro.RAM(self.core, ram["base"], ram["xor"])
        self.P1, self.P2 = profile["players"]
        self.fields = profile["fields"]
        self.btn = {k: PAD[v] for k, v in profile["buttons"].items()}
        m = profile.get("meter") or {}
        self.STOCK, self.STOCK_HUD, self.STOCK_MAX = m.get("stock"), m.get("stock_hud"), m.get("stock_max")
        self._life_prev, self._hitcount = None, 0

    # ---- fields
    def f(self, base, name):
        off, kind = self.fields[name][:2]
        r = self.ram
        return {"u8": r.rb, "s8": r.rbs, "u16": r.rw, "s16": r.rws, "u32": r.rd}[kind](base + off)

    def x(self, b): return self.f(b, "x")

    def y(self, b):
        """height off the ground: 0 standing, > 0 airborne (a profile can give the rest value and which way is up)"""
        spec = self.fields["y"]
        v = self.f(b, "y")
        return (v - spec[3]) * spec[4] if len(spec) >= 5 else v

    def facing_right(self, base):
        if "facing" in self.fields:
            return self.f(base, "facing") == 1
        other = self.P2 if base == self.P1 else self.P1          # no facing field: face the other player
        return self.x(base) < self.x(other)

    def hits(self, b):
        """P2's hit count: the game's own counter if the profile has one, else a count of life drops"""
        if "hits" in self.fields:
            return self.f(b, "hits")
        life = self.f(b, "life")
        if self._life_prev is not None and life < self._life_prev:
            self._hitcount += 1
        self._life_prev = life
        return self._hitcount

    def damage(self, before, after):
        return (before - after) % 256 if self.fields["life"][1] == "u8" else before - after
    def stock(self): return self.ram.rb(self.STOCK) if self.STOCK else 0

    # ---- inputs
    def step(self, c1=None, c2=None):
        """one frame with these inputs (directions relative to facing, read before the frame like the Lua lab)"""
        for port, (base, c) in enumerate(((self.P1, c1), (self.P2, c2))):
            pad = self.core.pad[port]
            pad.clear()
            if not c:
                continue
            r = self.facing_right(base)
            if c.get("fwd"): pad.add(retro.RIGHT if r else retro.LEFT)
            if c.get("back"): pad.add(retro.LEFT if r else retro.RIGHT)
            if c.get("up"): pad.add(retro.UP)
            if c.get("down"): pad.add(retro.DOWN)
            if c.get("btn"): pad.add(self.btn[c["btn"]])
            if c.get("btn2"): pad.add(self.btn[c["btn2"]])
        self.core.run(1)

    def walk_in(self, gap):
        for _ in range(60): self.step()
        for _ in range(300):
            if abs(self.x(self.P1) - self.x(self.P2)) <= gap:
                break
            self.step({"fwd": 1})
        for _ in range(40): self.step()
        self.state = self.core.save()
        self.gap = abs(self.x(self.P1) - self.x(self.P2))

    def fill_meter(self):
        if not self.STOCK: return
        r = self.ram
        n = max(r.rb(self.STOCK_MAX), 1) if self.STOCK_MAX else 1
        r.wb(self.STOCK, n)
        if self.STOCK_HUD: r.wb(self.STOCK_HUD, n)

    def load(self, st=None, meter=False):
        self.core.load(st or self.state)
        if meter:
            self.fill_meter()

    # ---- one run (lab.lua's run with jump_at.after_hit)
    def run(self, mv, p2mode, frames, meter=False, stop_air_before=None, after_hit=None):
        self.load(meter=meter)
        P2 = self.P2
        hold = mv.get("hold") or {}
        p2hold = {}
        if p2mode == "crouchhit":
            p2hold = {"down": 1}
            for _ in range(10): self.step({}, p2hold)
        for c in mv.get("pre") or []:
            self.step(c, p2hold)
        rec = []
        self._life_prev, self._hitcount = None, 0
        h2_0, hit_seen, last_hit = self.hits(P2), False, 0
        script = mv.get("script") or {}
        for f in range(1, frames + 1):
            c1 = {"down": hold.get("down"), "fwd": hold.get("fwd"), "back": hold.get("back")}
            if f == 1: c1 = mv["press"]
            if f in script: c1 = script[f]
            c2 = (after_hit or {"up": 1}) if hit_seen else ({"down": 1} if p2mode == "crouchhit" else {})
            self.step(c1, c2)
            row = (self.hits(P2), self.y(P2), self.f(P2, "life"), self.stock())
            rec.append(row)
            if row[0] != h2_0: hit_seen = True
            if stop_air_before and f < stop_air_before and row[1] > 0:
                break                                    # airborne before the last press: no combo already
            if stop_air_before and f > stop_air_before:
                if row[0] != rec[-2][0]: last_hit = f
                if last_hit > stop_air_before and f - last_hit >= 45:
                    break                                # 45 quiet frames after a hit from the last move: it's over
        return rec

    def chain_mv(self, names, ks):
        A = move_spec(names[0])
        if not A: return None
        script = {}
        for name, k in zip(names[1:], ks[1:]):
            B = move_spec(name)
            if not B: return None
            pre = B.get("pre") or []
            for j, c in enumerate(pre):
                script[k - len(pre) + j] = c
            script[k] = B["press"]
            if B.get("hold"):
                for f in range(k + 1, k + 31): script[f] = B["hold"]
        return {"pre": A.get("pre"), "press": A["press"], "hold": A.get("hold"), "script": script}

    # A combo: once hit, the dummy tries to block, crouching in one run and standing in the other, and every move
    # still lands in both. (It used to try to jump; a jump's grounded startup frames can be hit, so 1-3 frame gaps a
    # player could block counted: re-tested that way, a third of Ken's two-hit combos weren't true, bet #308.)
    BLOCKS = ({"back": 1, "down": 1}, {"back": 1})

    def chain_test(self, names, ks, p2mode, meter=False):
        dmg = 0
        for guard in self.BLOCKS:
            ok, d = self._chain_once(names, ks, p2mode, meter, guard)
            if not ok: return False, 0
            dmg = max(dmg, d)
        return True, dmg

    def _chain_once(self, names, ks, p2mode, meter, after_hit):
        mv = self.chain_mv(names, ks)
        if not mv: return False, 0
        rec = self.run(mv, p2mode, ks[-1] + 100, meter, stop_air_before=ks[-1], after_hit=after_hit)
        F = len(rec)
        if F < ks[-1]: return False, 0
        at = lambda f: rec[f - 1]                        # frames are 1-based, like the Lua lab
        hitf = [f for f in range(2, F + 1) if at(f)[0] > at(f - 1)[0]]
        if len(hitf) < len(names): return False, 0
        last = hitf[-1]
        if any(at(f)[1] > 0 for f in range(1, last + 1)): return False, 0
        if hitf[0] >= ks[1]: return False, 0
        for i in range(1, len(names)):
            lo, hi = ks[i], ks[i + 1] if i + 1 < len(ks) else F
            if not any(lo < f <= hi for f in hitf): return False, 0
            if names[i] in SUPERS:
                s0 = at(max(ks[i] - 1, 1))[3]
                if not any(at(f)[3] < s0 for f in range(ks[i], min(F, hi) + 1)): return False, 0
        return True, self.damage(at(1)[2], at(F)[2])

    def real_metered(self):
        out = {}
        for name, s in SUPERS.items():
            self.load(meter=True)
            s0, spent = self.stock(), False
            for c in s.get("pre") or []: self.step(c)
            self.step(s["press"])
            for _ in range(150):                            # the super flash comes before the stock drops
                self.step()
                if self.stock() < s0:
                    spent = True
                    break
            out[name] = spent
        return out


def mash(core, clock, hold=6, coin=retro.SELECT, start=retro.START, confirm=retro.Y):
    """the scan's menu mash, one frame of it: coin, start and confirm on both ports on a 90-frame cycle (presses held
    `hold` frames: CPS2 misses 1-frame coin and start presses)"""
    t = clock % 90
    for p in (0, 1):
        core.pad[p].clear()
        if 5 + p * 5 <= t < 5 + p * 5 + hold: core.pad[p].add(coin)
        elif 50 + p * 5 <= t < 50 + p * 5 + hold: core.pad[p].add(start)
        elif 30 + p * 10 <= t < 30 + p * 10 + 4 or 70 + p * 10 <= t < 70 + p * 10 + 4: core.pad[p].add(confirm)


DIRS = {"down": retro.DOWN, "up": retro.UP, "left": retro.LEFT, "right": retro.RIGHT}


def taps(core, port, route, gap=12):
    """move a select cursor the way a player does: each (direction, count), one tap every `gap` frames"""
    for d, n in route:
        for _ in range(n):
            for j in range(gap):
                core.pad[0].clear(); core.pad[1].clear()
                if j < 3: core.pad[port].add(DIRS[d])
                core.run(1)


class ReplayLab(Lab):
    """A game whose route to a round is the scan's: the same mash, replayed frame for frame (emulation is
    deterministic, so it lands in the same round every time), with the cursor routes the scan found for the
    characters asked for, then walk in to the close spacing."""

    def __init__(self, profile, p1=None, p2=None, workdir=None):
        super().__init__(profile, workdir)
        self.p1, self.p2 = p1, p2
        self.boot()

    def boot(self):
        b, c = self.P["boot"], self.core
        hold, sel = b.get("hold", 6), b.get("select")
        if sel and (self.p1 is not None or self.p2 is not None):
            for clock in range(sel["frame"]):
                mash(c, clock, hold); c.run(1)
            for port, want in ((0, self.p1), (1, self.p2)):
                if want is not None:
                    route = sel["routes"][port].get(str(want))
                    if route is None:
                        raise ValueError(f"no route to character {want} for P{port + 1}")
                    taps(c, port, route)
            for clock in range(sel["frame"], sel["frame"] + sel["after"]):
                mash(c, clock, hold); c.run(1)
        else:
            for clock in range(b["frames"]):
                mash(c, clock, hold); c.run(1)
        for p in (0, 1): c.pad[p].clear()
        c.run(b.get("settle", 300))
        if sel:
            idf = sel["id"]
            got = (self.ram.rb(self.P1 + idf), self.ram.rb(self.P2 + idf))
            for want, g, who in ((self.p1, got[0], "P1"), (self.p2, got[1], "P2")):
                if want is not None and g != want:
                    raise RuntimeError(f"{who} came out as character {g}, not {want}")
            self.chara = got
        self.walk_in(b.get("close_gap", 60))


def parse(item):
    out = []
    for part in item.split(">"):
        name, _, k = part.partition("@")
        if "-" in k:
            lo, hi = k.split("-")
            out.append((name, int(lo), int(hi)))
        else:
            out.append((name, int(k) if k else 1, None))
    return out


def search(lab, items, p2mode, meter, real=None, log=None):
    """each item "A>B@k>C@lo-hi": sample the last press every other frame, then walk out from each frame that works"""
    results = []
    for item in items:
        ch = parse(item)
        names = [c[0] for c in ch]
        if len(ch) < 2 or ch[-1][2] is None: continue
        if real is not None and any(n in SUPERS and not real.get(n) for n in names): continue
        ks = [c[1] for c in ch]
        lo, hi = ch[-1][1], ch[-1][2]
        res = {}
        def at(k):
            if k < lo or k > hi: return False
            if k not in res:
                good, d = lab.chain_test(names, ks[:-1] + [k], p2mode, meter)
                res[k] = d if good else False
            return res[k]
        for k in range(lo, hi + 1, 2):
            if at(k):
                j = k - 1
                while at(j): j -= 1
                j = k + 1
                while at(j): j += 1
        ok = [k for k in range(lo, hi + 1) if res.get(k)]
        prefix = item.rsplit(">", 1)[0]
        results.append({"a": names[0], "b": names[-1], "prefix": prefix, "n": len(names), "frames": ok,
                        "dmg": [res[k] for k in ok]})
        if log: log(f"combo {prefix} > {names[-1]} {','.join(map(str, ok))}")
    return results
