"""The combo lab on the native FBNeo core: games/sfiii3/lab.lua's combo test, frame for frame, run with no display
and no frame limit (about 50x the Fightcade lab). It finds; the Fightcade lab verifies what it finds.

    python tools/fastlab/sf3.py combos <chara> <run> [--out file]   one combo_ext run (sa1/sa2/sa3/crouch)
    python tools/fastlab/sf3.py agree <combos-*.json>                re-test a Fightcade lab result here; report agreement

Same rules as the Lua lab: P1 does the chain from the close state (gap 50, after walking in), P2 holds up from the
first hit on (crouching until then for "crouch"), a chain combos when P2 stays grounded to the last hit, the first hit
lands before the second press, every later move lands after its own press, and a super or EX move spends stock.
The ROM and the core are the user's own local files; nothing here ships them.
"""
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import retro  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
CORE = os.path.expanduser(os.environ.get("MYSTIC_FBNEO_CORE", "~/.config/retroarch/cores/fbneo_libretro.so"))
ROM = os.path.expanduser(os.environ.get("MYSTIC_SF3_ROM", "~/.var/app/com.fightcade.Fightcade/data/ROMs/fbneo/sfiii3nr1.zip"))
P1, P2 = 0x02068C6C, 0x02069104
SEL_STATE, SEL_ID = (0x0201553D, 0x02015545), (0x02011387, 0x02011388)
GAUGE, STOCK, STOCK_HUD, STOCK_MAX = 0x020695B5, 0x020695BF, 0x020286AB, 0x020695BD
BTN = {"LP": retro.Y, "MP": retro.X, "HP": retro.L, "LK": retro.B, "MK": retro.A, "HK": retro.R}
CLOSE = 50


# ---- move specs (lab.lua's) -------------------------------------------------------------------------------------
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
    def __init__(self, p1, p2=11, sa=1, workdir=None):
        wd = workdir or f"/tmp/mystic-fastlab-{os.getpid()}"
        # SOCD off: the core otherwise turns up+down (and a down-to-up flip) into a neutral frame, which the
        # Fightcade engine doesn't; with it off a crouch-to-jump takes 5 frames in both (lab jump probe)
        self.core = retro.Core(CORE, ROM, wd, options={"fbneo-socd": "disabled"})
        self.ram = retro.RAM(self.core)
        self.p1, self.p2, self.sa = p1, p2, sa
        self.boot()

    # ---- inputs
    def facing_right(self, base):
        return self.ram.rbs(base + 0x0A) == 1

    def step(self, c1=None, c2=None):
        """one frame with these inputs (directions relative to facing, read before the frame like the Lua lab)"""
        for port, (base, c) in enumerate(((P1, c1), (P2, c2))):
            pad = self.core.pad[port]
            pad.clear()
            if not c:
                continue
            r = self.facing_right(base)
            if c.get("fwd"): pad.add(retro.RIGHT if r else retro.LEFT)
            if c.get("back"): pad.add(retro.LEFT if r else retro.RIGHT)
            if c.get("up"): pad.add(retro.UP)
            if c.get("down"): pad.add(retro.DOWN)
            if c.get("btn"): pad.add(BTN[c["btn"]])
            if c.get("btn2"): pad.add(BTN[c["btn2"]])
        self.core.run(1)
        self.ram.snap()

    # ---- setup: boot, pick, walk in, save
    def in_match(self):
        r = self.ram
        return (r.rb(0x020154C6) == 0xFF or r.rb(0x020154C8) == 0xFF) and r.rb(0x020154A7) == 0x02

    def boot(self):
        r, c = self.ram, self.core
        downs, last = 0, None
        for clock in range(20000):
            t = clock % 90
            for p in (0, 1):
                c.pad[p].clear()
            for p in (0, 1):
                st = r.rb(SEL_STATE[p])
                if st in (2, 4):
                    ready = True
                    if p == 0 and st == 4 and self.sa > 1:
                        ready = False
                        last = clock if last is None else last
                        if downs < self.sa - 1:
                            if clock - last >= 20:
                                c.pad[0].add(retro.DOWN); downs += 1; last = clock
                        elif clock - last >= 20:
                            ready = True
                    if ready and t == 30 + (p + 1) * 10:
                        c.pad[p].add(retro.Y)
                elif t == 5 + (p + 1) * 5:
                    c.pad[p].add(retro.SELECT)
                elif t == 50 + (p + 1) * 5:
                    c.pad[p].add(retro.START)
            c.run(1)
            r.snap()
            dirty = False
            for p, want in ((0, self.p1), (1, self.p2)):
                if 3 <= r.rb(SEL_STATE[p]) <= 5 and r.rb(SEL_ID[p]) != want:
                    r.wb(SEL_ID[p], want); dirty = True
            if dirty:
                r.commit(); r.snap()
            if clock > 200 and self.in_match():
                break
        else:
            raise RuntimeError("never reached a round")
        for _ in range(60): self.step()
        for _ in range(300):
            if abs(self.x(P1) - self.x(P2)) <= CLOSE:
                break
            self.step({"fwd": 1})
        for _ in range(40): self.step()
        self.chara = r.rw(P1 + 0x3C0)
        self.state = self.core.save()
        self.gap = abs(self.x(P1) - self.x(P2))

    def x(self, b): return self.ram.rws(b + 0x64)
    def y(self, b): return self.ram.rws(b + 0x68)

    def fill_meter(self):
        r = self.ram
        n = max(r.rb(STOCK_MAX), 1)
        r.wb(STOCK, n); r.wb(STOCK_HUD, n); r.commit(); r.snap()

    def load(self, st=None, meter=False):
        self.core.load(st or self.state)
        self.ram.snap()
        if meter:
            self.fill_meter()

    # ---- one run (lab.lua's run with jump_at.after_hit)
    def run(self, mv, p2mode, frames, meter=False, stop_air_before=None):
        self.load(meter=meter)
        r = self.ram
        hold = mv.get("hold") or {}
        p2hold = {}
        if p2mode == "crouchhit":
            p2hold = {"down": 1}
            for _ in range(10): self.step({}, p2hold)
        for c in mv.get("pre") or []:
            self.step(c, p2hold)
        rec = []
        h2_0, hit_seen, last_hit = r.rw(P2 + 0x33E), False, 0
        script = mv.get("script") or {}
        for f in range(1, frames + 1):
            c1 = {"down": hold.get("down"), "fwd": hold.get("fwd"), "back": hold.get("back")}
            if f == 1: c1 = mv["press"]
            if f in script: c1 = script[f]
            c2 = {"up": 1} if hit_seen else ({"down": 1} if p2mode == "crouchhit" else {})
            self.step(c1, c2)
            row = (r.rw(P2 + 0x33E), self.y(P2), r.rb(P2 + 0x9F), r.rb(STOCK))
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

    def chain_test(self, names, ks, p2mode, meter=False):
        mv = self.chain_mv(names, ks)
        if not mv: return False, 0
        rec = self.run(mv, p2mode, ks[-1] + 100, meter, stop_air_before=ks[-1])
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
        return True, (at(1)[2] - at(F)[2]) % 256

    def real_metered(self):
        out = {}
        for name, s in SUPERS.items():
            self.load(meter=True)
            s0, spent = self.ram.rb(STOCK), False
            for c in s.get("pre") or []: self.step(c)
            self.step(s["press"])
            for _ in range(150):                            # the super flash comes before the stock drops
                self.step()
                if self.ram.rb(STOCK) < s0:
                    spent = True
                    break
            out[name] = spent
        return out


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


