"""Longer combos, a crouching dummy and the super meter, grown from the verified pairs in knowledge/sfiii3/combos.lua.

usage: python tools/combo_ext.py candidates <chara> <run>   the MYSTIC_LAB_COMBOS string for one lab run
       python tools/combo_ext.py run <chara>... [--jobs N]   every run for those characters, headless
       python tools/combo_ext.py verify <chara>... [--jobs N] the Fightcade lab re-tests the fast lab's super finds
       python tools/combo_ext.py build                       knowledge/sfiii3/combos-ext.json from the results
       python tools/combo_ext.py top [n]                     the n biggest per character

Runs (each its own lab boot, since the dummy's stance, the meter and the super art hold for a whole run):
  sa1  meter full, super art 1: normal xx super/EX, special xx super, and 3-hit chains ending in a cancel
  sa2, sa3  the same supers on the character's other arts (no EX, no chains: those don't depend on the art)
  crouch  no meter, crouching dummy: every verified pair again, around its own press frame
Candidates come only from what the lab verified: a chain A > B > C joins two verified pairs that share B, with C's
press frame offset by B's; a super is tried from every normal that cancels into a special and from every
verified special cancel. The lab's test is the only judge (and checks a super or EX move really spent stock).
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import os

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
sys.path.insert(0, str(REPO / "tools"))
import combos as C  # noqa: E402

SUPERS = ["qcf2+P", "qcf2+K", "qcb2+P", "qcb2+K"]
EX = ["ex.qcf+P", "ex.qcf+K", "ex.qcb+P", "ex.qcb+K", "ex.dp+P", "ex.dp+K"]
MOTION = {"qcf2": 6, "qcb2": 6, "ex.qcf": 2, "ex.qcb": 2, "ex.dp": 3}
RUNS = ["sa1", "sa2", "sa3", "crouch"]


def pairs(chara):
    line = next((l for l in (REPO / "knowledge" / "sfiii3" / "combos.lua").read_text().splitlines()
                 if l.startswith(f"  [{chara}] =")), "")
    return [(a, b, int(k), int(w)) for a, b, k, w in
            re.findall(r'a = "([^"]+)", b = "([^"]+)", k = (\d+), window = (\d+)', line)]


def is_normal(m):
    return m[:3] in ("st.", "cr.")


def chains(chara, supers=False):
    """A > B > C from two verified pairs sharing B (B a normal, C its cancel: the heaviest of each special family),
    C pressed where the B > C pair put it, +-(half its window + 1); with supers, A > B > super in B's cancel window."""
    ps = pairs(chara)
    out = []
    best = {}
    for b, c, k2, w2 in ps:
        if not is_normal(c):
            key = (b, family(c))
            if key not in best or strength(c) > strength(best[key][0]):
                best[key] = (c, k2, w2)
    win = {}
    for b, c, k2, w2 in ps:
        if not is_normal(c):
            lo, hi = win.get(b, (999, 0))
            win[b] = (min(lo, k2 - w2 // 2 - 1), max(hi, k2 + w2 // 2 + 1))
    for a, b, k1, w1 in ps:
        if not is_normal(b):
            continue
        for (b2, _), (c, k2, w2) in sorted(best.items()):
            if b2 == b:
                mid, r = k1 + k2 - 1, w2 // 2 + 1
                out.append(f"{a}>{b}@{k1}>{c}@{max(k1 + 2, mid - r)}-{mid + r}")
        if supers and b in win:
            lo, hi = win[b]
            for s in SUPERS:
                out.append(f"{a}>{b}@{k1}>{s}@{max(k1 + 2, k1 + lo - 1)}-{k1 + hi - 1}")
    return out


def family(m):
    """hadoken.HP -> hadoken, qcf+LP -> qcf+P"""
    if "." in m and not is_normal(m):
        return m.split(".")[0]
    return m[:-2] + m[-1] if "+" in m else m


STRENGTH = {"H": 3, "M": 2, "L": 1}


def strength(m):
    s = m.split(".")[-1] if "." in m else m.split("+")[-1]
    return STRENGTH.get(s[:1], 0)


def candidates(chara, run):
    """only near what the lab already measured: a normal's cancel window (from its verified special cancels) is
    where supers are tried; a special's own startup is where a super cancel of it is tried; crouching re-tests each
    verified pair around its own press frame. The lab drops supers this character doesn't have on this art."""
    ps = pairs(chara)
    moves = C.merged(chara)
    out = []
    if run.startswith("sa"):
        metered = SUPERS + (EX if run == "sa1" else [])
        win = {}
        for a, b, k, w in ps:
            if not is_normal(b):
                lo, hi = win.get(a, (999, 0))
                win[a] = (min(lo, k - w // 2 - 2), max(hi, k + w // 2 + 2))
        for a, (lo, hi) in sorted(win.items()):
            for s in metered:
                out.append(f"{a}>{s}@{max(lo, MOTION[s.split('+')[0]] + 2)}-{hi}")
        heaviest = {}
        for a, b, k, w in ps:
            if not is_normal(b):
                key = (a, family(b))
                if key not in heaviest or strength(b) > strength(heaviest[key][0]):
                    heaviest[key] = (b, k)
        for (a, _), (b, k) in sorted(heaviest.items()):
            fa = (moves.get(b) or {}).get("first_active") or 4
            for s in SUPERS:
                out.append(f"{a}>{b}@{k}>{s}@{k + max(fa - 1, 2)}-{k + fa + 16}")
        if run == "sa1":
            out += chains(chara, supers=True)
    elif run == "crouch":
        out = [f"{a}>{b}@{max(2, k - w // 2 - 2)}-{k + w // 2 + 2}" for a, b, k, w in ps]
    return out


def run_all(charas, jobs=3, runs=RUNS, items=None, prefix="cx"):
    items = items or candidates
    pending = [(c, r) for c in charas for r in runs]
    live = []
    while pending or live:
        live = [x for x in live if x[0].poll() is None]
        while pending and len(live) < jobs:
            c, r = pending.pop(0)
            cs = items(c, r)
            if not cs:
                print(f"{c} {r}: no candidates; skipped")
                continue
            tag = f"{prefix}{c}{r}"
            done = WATCH / f"lab-progress-{tag}.txt"
            done.unlink(missing_ok=True)
            env = {"MYSTIC_SPAR_THEN_LAB": "1", "MYSTIC_P1_CHARA": str(c), "MYSTIC_SPAR_P2": "11",
                   "MYSTIC_SPAR_SELFTEST": "1", "MYSTIC_SPAR_ROUNDS": "1", "MYSTIC_TURBO": "1",
                   "MYSTIC_LAB_COMBOS": ";".join(cs), "MYSTIC_DONE_FILE": str(done)}
            if r.startswith("sa"):
                env.update(MYSTIC_LAB_COMBO_METER="1", MYSTIC_P1_SA=r[2])
            else:
                env.update(MYSTIC_LAB_COMBO_P2="crouch")
            p = subprocess.Popen(["bash", str(REPO / "scripts" / "headless.sh"), "3000", tag], cwd=REPO,
                                 env={**os.environ, **env}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            live.append((p, c, r))
            print(f"started {c} {r}: {len(cs)} candidates", flush=True)
            time.sleep(8)                      # two boots at once can pick the same display
        time.sleep(5)
    print("all runs finished", flush=True)


def verify_items(chara, run):
    """the fast lab's finds for this run that the Fightcade lab hasn't checked yet: every combo with a super in it,
    re-tested in Fightcade around the fast window (+-2)"""
    f = WATCH / f"combos-{chara}-fast-cx{chara}{run}.json"
    if not f.exists():
        return []
    out = []
    for c in json.load(open(f))["combos"]:
        names = [p.split("@")[0] for p in c["prefix"].split(">")] + [c["b"]]
        if c["frames"] and any(n in SUPERS for n in names):
            out.append(f"{c['prefix']}>{c['b']}@{max(2, min(c['frames']) - 2)}-{max(c['frames']) + 2}")
    return out


def build():
    """newest result per (chara, run); a row per chain that combos: its press frames fixed at the middle of the
    longest unbroken window, with the damage measured there."""
    newest = {}
    for f in sorted(WATCH.glob("combos-*-c[xv]*.json")):
        if "-fast-" in f.name:
            continue                           # the fast lab finds; only the Fightcade lab's results count
        m = re.search(r"-(cx|cv)(\d+)(sa\d|crouch)\.json$", f.name)
        if m:
            newest[(int(m.group(2)), m.group(3), m.group(1))] = f
    rows = []
    seen = set()
    for (chara, run, _), f in sorted(newest.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] != "cv")):
        d = json.load(open(f))
        own = C.own_hits_until(chara)
        for c in d["combos"]:
            ks, dm = c["frames"], c.get("dmg") or []
            keep = [(k, x) for k, x in zip(ks, dm) if c["n"] > 2 or k > own.get(c["a"], 0)]
            if not keep:
                continue
            runs, cur = [], [keep[0]]
            for kd in keep[1:]:
                if kd[0] == cur[-1][0] + 1:
                    cur.append(kd)
                else:
                    runs.append(cur)
                    cur = [kd]
            runs.append(cur)
            best = max(runs, key=len)
            k, dmg = best[len(best) // 2]
            if not 0 < dmg <= 160:
                continue
            names = [p.split("@")[0] for p in c["prefix"].split(">")] + [c["b"]]
            if (chara, run, c["prefix"], c["b"]) in seen:
                continue                       # verified (cv) and searched (cx) both have it: the verify run wins
            seen.add((chara, run, c["prefix"], c["b"]))
            rows.append({"chara": chara, "run": run, "p2": "crouch" if run == "crouch" else "stand",
                         "meter": run.startswith("sa"), "sa": int(run[2]) if run.startswith("sa") else None,
                         "chain": f"{c['prefix']}>{c['b']}@{k}", "moves": names, "n": c["n"],
                         "window": len(best), "dmg": dmg})
    out = REPO / "knowledge" / "sfiii3" / "combos-ext.json"
    out.write_text(json.dumps({"generated_by": "tools/combo_ext.py", "rows": rows}, indent=1) + "\n")
    print(f"{len(rows)} combos over {len({r['chara'] for r in rows})} characters -> {out.relative_to(REPO)}")


def top(n=3):
    rows = json.load(open(REPO / "knowledge" / "sfiii3" / "combos-ext.json"))["rows"]
    for chara in sorted({r["chara"] for r in rows}):
        best = sorted((r for r in rows if r["chara"] == chara), key=lambda r: -r["dmg"])[:n]
        for r in best:
            tag = f"{r['p2']}{', SA' + str(r['sa']) if r['meter'] else ''}"
            print(f"{chara:>3} {r['dmg']:>4}  {' > '.join(r['moves']):<40} ({tag}; {r['window']}f window)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "candidates":
        cs = candidates(int(a[1]), a[2])
        print(";".join(cs))
        print(f"{len(cs)} candidates", file=sys.stderr)
    elif a[0] == "run":
        jobs = int(a[a.index("--jobs") + 1]) if "--jobs" in a else 3
        ids = [int(x) for i, x in enumerate(a) if i > 0 and x.isdigit() and a[i - 1] != "--jobs"]
        run_all(ids, jobs)
    elif a[0] == "verify":                     # Fightcade re-tests the fast lab's super finds
        jobs = int(a[a.index("--jobs") + 1]) if "--jobs" in a else 4
        ids = [int(x) for i, x in enumerate(a) if i > 0 and x.isdigit() and a[i - 1] != "--jobs"]
        run_all(ids, jobs, runs=["sa1", "sa2", "sa3"], items=verify_items, prefix="cv")
    elif a[0] == "build":
        build()
    elif a[0] == "top":
        top(int(a[1]) if len(a) > 1 else 3)
    else:
        print(__doc__)
