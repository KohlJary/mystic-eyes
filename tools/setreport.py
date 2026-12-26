"""Your set: a plain-words analysis of one spar log, for the launcher's after-set screen (and the terminal).

Reads only the spar log (games/<game>/mystic-watch/spar-*.jsonl): round results, the read as it changed, the
bot's scored exchanges, the moves the eyes named, and its jump bookkeeping. Nothing here reads memory or the
watcher log, so everything it says is something the bot itself saw or did.

usage: python tools/setreport.py [spar-log.jsonl]      (default: the newest log of a person playing)
"""
import collections
import glob
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
PACK = json.loads((REPO / "games" / "sfiii3" / "pack.json").read_text())
NAMES = PACK["characters"]

SIT = {"after_block": "after the bot blocks your string", "wakeup": "when you get up",
       "neutral": "in neutral", "air": "in the air"}
RESP = {"attack": "attack", "throw": "throw", "jump": "jump", "nothing": "wait", "back": "back off"}
OPT = {"shoryu": "shoryuken", "guard": "blocking", "throw": "throwing", "chain_low": "low pokes", "crmk": "cr.MK",
       "bait_dp": "baiting your reversal", "walk_out": "stepping back", "clmp": "close MP", "crmp": "cr.MP"}
ADVICE = {
    ("after_block", "attack"): "When your string gets blocked, stop and block. It's waiting for you to press.",
    ("after_block", "throw"): "Your tick throws after a blocked string got predictable. Mix in a block or a step back.",
    ("after_block", "jump"): "Jumping after a blocked string is getting read. Block first, then decide.",
    ("wakeup", "attack"): "Getting up, block first. Pressing buttons on wakeup is how it beat you.",
    ("wakeup", "throw"): "Your wakeup throws are getting baited. Block on wakeup sometimes, so they have to guess.",
    ("wakeup", "jump"): "Jumping on wakeup is getting read. Block first.",
}


def newest_log():
    for f in sorted(glob.glob(str(WATCH / "spar-*.jsonl")), reverse=True):
        if re.search(r"spar-\d{8}-\d{6}\.jsonl$", f):          # untagged: a person at the controls
            return f
    return None


def load(path):
    out = []
    for line in open(path):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def shares(t):
    tot = sum(t.values())
    return {k: v / tot for k, v in t.items()} if tot > 0.5 else {}


def analyze(path):
    rows = load(path)
    ev = [(r["t"], r["event"]) for r in rows if "event" in r]
    p1 = p2 = None
    for _, e in ev:
        m = re.match(r"match_start_p2_chara_(\d+)_p1_chara_(\d+)", e)
        if m:
            p2, p1 = m.group(1), m.group(2)
            break
    rounds = []
    for t, e in ev:
        m = re.match(r"round_end_(\d+)_\w+?_bot_(won|lost|draw)_life_(-?\d+)_(-?\d+)", e)
        if m:
            rounds.append({"n": int(m.group(1)), "bot": m.group(2), "bot_life": int(m.group(3)),
                           "you_life": int(m.group(4))})
    # games: best of 3 rounds (first to 2 round wins)
    games, cur = [], {"you": 0, "bot": 0, "rounds": []}
    for r in rounds:
        cur["rounds"].append(r)
        if r["bot"] == "won":
            cur["bot"] += 1
        elif r["bot"] == "lost":
            cur["you"] += 1
        if cur["you"] == 2 or cur["bot"] == 2:
            games.append(cur)
            cur = {"you": 0, "bot": 0, "rounds": []}
    reads = [r["read"] for r in rows if "read" in r]
    first_read, last_read = (reads[0], reads[-1]) if reads else ({}, {})
    outcomes = collections.defaultdict(lambda: collections.Counter())
    tries = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        if "outcome" in r:
            o = r["outcome"]
            outcomes[o["kind"]][o["option"]] += o["score"]
            tries[o["kind"]][o["option"]] += 1
    moves = collections.defaultdict(collections.Counter)
    for r in rows:
        if "seen_move" in r and r["seen_move"]["move"] != "?":
            moves[r["seen_move"]["sit"]][r["seen_move"]["move"]] += 1
    # jumps as the brain counts them (clean liftoffs to jump height; the coach's own tally counts launches too)
    jr = [r["decision"]["jump_rate"] for r in rows if "decision" in r and "jump_rate" in r["decision"]]
    jump_rate = jr[-1] if jr else None
    anti = sum(1 for _, e in ev if e == "p2_antiair")
    warm = next((e for _, e in ev if e.startswith("player_profile_") and "_warm" in e), None)
    # when did it first lean on a read? the first decision whose reason cites what you do
    adapted = None
    for r in rows:
        d = r.get("decision")
        if d and re.search(r"\byou (jump|mash|press|throw|attack|wake|block|wait|tend)", d.get("why", "")):
            adapted = (r["t"], d["why"])
            break
    stack = collections.defaultdict(list)          # kind -> [(round, {option: share})]
    starts = [t for t, e in ev if e.startswith("round_start")]
    for r in rows:
        d = r.get("decision")
        if not d or not d.get("options"):
            continue
        why = d.get("why", "")
        kind = "after_block" if why.startswith("your string ended") else "wakeup" if why.startswith("you're getting up") \
            or why.startswith("you got up") else None
        if not kind:
            continue
        tot = sum(w for _, w in d["options"]) or 1
        rnd = sum(1 for s0 in starts if s0 <= r["t"])
        stack[kind].append((rnd, {o: w / tot for o, w in d["options"]}))
    m = re.search(r"player_profile_(.+?)_(?:loaded|new_player)", next((e for _, e in ev if e.startswith("player_profile_")), ""))
    return {"path": path, "player": m.group(1) if m else None, "stack": stack, "you": NAMES.get(p1, f"chara {p1}"), "bot": NAMES.get(p2, f"chara {p2}"),
            "rounds": rounds, "games": games, "unfinished": cur if cur["rounds"] else None,
            "first_read": first_read, "last_read": last_read, "outcomes": outcomes, "tries": tries,
            "moves": moves, "jump_rate": jump_rate, "anti": anti, "adapted": adapted, "warm": warm,
            "round_starts": [t for t, e in ev if e.startswith("round_start")]}


