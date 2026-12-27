"""Scan a fighting game the core plays and write the start of its fast-lab profile, by experiment only: no addresses
or game knowledge going in. Each step is a controlled test from one savestate:

  boot      mash coin / start / LP on both ports (held 6 frames: CPS2 misses 1-frame presses) until a round is on;
            a round is on when holding right and holding left from the same state push some RAM word opposite ways
  layout    which byte order (xor per bus word) makes those words move smoothly: the core's view of the RAM
  players   walk P1 alone and P2 alone: words only P1 moves vs only P2 moves; P1's x and P2's x sit at the same
            offset in their structs, so the pair at equal low offsets gives the struct bases and the stride
  y         jump: the struct word that leaves its resting value and comes back
  life      walk in and hit P2 with HP: the P2 byte that drops and stays (and doesn't drop when P2 blocks)

    python tools/fastlab/scan.py <game-id> <rom-file> [--ram-base 0xFF0000]   -> games/<id>/fastlab.json (draft)

What the scan can't find yet (menu route to a chosen character, meter, the hit counter, facing) the lab derives
(hits from life drops, facing from x order) or leaves out, and the profile says which.
Local only: the ROM is the user's own file, read in place; frames it looks at stay in memory.
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import retro  # noqa: E402
import lab as L  # noqa: E402

HOLD = 6


def wrap(d):
    return (d + 32768) % 65536 - 32768


class Scan:
    def __init__(self, rom, workdir):
        self.core = retro.Core(L.CORES["fbneo"].replace("~", str(pathlib.Path.home())), rom, workdir)
        self.raw = retro.RAM(self.core, 0, 0)
        self.n = self.raw.size
        self.log = []

    def say(self, s):
        print(s, flush=True)
        self.log.append(s)

    def words(self, xor):
        m = self.raw.mem
        return [(m[i ^ xor] << 8) | m[(i + 1) ^ xor] for i in range(0, self.n, 2)]

    def hold(self, port, ids, k):
        for _ in range(k):
            self.core.pad[port].clear()
            self.core.pad[port].update(ids)
            self.core.run(1)
        self.core.pad[port].clear()

    def moved(self, st, port, ids, k, xor):
        self.core.load(st)
        w0 = self.words(xor)
        self.hold(port, ids, k)
        w1 = self.words(xor)
        return {i * 2: wrap(w1[i] - w0[i]) for i in range(len(w0)) if w0[i] != w1[i]}

    def walkers(self, st, port, xor):
        r = self.moved(st, port, {retro.RIGHT}, 40, xor)
        l = self.moved(st, port, {retro.LEFT}, 40, xor)
        return {a for a in r if a in l and 10 <= r[a] <= 400 and -400 <= l[a] <= -10}

    # ---- boot: mash until a round is on
    def boot(self, limit=40000):
        c = self.core
        t0 = time.time()
        self.trail = []                                        # (clock, state) every 10 frames, for the select scan
        for clock in range(limit):
            L.mash(c, clock, HOLD)
            c.run(1)
            if clock % 10 == 0:
                for p in (0, 1): c.pad[p].clear()
                self.trail.append((clock, c.save()))
            if clock > 900 and clock % 300 == 0:
                for p in (0, 1): c.pad[p].clear()
                st = c.save()
                for xor in (1, 0, 3):
                    w1, w2 = self.walkers(st, 0, xor), self.walkers(st, 1, xor)
                    if w1 - w2 and w2 - w1:
                        c.load(st)
                        self.hold(0, set(), 300)                    # let the round intro finish
                        self.round = c.save()
                        self.xor, self.boot_frames = xor, clock
                        self.say(f"boot: a round at frame {clock} ({time.time() - t0:.0f}s); byte order xor {xor}")
                        return
                c.load(st)
        raise SystemExit("never found a round: the menu route needs the screen scan (games/common/menuscan.lua)")

    # ---- character select: the cursor, the id byte, a route to every character
    def find_select(self):
        """the first state on the way in where tapping right and tapping left move a small RAM value opposite ways
        (a cursor). Writing the cursor doesn't pick (vsav rebuilds it every frame), so routes are taps, like a player."""
        c = self.core
        def after(st, d):
            c.load(st)
            for f in range(24):
                c.pad[0].clear(); c.pad[1].clear()
                if d is not None and f < 3: c.pad[0].add(d)
                c.run(1)
            return bytes(self.raw.mem)
        for clock, st in self.trail:
            if clock < 100:
                continue
            i0, r, l = after(st, None), after(st, retro.RIGHT), after(st, retro.LEFT)
            cur = [a for a in range(self.n) if r[a] != i0[a] and l[a] != i0[a] and r[a] != l[a] and i0[a] < 64
                   and (r[a] - i0[a]) % 256 in (1, 255) and (l[a] - i0[a]) % 256 in (1, 255)]
            if cur:
                self.sel_frame, self.sel_state = clock + 1, st
                self.say(f"select: a cursor at frame {clock} (+{cur[0] ^ self.xor:#x})")
                return
        raise LookupError("no character-select cursor on the way in")

    def pick(self, port, route):
        """from the select screen: this port's taps, then the mash on to the round; P1's and P2's structs after"""
        c = self.core
        c.load(self.sel_state)
        c.run(1)
        L.taps(c, port, route)
        for clock in range(self.sel_frame, self.sel_frame + self.sel_after):
            L.mash(c, clock, HOLD); c.run(1)
        for p in (0, 1): c.pad[p].clear()
        c.run(300)
        n = self.span()
        now = [bytes(self.rb(b + o) for o in range(n)) for b in (self.b1, self.b2)]
        c.run(60)
        later = [bytes(self.rb(b + o) for o in range(n)) for b in (self.b1, self.b2)]
        return [bytes(x if x == y else 255 for x, y in zip(a, b)) for a, b in zip(now, later)]   # 255: it moved

    def find_routes(self):
        """every route of up to 4 vertical and 6 horizontal taps, both ports; the struct byte that varies with the
        route (and agrees between P1 and P2 for the same pick) is the character id; keep the shortest route per id"""
        self.sel_after = self.boot_frames + 300 - self.sel_frame
        routes = [[]]
        for v in ("down", "up"):
            for h in ("right", "left"):
                for nv in range(0, 5):
                    for nh in range(0, 7):
                        r = ([[v, nv]] if nv else []) + ([[h, nh]] if nh else [])
                        if r and r not in routes:
                            routes.append(r)
        seen = {0: [], 1: []}
        for port in (0, 1):
            for r in routes:
                seen[port].append((r, self.pick(port, r)[port]))
        n = self.span()
        cands = []
        for o in range(n):
            v1, v2 = [s[o] for _, s in seen[0]], [s[o] for _, s in seen[1]]
            if 255 in v1 or 255 in v2:
                continue                                         # an id doesn't change mid-round
            if 8 <= len(set(v1)) <= 64 and max(v1) < 64 and len(set(v2)) >= 8:
                cands.append(o)
        cands.sort(key=lambda o: (max(s[o] for _, s in seen[0]), o))     # ids count up from 0: smallest range
        if not cands:
            raise LookupError("no character id byte: nothing in the struct follows the pick")
        self.fid = cands[0]
        self.routes = [{}, {}]
        for port in (0, 1):
            for r, st in seen[port]:
                cid = st[self.fid]
                cost = sum(x[1] for x in r)
                if cid not in self.routes[port] or cost < sum(x[1] for x in self.routes[port][cid]):
                    self.routes[port][cid] = r
        self.say(f"characters: id at +{self.fid:#x}; P1 reaches {sorted(self.routes[0])}, P2 {sorted(self.routes[1])} "
                 f"({len(routes)} routes each)")

    # ---- players: P1's x and P2's x at the same struct offset
    def players(self):
        """P1/P2 position pairs at equal struct offsets, nearest stride first; a pair is the players only if the same
        struct also holds a jump arc and a life bar, so sprite and layer copies of x drop out"""
        st, x = self.round, self.xor
        w1, w2 = self.walkers(st, 0, x), self.walkers(st, 1, x)
        p1, p2 = sorted(w1 - w2), sorted(w2 - w1)
        pairs = sorted(((a, b) for a in p1 for b in p2 if (a & 0xFF) == (b & 0xFF)), key=lambda q: (abs(q[1] - q[0]), q[0]))
        for a, b in pairs:
            self.b1, self.b2, self.fx, self.stride = a & ~0xFF, b & ~0xFF, a & 0xFF, abs(b - a)
            try:
                self.find_y(); self.find_life()
            except LookupError as e:
                print(f"  pair +{a:#x}/+{b:#x}: {e}")
                continue
            self.say(f"players: P1 x at +{a:#x}, P2 x at +{b:#x}: structs at +{self.b1:#x} and +{self.b2:#x}, "
                     f"x at +{self.fx:#x}")
            return
        raise SystemExit(f"no pair held x, y and life: P1 movers {[hex(a) for a in p1[:8]]}, P2 {[hex(a) for a in p2[:8]]}")

    def rw(self, a):
        m, x = self.raw.mem, self.xor
        return (m[a ^ x] << 8) | m[(a + 1) ^ x]

    def rb(self, a):
        return self.raw.mem[a ^ self.xor]

    def span(self):
        return min(self.stride, 0x400)

    # ---- y: the word that leaves its rest value and comes back during a jump
    def find_y(self):
        c = self.core
        c.load(self.round)
        base, n = self.b1, self.span()
        rest = [self.rw(base + o) for o in range(0, n, 2)]
        tr = []
        for f in range(70):
            c.pad[0].clear()
            if f < 4: c.pad[0].add(retro.UP)
            c.run(1)
            tr.append([self.rw(base + o) for o in range(0, n, 2)])
        out = []
        for i in range(len(rest)):
            v = [wrap(t[i] - rest[i]) for t in tr]
            peak = max(v, key=abs)
            if abs(peak) >= 24 and v[-1] == 0:                   # left its rest value and came back
                changes = sum(1 for k in range(1, len(v)) if v[k] != v[k - 1])
                if changes >= 10:                                 # an arc, not a flag that flips twice
                    out.append((i * 2, rest[i], 1 if peak > 0 else -1, abs(peak)))
        if not out:
            raise LookupError("no jump arc in this struct")
        off, ground, sign, peak = out[0]
        self.fy, self.yground, self.ysign = off, ground, sign
        self.ylog = (f"y: +{off:#x} rests at {ground}, jump peaks {sign * peak:+d} (of {len(out)} arcs: "
                 f"{[hex(o[0]) for o in out[:5]]})")
        print(self.ylog)

    # ---- life: walk in, hit P2 with HP; the P2 byte that drops (and doesn't when P2 blocks)
    def close(self, gap=60):
        c = self.core
        c.load(self.round)
        for _ in range(300):
            if abs(wrap(self.rw(self.b1 + self.fx) - self.rw(self.b2 + self.fx))) <= gap:
                break
            self.hold(0, {retro.RIGHT if self.rw(self.b1 + self.fx) < self.rw(self.b2 + self.fx) else retro.LEFT}, 1)
        self.hold(0, set(), 30)
        return c.save()

    def find_life(self):
        st = self.close()
        self.closest = st
        base, n = self.b2, self.span()
        def after(p2_back):
            """HP, walk back in, HP again: P2's struct before, after the first hit and after the second"""
            self.core.load(st)
            snaps = [bytes(self.rb(base + o) for o in range(n))]
            for hit in range(2):
                for f in range(100):
                    toward = retro.RIGHT if self.rw(self.b1 + self.fx) < self.rw(self.b2 + self.fx) else retro.LEFT
                    back = toward                                 # P2's back is away from P1
                    for p in (0, 1): self.core.pad[p].clear()
                    if f < 4: self.core.pad[0].add(retro.L)       # HP on FBNeo's 6-button layout
                    elif 50 <= f < 50 + 30 and abs(wrap(self.rw(self.b1 + self.fx) - self.rw(self.b2 + self.fx))) > 50:
                        self.core.pad[0].add(toward)
                    if p2_back: self.core.pad[1].add(back)
                    self.core.run(1)
                snaps.append(bytes(self.rb(base + o) for o in range(n)))
            return snaps
        h = after(False)
        k = after(True)
        W = lambda b, o: (b[o] << 8) | b[o + 1]
        for size, read in ((2, W), (1, lambda b, o: b[o])):          # a word first: a byte may be half of one
            cand = []
            for o in range(0, n - 1, size):
                v, g = [read(x, o) for x in h], [read(x, o) for x in k]
                d1, d2 = v[0] - v[1], v[1] - v[2]
                if d1 > 0 and d2 > 0 and g[0] == g[1] == g[2] and v[0] >= 32 and max(d1, d2) <= 3 * min(d1, d2):
                    cand.append(o)                               # two hits, two similar drops, blocking kept it all
            if cand:
                break
        else:
            raise LookupError("no life value (two HPs didn't take two bites off P2 that blocking kept)")
        o = cand[0]
        v = [read(x, o) for x in h]
        self.flife, self.lifekind, self.lifefull = o, "u16" if size == 2 else "u8", v[0]
        self.say(f"life: +{o:#x} ({self.lifekind}), full {v[0]}, two HPs took {v[0] - v[1]} and {v[1] - v[2]} "
                 f"(candidates {[hex(c) for c in cand[:6]]})")
        self.say(self.ylog)

    def profile(self, game, rom, ram_base):
        return {
            "game": game, "core": "fbneo", "rom": pathlib.Path(rom).name,
            "_scan": "written by tools/fastlab/scan.py; " + " | ".join(self.log),
            "ram": {"base": hex(ram_base), "xor": self.xor},
            "players": [hex(ram_base + self.b1), hex(ram_base + self.b2)],
            "fields": {"x": [hex(self.fx), "s16"],
                       "y": [hex(self.fy), "s16", "airborne when it leaves its rest value", self.yground, self.ysign],
                       "life": [hex(self.flife), self.lifekind, f"full {self.lifefull}"]},
            "derived": {"hits": "counted from life drops", "facing": "from x order"},
            "buttons": {"LP": "Y", "MP": "X", "HP": "L", "LK": "B", "MK": "A", "HK": "R", "coin": "SELECT", "start": "START"},
            "boot": {"route": "mash", "hold": HOLD, "frames": self.boot_frames, "settle": 300, "close_gap": 60,
                     **({"select": {"frame": self.sel_frame, "after": self.sel_after, "id": hex(self.fid),
                                    "routes": [{str(k): v for k, v in sorted(r.items())} for r in self.routes]}}
                        if getattr(self, "routes", None) else {})},
        }


def main(a):
    if len(a) < 2:
        print(__doc__); return
    game, rom = a[0], a[1]
    ram_base = int(a[a.index("--ram-base") + 1], 16) if "--ram-base" in a else 0
    s = Scan(rom, f"/tmp/mystic-scan-{game}")
    t = time.time()
    s.boot(); s.players()
    try:
        s.find_select(); s.find_routes()
    except LookupError as e:
        s.say(f"characters: {e} (the round is whoever the mash picks)")
    out = L.REPO / "games" / game / "fastlab.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(s.profile(game, rom, ram_base), open(out, "w"), indent=2)
    print(f"scan done in {time.time() - t:.0f}s -> {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
