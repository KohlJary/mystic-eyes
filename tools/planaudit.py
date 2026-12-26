"""Does the brain do what the reasoner's plan says? A deterministic check, from the spar log alone.

The reasoner writes a plan (per situation, a factor on some options: lean x1.5, avoid x0.67). Every weighted pick
the brain makes logs its situation, the options and their final weights, the plan in force, and the factor it
applied to each option. This tool checks, for every pick made under a plan:

  1. fidelity: the factors applied are exactly the plan's (clamped to its bounds) for that situation, on every
     option the plan names that was on offer, and on no other option. Any mismatch is listed.
  2. effect: for each nudge, the option's chance before the nudge (its weight divided back out) and after it,
     averaged over those picks, and how often it was actually picked.

Fidelity is exact (the numbers either match or they don't). The pick counts are dice, so they're shown beside the
chance they were rolled at, not graded.

usage:  python tools/planaudit.py [spar-log]      (default: the newest set a person played)
"""
import collections
import json
import pathlib
import sys

import setreport

LO, HI = 0.67, 1.5          # the hands' plan bounds (H.PLAN_MIN, H.PLAN_MAX)
TOL = 0.002


def audit(path):
    plans, picks = {}, []
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r.get("plan"), dict):
            sit = collections.defaultdict(dict)
            for k, v in r["plan"].get("w", {}).items():
                if "/" in k:
                    s, o = k.split("/", 1)
                    sit[s][o] = v
            plans[r["plan"]["id"]] = {"line": r["plan"].get("line", ""), "sit": sit}
        d = r.get("decision")
        if d and d.get("options") and d.get("plan") and "tilts" in d:
            picks.append(d)
    misses, effect = [], collections.defaultdict(lambda: {"n": 0, "before": 0.0, "after": 0.0, "picked": 0, "f": 1.0})
    checked = 0
    for d in picks:
        p = plans.get(d["plan"])
        if not p:
            continue
        checked += 1
        offered = {o for o, _ in d["options"]}
        want = {o: max(LO, min(HI, f)) for o, f in p["sit"].get(d["sit"], {}).items() if o in offered}
        got = {o: f for o, f in d["tilts"]}
        for o in set(want) | set(got):
            if abs(want.get(o, 1.0) - got.get(o, 1.0)) > TOL:
                misses.append((d["plan"], d["sit"], o, want.get(o, 1.0), got.get(o, 1.0)))
        w = dict(d["options"])
        base = {o: w[o] / got.get(o, 1.0) for o in w}
        tw, tb = sum(w.values()) or 1, sum(base.values()) or 1
        routine = (d.get("routine") or "").split("+")[0]
        for o, f in got.items():
            e = effect[(d["plan"], d["sit"], o)]
            e["n"] += 1
            e["f"] = f
            e["before"] += base[o] / tb
            e["after"] += w[o] / tw
            e["picked"] += routine == o
    return plans, picks, checked, misses, effect


SIT = {"after_block": "after your string", "wakeup": "on your wakeup"}


def report(path):
    plans, picks, checked, misses, effect = audit(path)
    out = [f"{pathlib.Path(path).name}: {len(plans)} plans, {checked} picks made under a plan"]
    if not checked:
        out.append("Nothing to check: no plan was in force, or the log predates the plan audit fields.")
        return "\n".join(out)
    if misses:
        out.append(f"Fidelity: {len(misses)} mismatches between the plan and the factors applied:")
    else:
        out.append(f"Fidelity: all {checked} picks applied exactly the plan's factors, in the right situation, "
                   "and no others.")
    for m in misses[:20]:
        out.append(f"  plan {m[0]}, {m[1]}, {m[2]}: plan said x{m[3]:.2f}, brain applied x{m[4]:.2f}")
    for pid, p in plans.items():
        rows = [(k, e) for k, e in effect.items() if k[0] == pid]
        if not rows:
            continue
        out.append(f"Plan {pid}: \"{p['line']}\"")
        for (_, sit, o), e in sorted(rows, key=lambda kv: (kv[0][1], -kv[1]["f"])):
            n = e["n"]
            word = "lean on" if e["f"] > 1 else "ease off"
            out.append(f"  {SIT.get(sit, sit)}, {word} {setreport.OPT.get(o, o)} (x{e['f']:.2f}), {n} picks: chance "
                       f"{100 * e['before'] / n:.0f}% -> {100 * e['after'] / n:.0f}%, picked {e['picked']} "
                       f"({100 * e['picked'] / n:.0f}%)")
    return "\n".join(out)


if __name__ == "__main__":
    print(report(sys.argv[1] if len(sys.argv) > 1 else setreport.newest_log()))
