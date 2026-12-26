"""3rd Strike on the fast lab: the boot route (menus, character select, the super-art pick) for games/sfiii3, and the
combo CLI. The game-neutral lab (stepping, the run, the chain test, the search) is lab.py; the addresses are in
games/sfiii3/fastlab.json.

    python tools/fastlab/sf3.py combos <chara> <run> [--out file]   one combo_ext run (sa1/sa2/sa3/crouch)
    python tools/fastlab/sf3.py agree <combos-*.json>                re-test a Fightcade lab result here; report agreement

The ROM and the core are the user's own local files; nothing here ships them.
"""
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import retro  # noqa: E402
import lab as L  # noqa: E402
from lab import EXTRA, GENERIC, SUPERS, SPECS, move_spec, parse, search  # noqa: E402,F401  (callers import these from here)

REPO = L.REPO
PROFILE = L.load_profile("sfiii3")
P1, P2 = PROFILE["players"]
B = PROFILE["boot"]
SEL_STATE, SEL_ID = B["select_state"], B["select_id"]
STOCK = PROFILE["meter"]["stock"]
CLOSE = B["close_gap"]


class Lab(L.Lab):
    def __init__(self, p1, p2=11, sa=1, workdir=None):
        super().__init__(PROFILE, workdir)
        self.p1, self.p2, self.sa = p1, p2, sa
        self.boot()

    def in_match(self):
        r, m = self.ram, B["in_match"]
        return any(r.rb(a) == 0xFF for a in m["any_ff"]) and r.rb(m["eq"][0]) == m["eq"][1]

    def boot(self):
        r, c = self.ram, self.core
        coin, start, confirm = self.btn["coin"], self.btn["start"], self.btn["LP"]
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
                        c.pad[p].add(confirm)
                elif t == 5 + (p + 1) * 5:
                    c.pad[p].add(coin)
                elif t == 50 + (p + 1) * 5:
                    c.pad[p].add(start)
            c.run(1)
            for p, want in ((0, self.p1), (1, self.p2)):
                if 3 <= r.rb(SEL_STATE[p]) <= 5 and r.rb(SEL_ID[p]) != want:
                    r.wb(SEL_ID[p], want)
            if clock > 200 and self.in_match():
                break
        else:
            raise RuntimeError("never reached a round")
        self.walk_in(CLOSE)
        self.chara = self.f(self.P1, "chara")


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