def round_of(a, t):
    n = 0
    for i, s in enumerate(a["round_starts"], 1):
        if s <= t:
            n = i
    return n


COUNTER = {"after_block": "shoryu", "wakeup": "bait_dp"}


def stack_lines(a):
    """how its choices shifted inside the set: the counter's share of the stack, first rounds vs last."""
    out = []
    for kind, seq in a["stack"].items():
        if len(seq) < 6:
            continue
        rounds = sorted({r for r, _ in seq})
        early = [w for r, w in seq if r <= rounds[0] + 1]
        late = [w for r, w in seq if r >= rounds[-1] - 1]
        def avg(ws, o):
            return 100 * sum(w.get(o, 0) for w in ws) / max(len(ws), 1)
        last = seq[-1][1]
        top = sorted(last.items(), key=lambda kv: -kv[1])[:4]
        moved = max(last, key=lambda o: abs(avg(late, o) - avg(early, o)))
        out.append(f"{SIT[kind].capitalize()}: {OPT.get(moved, moved)} went from {avg(early, moved):.0f}% of its options "
                   f"in the first rounds to {avg(late, moved):.0f}% by the end.")
        out.append("  Its last stack there: " + ", ".join(f"{OPT.get(o, o)} {100 * w:.0f}%" for o, w in top) + ".")
    return out


def history(player, upto):
    """this player's earlier sets from their profile's history, oldest first, each analyzed the same way."""
    import ast  # noqa: F401  (the profile is Lua; the launcher has the reader)
    sys.path.insert(0, str(REPO / "tools"))
    import launcher
    prof = launcher.read_profile(player) or {}
    h = prof.get("history", {})
    runs = list(h.values()) if isinstance(h, dict) else h
    out = []
    for r in runs:
        p = WATCH / r.get("log", "")
        if p.exists() and p.name <= pathlib.Path(upto).name:
            out.append((r, analyze(str(p))))
    if pathlib.Path(upto).name not in [x[0].get("log") for x in out]:
        out.append(({"log": pathlib.Path(upto).name, "date": "this set"}, analyze(upto)))
    return out


def trend_lines(a):
    if not a.get("player"):
        return []
    sets = history(a["player"], a["path"])
    if len(sets) < 2:
        return ["This is your first set on file. Play a few more and this shows how it learns you over time."]
    out = []
    for i, (r, s2) in enumerate(sets, 1):
        rw = sum(1 for x in s2["rounds"] if x["bot"] == "lost")
        rl = sum(1 for x in s2["rounds"] if x["bot"] == "won")
        ab = shares(s2["last_read"].get("after_block", {})).get("attack", 0)
        wk = shares(s2["last_read"].get("wakeup", {})).get("attack", 0)
        sh = [w.get("shoryu", 0) for _, w in s2["stack"].get("after_block", [])]
        out.append(f"Set {i} ({r.get('date', '?')}): rounds {rw}-{rl}; you pressed after a blocked string "
                   f"{100 * ab:.0f}%, on wakeup {100 * wk:.0f}%; shoryu {100 * sum(sh) / max(len(sh), 1):.0f}% of its stack there.")
    return out


