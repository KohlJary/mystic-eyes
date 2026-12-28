"""Frame data on the fast lab: games/sfiii3/lab.lua's measurements, frame for frame, on the native core.

    python tools/fastlab/frames.py measure <chara> [--out file]   every normal (and the lab's special inputs)
    python tools/fastlab/frames.py compare <fast.json> <lab.json>  how far it is from a Fightcade lab result

first_active, active, box_frames and total come from the far state (on whiff, hitstop frames left out), contact
from the close state, advantage on block and hit by when each side can first start a jump (and P2's jab), exactly
as in the Lua lab. Hitboxes are read out of the game ROM the core holds (tools/fastlab/retro.py ROM).
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import retro  # noqa: E402
import sf3  # noqa: E402
from sf3 import P1, P2  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
RUN, FAR = 120, 260
ORDER = ["LP", "MP", "HP", "LK", "MK", "HK"]


class FrameLab(sf3.Lab):
    def __init__(self, p1, p2=11, sa=1):
        super().__init__(p1, p2, sa)
        fps = sorted(WATCH.glob("romprint*.txt"))
        if not fps:
            raise SystemExit("no ROM fingerprint: run games/sfiii3/romprint.lua headless once (see its header)")
        self.rom = retro.ROM(str(fps[-1]))
        self.close_state = self.state
        self.load()
        for _ in range(400):
            if abs(self.x(P1) - self.x(P2)) >= FAR:
                break
            self.step({"back": 1}, {"back": 1})
        for _ in range(40): self.step()
        self.far_state = self.core.save()
        self.far_gap = abs(self.x(P1) - self.x(P2))
        self.J = {}
        self.J1, self.J2 = self.jump_latency("p1"), self.jump_latency("p2")
        self.J1c, self.J2c = self.jump_latency("p1", True), self.jump_latency("p2", True)
        self.controls = {}

    def boxes(self, base):
        p = self.ram.rd(base + 0x2C8)
        if not p:
            return []
        out = []
        for i in range(4):
            q = p + i * 8
            l, w, b, h = (self.rom.rws(q + j) for j in (0, 2, 4, 6))
            if w and h:
                out.append((l, w, b, h))
        return out

    def jump_latency(self, who, crouch=False):
        self.core.load(self.close_state); self.ram.snap()
        if crouch:
            for _ in range(10):
                self.step({"down": 1}, {}) if who == "p1" else self.step({}, {"back": 1, "down": 1})
        for f in range(1, 31):
            self.step({"up": 1}, {}) if who == "p1" else self.step({}, {"up": 1})
            if (self.y(P1) if who == "p1" else self.y(P2)) > 0:
                return f
        return None

    def spec(self, btn, stance):
        if isinstance(btn, dict):
            return btn
        d = stance == "crouch"
        return {"pre": [{"down": 1}] * 4 if d else [], "press": {"down": d, "btn": btn}, "hold": {"down": d} if d else {}}

    def mrun(self, btn, stance, p2mode, jump_at, frames, st=None):
        self.core.load(st or self.close_state); self.ram.snap()
        mv = self.spec(btn, stance)
        hold = mv.get("hold") or {}
        p2hold = {"back": 1, "down": 1} if p2mode == "block" else {"back": 1} if p2mode == "standblock" else {}
        for c in mv.get("pre") or []:
            self.step(c, p2hold)
        r, rec = self.ram, []
        for f in range(1, frames + 1):
            c1 = {"down": hold.get("down"), "fwd": hold.get("fwd"), "back": hold.get("back")}
            c2 = {"back": p2hold.get("back"), "down": p2hold.get("down")}
            if f == 1: c1 = mv["press"]
            if jump_at and jump_at.get("jab") and f == jump_at["k"]:
                c2 = {"btn": "LP"}
            elif jump_at and not jump_at.get("jab") and f >= jump_at["k"]:
                if jump_at["who"] == "p1": c1 = {"up": 1}
                else: c2 = {"up": 1}
            self.step(c1, c2)
            bx = self.boxes(P1)
            reach = max((max(abs(l), abs(l + w)) for l, w, b, h in bx), default=None)
            top = max((max(b, b + h) for l, w, b, h in bx), default=None)
            rec.append({"box": bool(bx), "reach": reach, "top": top, "anim": r.rw(P1 + 0x202), "atk2": r.rb(P2 + 0x428),
                        "y1": self.y(P1), "y2": self.y(P2), "h2": r.rw(P2 + 0x33E), "frz": r.rb(P1 + 0x45),
                        "blk": r.rb(P2 + 0x3D3), "gap": abs(self.x(P1) - self.x(P2))})
        return rec

    def earliest_jump(self, btn, stance, p2mode, who, lo, hi, st=None):
        mv = self.spec(btn, stance)
        key = (json.dumps(mv, sort_keys=True), p2mode, st is None)
        if key not in self.controls:
            self.controls[key] = self.mrun(btn, stance, p2mode, None, RUN, st)
        ctl = self.controls[key]
        J = ((self.J1c if mv.get("hold", {}).get("down") else self.J1) if who == "p1"
             else (self.J2c if p2mode == "block" else self.J2))

        def ok(k):
            rec = self.mrun(btn, stance, p2mode, {"who": who, "k": k}, k + J + 1, st)
            i = k + J - 1
            if i < 1 or i > len(rec) or i > len(ctl): return False
            yy, cc = rec[i - 1], ctl[i - 1]
            key2 = "y1" if who == "p1" else "y2"
            return yy[key2] > 0 and yy[key2] != cc[key2]
        if not ok(hi): return None
        while lo < hi:
            mid = (lo + hi) // 2
            if ok(mid): hi = mid
            else: lo = mid + 1
        return lo

    def earliest_jab(self, btn, stance, p2mode, lo, hi):
        def ok(k):
            rec = self.mrun(btn, stance, p2mode, {"who": "p2", "k": k, "jab": True}, k)
            return rec[k - 1]["atk2"] != 0 and (k == 1 or rec[k - 2]["atk2"] == 0)
        if not ok(hi): return None
        while lo < hi:
            mid = (lo + hi) // 2
            if ok(mid): hi = mid
            else: lo = mid + 1
        return lo

    def measure(self, name, btn, stance=None):
        rec = self.mrun(btn, stance, "block", None, RUN, self.far_state)
        first, active, frames, net = None, 0, [], 0
        for f, row in enumerate(rec, 1):
            frozen = row["frz"] > 0
            if not frozen: net += 1
            if row["box"] and not frozen:
                first = first or net
                active += 1
                frames.append(net)
        probe = self.mrun(btn, stance, "standblock", None, RUN, self.far_state)
        far_contact, travel = None, 0
        for f, row in enumerate(probe, 1):
            if not far_contact and (row["blk"] != 0 or row["h2"] > probe[0]["h2"]): far_contact = f
            travel = max(travel, probe[0]["gap"] - row["gap"])
        close = self.mrun(btn, stance, "block", None, 40)
        contact = next((f for f, row in enumerate(close, 1) if row["blk"] != 0 or row["h2"] > close[0]["h2"]), None)
        r = {"move": name, "first_active": first, "active": active, "box_frames": frames, "contact": contact,
             "far_contact": far_contact, "travel": travel, "anim": rec[1]["anim"]}
        reaches = [row for row in rec if row["reach"] is not None]
        if reaches:
            r["reach"] = max(x["reach"] for x in reaches); r["top"] = max(x["top"] for x in reaches)
        lo = first or 1
        p1_whiff = self.earliest_jump(btn, stance, "block", "p1", lo, RUN - 30, self.far_state)
        p1_free = self.earliest_jump(btn, stance, "block", "p1", lo, RUN - 30)
        p2_free_b = self.earliest_jump(btn, stance, "block", "p2", 1, RUN - 30)
        p2_free_h = self.earliest_jump(btn, stance, "hit", "p2", 1, RUN - 30)
        p1_free_h = self.earliest_jump(btn, stance, "hit", "p1", lo, RUN - 30)
        r["total"] = p1_whiff - 1 if p1_whiff else None
        r["adv_block"] = p2_free_b - p1_free if p1_free and p2_free_b else None
        r["adv_hit"] = p2_free_h - p1_free_h if p1_free_h and p2_free_h else None
        jb, jh = self.earliest_jab(btn, stance, "block", 1, RUN - 30), self.earliest_jab(btn, stance, "hit", 1, RUN - 30)
        r["adv_block_jab"] = jb - p1_free if p1_free and jb else None
        r["adv_hit_jab"] = jh - p1_free_h if p1_free_h and jh else None
        return r


def items(chara):
    out = [((("cr." if st == "crouch" else "st.") + b), b, st) for st in ("stand", "crouch") for b in ORDER]
    table = sf3.EXTRA if chara == 11 else sf3.GENERIC
    out += [(n, s, None) for n, s in table.items()]
    return out


def compare(fast, lab):
    f = {m["move"]: m for m in json.load(open(fast))["moves"]}
    l = {m["move"]: m for m in json.load(open(lab))["moves"]}
    keys = ["first_active", "active", "total", "adv_block", "adv_hit", "contact", "reach"]
    same = {k: [0, 0] for k in keys}
    diffs = []
    for name in sorted(set(f) & set(l)):
        for k in keys:
            a, b = f[name].get(k), l[name].get(k)
            if a is None and b is None: continue
            same[k][1] += 1
            if a == b: same[k][0] += 1
            else: diffs.append(f"{name} {k}: fast {a} fightcade {b}")
    for k, (s, n) in same.items():
        print(f"  {k:<12} {s}/{n} identical")
    for d in diffs[:30]:
        print("  ", d)
    return same


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "measure":
        import time
        chara = int(a[1]); t = time.time()
        lab = FrameLab(chara)
        moves = [lab.measure(n, b, st) for n, b, st in items(chara)]
        out = a[a.index("--out") + 1] if "--out" in a else str(WATCH / f"lab-{chara}-fast.json")
        json.dump({"game": "sfiii3", "chara": chara, "engine": "fbneo-libretro (fast lab)", "gap": lab.gap,
                   "far_gap": lab.far_gap, "jump_latency": [lab.J1, lab.J2], "moves": moves}, open(out, "w"))
        print(f"{chara}: {len(moves)} moves in {time.time() - t:.0f}s -> {out}")
    elif a[0] == "compare":
        compare(a[1], a[2])
    else:
        print(__doc__)
