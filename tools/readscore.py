"""How often was the read right? Scores each exchange instead of each round.

For every blocked-string and wakeup exchange in a spar log:
  predicted - the read's top habit for that situation just before their answer
  actual    - what they did (the read's update when it saw their answer)
  answered  - whether the bot's choice is a counter to what they actually did (the brain's COUNTERS table)
Reported per experiment arm (from the choice events), so arms can be compared on the read, not only on rounds.
The read logged here is the overall one; corner-split reads aren't logged separately yet.

usage: python tools/readscore.py LOG [LOG ...]   (.jsonl or .jsonl.gz)
"""
import collections
import gzip
import json
import re
import sys

DECAY = 0.85                 # the brain's read: every answer decays the tally by 0.85 and adds 1 to what they did

COUNTERS = {"after_block": {"attack": {"shoryu"}, "throw": {"shoryu", "walk_out"}, "jump": {"guard"},
                            "nothing": {"throw", "chain_low"}, "back": {"crmk"}},
            "wakeup": {"attack": {"bait_dp"}, "throw": {"walk_out", "bait_dp"}, "jump": {"guard"},
                       "nothing": {"throw"}}}


def rows(path):
    op = gzip.open if path.endswith(".gz") else open
    for line in op(path, "rt"):
        try:
            yield json.loads(line)
        except ValueError:
            pass


def score(paths):
    tot = collections.defaultdict(lambda: collections.Counter())
    for p in paths:
        prev = None
        pending = {}                      # kind -> (option, arm, predicted)
        for r in rows(p):
            e = r.get("event", "")
            m = re.match(r"choice_(after_block|wakeup):(\w+?)_read_(\w+)$", e)
            if m and prev:
                kind, opt, arm = m.groups()
                t = prev.get(kind) or {}
                pred = max(t, key=lambda k: t[k]) if t and sum(t.values()) >= 2 else None
                pending[kind] = (opt, arm, pred)
            if "read" in r:
                cur = r["read"]
                if prev:
                    for kind in ("after_block", "wakeup"):
                        a, b = prev.get(kind) or {}, cur.get(kind) or {}
                        up = [k for k in b if abs(b[k] - (DECAY * a.get(k, 0) + 1)) < 0.03]   # the brain's update
                        if len(up) == 1 and kind in pending:
                            actual = up[0]
                            opt, arm, pred = pending.pop(kind)
                            c = tot[(arm, kind)]
                            c["n"] += 1
                            c["predicted"] += pred is not None
                            c["pred_right"] += pred == actual
                            c["answered"] += opt in COUNTERS[kind].get(actual, set())
                prev = cur
    return tot


if __name__ == "__main__":
    tot = score(sys.argv[1:])
    arms = sorted({a for a, _ in tot})
    print(f"{'arm':10} {'situation':12} {'n':>5} {'read right':>11} {'answer beat it':>15}")
    for arm in arms:
        allc = collections.Counter()
        for kind in ("after_block", "wakeup"):
            c = tot.get((arm, kind))
            if not c:
                continue
            allc.update(c)
            pr = f"{100 * c['pred_right'] / c['predicted']:.0f}%" if c["predicted"] else "-"
            print(f"{arm:10} {kind:12} {c['n']:5} {pr:>11} {100 * c['answered'] / c['n']:14.0f}%")
        if allc["n"]:
            pr = f"{100 * allc['pred_right'] / allc['predicted']:.0f}%" if allc["predicted"] else "-"
            print(f"{arm:10} {'both':12} {allc['n']:5} {pr:>11} {100 * allc['answered'] / allc['n']:14.0f}%")
