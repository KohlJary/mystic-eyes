"""The story of a run of sets against one person: what the reasoner thought of them set by set, and whether it was right.

Per set: the score, the habits it read (its counting), the plans it sent (the reasoner's one-line nudges) and how
each scored, and its notebook (what it wrote down between rounds, from <player>.reasoner-history.json). The raw
material for "after set 1 it thought X; by set 5 it knew Y", with the rounds to watch for each beat.

usage:
  python tools/story.py --player kohl [--since "2026-12-26 10:00"] [--out FILE.md]

Local, like every profile: it's that person's data. Show it only with their yes (CLAUDE.md, remembering opponents).
Written to local/stories/ by default, which git ignores.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import pathlib
import re

import setreport

REPO = pathlib.Path(__file__).resolve().parent.parent
PLAYERS = REPO / "local" / "players"
OUT = REPO / "local" / "stories"
HABIT = {"a": "attack", "j": "jump", "n": "wait", "b": "back off"}


def started(path):
    m = re.search(r"spar-(\d{8}-\d{6})", path)
    return datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S") if m else None


def sets_for(player, since):
    out = []
    for f in sorted(glob.glob(str(setreport.WATCH / "spar-*.jsonl"))):
        if not re.search(r"spar-\d{8}-\d{6}\.jsonl$", f):       # tagged logs are self-tests
            continue
        t = started(f)
        if since and t < since:
            continue
        a = setreport.analyze(f)
        if a["player"] == player and a["rounds"]:
            out.append((t, datetime.datetime.fromtimestamp(os.path.getmtime(f)), a))
    return out


def plans(path):
    """[(id, line, n outcomes, mean score)] in the order sent"""
    sent, score = {}, collections.defaultdict(list)
    for r in setreport.load(path):
        if "plan" in r and isinstance(r["plan"], dict) and r["plan"].get("id"):
            sent.setdefault(r["plan"]["id"], r["plan"].get("line", ""))
        if "outcome" in r and r["outcome"].get("plan"):
            score[r["outcome"]["plan"]].append(r["outcome"]["score"])
    return [(i, line, len(score[i]), sum(score[i]) / len(score[i]) if score[i] else None) for i, line in sent.items()]


def notebook_for(hist, t0, t1):
    for entry in hist.values():
        s = datetime.datetime.strptime(entry["saved"], "%Y-%m-%d %H:%M:%S")
        if t0 <= s <= t1 + datetime.timedelta(minutes=2):
            return entry["notebook"]
    return []


def habits(read):
    ab = read.get("after_block") if isinstance(read, dict) else None
    if not isinstance(ab, dict) or not sum(ab.values()):
        return "no read yet"
    tot = sum(ab.values())
    top = sorted(ab.items(), key=lambda kv: -kv[1])[:3]
    return ", ".join(f"{HABIT.get(k, k)} {100 * v / tot:.0f}%" for k, v in top)


def story(player, since):
    h = PLAYERS / f"{player}.reasoner-history.json"
    hist = json.loads(h.read_text()) if h.exists() else {}
    sets = sets_for(player, since)
    lines = [f"# {player}: {len(sets)} sets" + (f" since {since:%Y-%m-%d %H:%M}" if since else ""), ""]
    you = bot = 0
    for k, (t0, t1, a) in enumerate(sets, 1):
        rw = sum(r["bot"] == "lost" for r in a["rounds"])
        rl = sum(r["bot"] == "won" for r in a["rounds"])
        you, bot = you + rw, bot + rl
        lines += [f"## Set {k} ({t0:%H:%M}), {a['you']} vs {a['bot']}: rounds you {rw}, it {rl}", "",
                  f"- after a blocked string, it read you as: {habits(a['first_read'])} at the start, "
                  f"{habits(a['last_read'])} by the end"]
        for i, line, n, m in plans(a["path"]):
            lines.append(f"- plan {i}: \"{line}\"" + (f" ({n} exchanges, mean {m:+.2f})" if n else " (no exchanges scored)"))
        nb = notebook_for(hist, t0, t1)
        if nb:
            lines.append("- its notebook:")
            lines += [f"  - {x}" for x in nb]
        bad = [r["n"] for r in a["rounds"] if r["bot"] == "lost"]
        if bad:
            lines.append(f"- rounds you took (Watch a round): {', '.join(map(str, bad))}")
        lines.append("")
    if sets:
        lines.append(f"Overall: you took {you} rounds, it took {bot} ({100 * bot / max(you + bot, 1):.0f}% for it).")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", required=True)
    ap.add_argument("--since", help='"YYYY-MM-DD HH:MM"; default: every set on file')
    ap.add_argument("--out")
    a = ap.parse_args()
    since = datetime.datetime.strptime(a.since, "%Y-%m-%d %H:%M") if a.since else None
    text = story(a.player, since)
    out = pathlib.Path(a.out) if a.out else OUT / f"{a.player}-{datetime.datetime.now():%Y%m%d-%H%M}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n")
    print(text)
    print(f"\n(written to {out})")


if __name__ == "__main__":
    main()
