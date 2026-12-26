"""How fast does the read follow a habit switch? usage: python tools/switch_flip.py <spar-log.jsonl> [...]

For each dummy_switch event: count the bot's after-block decisions until the read's top after-block answer matches the
dummy's new habit (mash -> attack; sit -> nothing or back). A phase that ends (next switch, or log end) before the
read flips is reported as censored, never as a flip.
"""
import json
import re
import statistics
import sys

TARGET = {"mash": {"attack"}, "sit": {"nothing", "back"}}


def phases(path):
    rows = [json.loads(l) for l in open(path, errors="replace") if l.strip()]
    out, cur = [], None
    for r in rows:
        e = r.get("event", "")
        m = re.match(r"dummy_switch_\d+_to_(\w+)", e)
        if m:
            if cur:
                out.append(cur)
            cur = {"to": m.group(1), "t": r["t"], "n": 0, "flip": None}
            continue
        d = r.get("decision")
        if cur and d and d["why"].startswith("your string ended") and d.get("read_on"):
            cur["n"] += 1
            t = d.get("after_block") or {}
            if cur["flip"] is None and sum(t.values()) >= 2 and max(t, key=t.get) in TARGET[cur["to"]]:
                cur["flip"] = cur["n"]
    if cur:
        out.append(cur)
    return out


if __name__ == "__main__":
    allp = [p for f in sys.argv[1:] for p in phases(f)]
    flips = [p["flip"] for p in allp if p["flip"] is not None]
    cens = [p for p in allp if p["flip"] is None]
    for to in ("mash", "sit"):
        f = [p["flip"] for p in allp if p["to"] == to and p["flip"] is not None]
        c = sum(1 for p in allp if p["to"] == to and p["flip"] is None)
        print(f"to {to}: {len(f)} flipped, median {statistics.median(f) if f else '-'} after-block decisions, "
              f"{c} censored (switched again first)")
    print(f"all: {len(allp)} switches, {len(flips)} flipped, median {statistics.median(flips) if flips else '-'}, "
          f"{len(cens)} censored; flip counts {sorted(flips)}")