def report(a):
    """the analysis as screen lines: [(heading, [lines])]."""
    out = []
    yw = sum(1 for g in a["games"] if g["you"] == 2)
    bw = len(a["games"]) - yw
    rw = sum(1 for r in a["rounds"] if r["bot"] == "lost")
    rl = sum(1 for r in a["rounds"] if r["bot"] == "won")
    head = [f"{a['you']} (you) vs {a['bot']} (the bot). Games {yw}-{bw}, rounds {rw}-{rl}."]
    for i, g in enumerate(a["games"], 1):
        rs = ", ".join(("you" if r["bot"] == "lost" else "bot" if r["bot"] == "won" else "draw") for r in g["rounds"])
        head.append(f"Game {i}: {'you' if g['you'] == 2 else 'the bot'} {max(g['you'], g['bot'])}-{min(g['you'], g['bot'])} ({rs}).")
    if a["unfinished"]:
        head.append(f"Unfinished game: {a['unfinished']['you']}-{a['unfinished']['bot']}.")
    out.append(("The set", head))

    habits, worst = [], None
    for kind in ("after_block", "wakeup"):
        now = shares(a["last_read"].get(kind, {}))
        before = shares(a["first_read"].get(kind, {}))
        if not now:
            continue
        top = sorted(now.items(), key=lambda kv: -kv[1])
        line = f"{SIT[kind].capitalize()}: " + ", ".join(f"{RESP.get(k, k)} {100 * v:.0f}%" for k, v in top if v >= 0.08)
        k0, v0 = top[0]
        if before and abs(v0 - before.get(k0, 0)) >= 0.15:
            line += f" (was {100 * before.get(k0, 0):.0f}% coming in)"
        habits.append(line + ".")
        if k0 in ("attack", "throw", "jump") and (worst is None or v0 > worst[2]):
            worst = (kind, k0, v0)
    if a["jump_rate"] is not None:
        habits.append(f"You jump about {a['jump_rate']:.1f} times per 10 s of neutral"
                      + (f"; it anti-aired you {a['anti']} times." if a["anti"] else "."))
    out.append(("Your habits", habits or ["Not enough exchanges to say yet."]))

    bot = []
    if a["adapted"]:
        t, why = a["adapted"]
        r = round_of(a, t)
        if r <= 1 and a["warm"]:
            bot.append(f"It came in remembering you from your profile: \"{why}\".")
        else:
            bot.append(f"It first played off a read in round {r}: \"{why}\".")
    for kind in ("after_block", "wakeup"):
        sc = a["outcomes"].get(kind)
        if not sc:
            continue
        best = max(sc.items(), key=lambda kv: kv[1])
        worst_opt = min(sc.items(), key=lambda kv: kv[1])
        n = sum(a["tries"][kind].values())
        if best[1] > 0:
            bot.append(f"{SIT[kind].capitalize()}, {OPT.get(best[0], best[0])} worked best for it "
                       f"(+{best[1]} over {a['tries'][kind][best[0]]} tries of {n}).")
        if worst_opt[1] < 0 and worst_opt[1] / a["tries"][kind][worst_opt[0]] <= -0.15:
            bot.append(f"You beat its {OPT.get(worst_opt[0], worst_opt[0])} there ({worst_opt[1]} over "
                       f"{a['tries'][kind][worst_opt[0]]} tries). Keep doing what you did.")
    out.append(("What the bot did", bot or ["It didn't get enough exchanges to learn from."]))

    sl = stack_lines(a)
    if sl:
        out.append(("Your habits in its stack", sl))
    tl = trend_lines(a)
    if tl:
        out.append(("Across your sets", tl))

    mv = []
    for sit in ("after_block", "wakeup", "neutral", "air"):
        c = a["moves"].get(sit)
        if c:
            tot = sum(c.values())
            mv.append(f"{SIT[sit].capitalize()}: " + ", ".join(f"{m} {100 * n / tot:.0f}%" for m, n in c.most_common(3)) + ".")
    if mv:
        out.append(("Your buttons", mv))

    if worst and (worst[0], worst[1]) in ADVICE:
        take = [ADVICE[(worst[0], worst[1])] + f" ({RESP[worst[1]]} {100 * worst[2]:.0f}% {SIT[worst[0]]}.)"]
    elif (a["jump_rate"] or 0) >= 1.5 and a["anti"] >= 5:
        take = ["Your jumps are getting anti-aired. Walk and poke instead."]
    else:
        take = ["No single habit stood out. Run it back and see what it finds."]
    out.append(("Try next set", take))
    return out


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else newest_log()
    if not p:
        sys.exit("no spar log yet")
    for h, lines in report(analyze(p)):
        print(f"\n{h}")
        for line in lines:
            print("  " + line)