def main(a):
    if a[0] == "combos":
        chara, run = int(a[1]), a[2]
        sys.path.insert(0, str(REPO / "tools"))
        import combo_ext as X
        items = X.candidates(chara, run)
        meter, p2 = run.startswith("sa"), "crouchhit" if run == "crouch" else "hit"
        t = time.time()
        lab = Lab(chara, 11, int(run[2]) if meter else 1)
        real = lab.real_metered() if meter else None
        res = search(lab, items, p2, meter, real)
        out = a[a.index("--out") + 1] if "--out" in a else str(REPO / "games" / "sfiii3" / "mystic-watch" /
                                                               f"combos-{chara}-fast-cx{chara}{run}.json")
        json.dump({"game": "sfiii3", "chara": chara, "p2": p2, "meter": meter, "engine": "fbneo-libretro (fast lab)",
                   "real_metered": real, "combos": res}, open(out, "w"))
        found = sum(1 for r in res if r["frames"])
        print(f"{chara} {run}: {found} of {len(res)} combo, {time.time() - t:.0f}s -> {out}")
    elif a[0] == "agree":                       # one file per process: a libretro core loads once per process
        for path in a[1:2]:
            d = json.load(open(path))
            meter, p2 = bool(d.get("meter")), d.get("p2", "hit")
            sa = int(os.environ.get("MYSTIC_P1_SA", "1"))
            lab = Lab(d["chara"], 11, sa)
            items = []
            for c in d["combos"]:
                prefix = c.get("prefix") or c["a"]
                ks = c["frames"]
                lo, hi = (min(ks) - 3, max(ks) + 3) if ks else (2, 30)
                items.append(f"{prefix}>{c['b']}@{max(lo, 2)}-{hi}")
            t = time.time()
            res = search(lab, items, p2, meter)
            same = verdict = frames = 0
            for want, got in zip(d["combos"], res):
                same += bool(want["frames"]) == bool(got["frames"])
                verdict += 1
                frames += set(want["frames"]) == set(k for k in got["frames"] if not want["frames"] or
                                                     min(want["frames"]) - 3 <= k <= max(want["frames"]) + 3)
            print(f"{path}: verdict agrees {same}/{verdict}, exact window {frames}/{verdict} ({time.time() - t:.0f}s)")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
