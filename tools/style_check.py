"""Do the regulars play like themselves? Two checks from their sets' decision logs (p1_decision lines).

usage: python tools/style_check.py <log> [<log> ...]      (logs named spar-*-reg-<name>-*.jsonl)
1. signature: each regular should rank first of all regulars on their own signature share.
2. blind: split every set into chunks of CHUNK decisions; a nearest-centroid classifier trained on the OTHER sets
   (leave one set out) names who played each chunk from routine shares alone. Chance is 1 in the number of regulars.
Routine names are mapped back to the game-neutral intents through knowledge/<game>/intents.json, so the check
reads the same for any game.
"""
import collections
import json
import math
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
CHUNK = 150
SIGNATURE = {  # regular -> intents whose combined share is their signature
    "rook": ["guard"], "vex": ["advance", "dash", "throw", "low_pressure", "frame_trap"],
    "mona": ["projectile", "projectile_cancel"], "pip": ["jump_approach", "neutral_jump"],
    "gamble": ["reversal_move", "reversal_bait"], "sato": ["poke", "sweep"],
}


def intent_of(game="sfiii3"):
    m = json.loads((REPO / "knowledge" / game / "intents.json").read_text())["options"]
    return {opt: k for k, opts in m.items() for opt in opts}


def load(paths):
    inv = intent_of()
    sets = []  # (regular, [intent, ...])
    for p in paths:
        name = re.search(r"reg-([a-z]+)-", pathlib.Path(p).name)
        if not name:
            continue
        seq = []
        for line in open(p, errors="replace"):
            if '"p1_decision"' in line:
                r = json.loads(line)["p1_decision"]["routine"]
                seq.append(inv.get(r, r))
        if seq:
            sets.append((name.group(1), seq))
    return sets


def shares(seq, keys):
    c = collections.Counter(seq)
    n = max(1, len(seq))
    return [c[k] / n for k in keys]


def main(paths):
    sets = load(paths)
    regs = sorted({r for r, _ in sets})
    keys = sorted({x for _, s in sets for x in s})
    pooled = {r: [x for rr, s in sets if rr == r for x in s] for r in regs}
    print("1. signature share (%), each regular should lead their own column")
    sig_cols = [r for r in SIGNATURE if r in regs]
    print(f"{'':8}" + "".join(f"{c:>9}" for c in sig_cols))
    leads = 0
    for r in regs:
        row = []
        for c in sig_cols:
            v = 100 * sum(collections.Counter(pooled[r])[k] for k in SIGNATURE[c]) / len(pooled[r])
            row.append(v)
        print(f"{r:8}" + "".join(f"{v:9.1f}" for v in row))
    for c in sig_cols:
        col = {r: sum(collections.Counter(pooled[r])[k] for k in SIGNATURE[c]) / len(pooled[r]) for r in regs}
        top = max(col, key=col.get)
        ok = top == c
        leads += ok
        print(f"  {c:7} leads own signature: {'yes' if ok else 'NO (' + top + ' does)'}")
    right = total = 0
    conf = collections.Counter()
    for i, (r, seq) in enumerate(sets):
        cents = {}
        for rr in regs:
            train = [x for j, (q, s) in enumerate(sets) if q == rr and j != i for x in s]
            if train:
                cents[rr] = shares(train, keys)
        for a in range(0, len(seq) - CHUNK + 1, CHUNK):
            v = shares(seq[a:a + CHUNK], keys)
            guess = min(cents, key=lambda rr: math.dist(v, cents[rr]))
            right += guess == r
            total += 1
            conf[(r, guess)] += 1
    print(f"\n2. blind: {right}/{total} chunks of {CHUNK} decisions named correctly "
          f"({100 * right / max(1, total):.0f}%; chance {100 / len(regs):.0f}%)")
    for r in regs:
        row = {g: conf[(r, g)] for g in regs if conf[(r, g)]}
        print(f"  {r:7} -> {row}")
    return leads, len(sig_cols), right, total


if __name__ == "__main__":
    main(sys.argv[1:])
