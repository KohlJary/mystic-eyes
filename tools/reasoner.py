"""The reasoner on the stack: between rounds, a small local model rewrites the bot's plan.

It follows one spar log as it's written. At every round break it summarizes what the bot saw (the score, the read on
the opponent, which of its options scored, how the last plan did) and asks a local model (Ollama; the shipped build
will use llama.cpp with the same prompt) for a plan: a one-line intent and a multiplier for some of the options the
hands already have. The brain applies it in pick() from the next exchange on. The model never sees the game, never
acts in the hot loop and can't invent inputs: unknown options are dropped and multipliers are clamped to 0.25-3.

Every call is kept in local/plans/<log>.reasoner.jsonl (summary, raw answer, latency) for receipts.

usage: python tools/reasoner.py [--tag TAG | --log spar-....jsonl] [--model qwen2.5:1.5b]
"""
import argparse
import collections
import glob
import json
import pathlib
import re
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
PLANS = REPO / "local" / "plans"

SYSTEM = """You are the strategist for a fighting-game AI playing Street Fighter III: 3rd Strike as Ken.
Between rounds you rewrite its game plan. You see what it saw: the score, the opponent's habits, and which of its own
options have been winning or losing exchanges. Lean on options that counter the opponent's most common habit and that
have been scoring; turn down options that keep losing. Consider the score: protect a lead, take more risks when behind.
Answer with JSON only: {"why": "<one sentence: the opponent's biggest habit and what beats it>",
"line": "<the plan in at most 10 words, said to yourself>", "weights": {"<option>": <multiplier>}}.
Multipliers go from 0.25 (almost never) to 3 (much more often); 1 is unchanged. Use only the options listed.
Change at most 5 options."""

COUNTERS = {"after_block": {"attack": "shoryu", "throw": "shoryu", "jump": "guard", "nothing": "throw", "back": "crmk"},
            "wakeup": {"attack": "bait_dp", "throw": "walk_out", "jump": "guard", "nothing": "throw"}}
DESC = {"shoryu": "invincible uppercut: beats attacks and throws, loses big if blocked",
        "bait_dp": "stand off their wakeup, block their button, punish it",
        "guard": "block and wait", "throw": "throw them (beats waiting and blocking)",
        "chain_low": "fast low jabs (beats slow buttons and walking)", "crmk": "crouching medium kick poke",
        "crmk_fb": "crouching kick into fireball (a pressure combo)", "crmp": "crouching medium punch poke",
        "clmp": "close medium punch (frame trap)", "stmk": "standing medium kick poke", "hadoken": "fireball",
        "walk_in": "walk forward", "walk_out": "walk back out of range", "dash_in": "dash forward",
        "jump_in": "jump in with a kick (risky: anti-airs beat it)", "neutral_jmk": "jump straight up with a kick"}
SIT = {"after_block": "after the opponent's blocked string", "wakeup": "when the opponent gets up"}


def load(path):
    rows = []
    for line in open(path):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def summarize(rows, last_plan):
    rounds = [r["event"] for r in rows if "event" in r and r["event"].startswith("round_end")]
    won = sum("_bot_won_" in e for e in rounds)
    lost = sum("_bot_lost_" in e for e in rounds)
    reads = [r["read"] for r in rows if "read" in r]
    read = reads[-1] if reads else {}
    opts = set()
    for r in rows:
        d = r.get("decision")
        if d:
            opts.update(o for o, _ in d.get("options", []))
    score = collections.defaultdict(lambda: [0, 0])
    for r in rows[-3000:]:
        if "outcome" in r:
            o = r["outcome"]
            s = score[(o["kind"], o["option"])]
            s[0] += o["score"]
            s[1] += 1
    jr = [r["decision"]["jump_rate"] for r in rows if "decision" in r and "jump_rate" in r["decision"]]
    lines = [f"Rounds so far: the AI won {won}, lost {lost}."]
    if rounds:
        last = rounds[-1]
        m = re.search(r"_bot_(won|lost|draw)_life_(-?\d+)_(-?\d+)", last)
        if m:
            lines.append(f"Last round: the AI {m.group(1)} (its life {m.group(2)}, the opponent's {m.group(3)}).")
    for kind in ("after_block", "wakeup"):
        t = read.get(kind) or {}
        tot = sum(t.values())
        if tot >= 1:
            top = sorted(t.items(), key=lambda kv: -kv[1])
            lines.append(f"Opponent {SIT[kind]}: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in top if v / tot >= 0.05)
                         + f" (the usual counter to {top[0][0]} is {COUNTERS[kind].get(top[0][0], '?')}).")
    if jr:
        lines.append(f"Opponent jumps {jr[-1]:.1f} times per 10 seconds of neutral (over 1.5 is a lot).")
    scored = sorted(((k, v) for k, v in score.items() if v[1] >= 3), key=lambda kv: kv[1][0] / kv[1][1])
    if scored:
        lines.append("Recent exchanges (net wins over tries): " + "; ".join(
            f"{opt} ({kind}): {v[0]:+d}/{v[1]}" for (kind, opt), v in scored))
    if last_plan:
        lines.append(f"Last plan: \"{last_plan['line']}\" with {json.dumps(last_plan['w'])}.")
    lines.append("Options the AI has:\n" + "\n".join(f"- {o}: {DESC.get(o, o)}" for o in sorted(opts)))
    return "\n".join(lines), sorted(opts)


def ask(model, host, summary, opts):
    schema = {"type": "object", "properties": {"why": {"type": "string"}, "line": {"type": "string"},
                                               "weights": {"type": "object", "additionalProperties": {"type": "number"}}},
              "required": ["why", "line", "weights"]}
    body = {"model": model, "system": SYSTEM, "prompt": summary, "stream": False, "format": schema,
            "options": {"temperature": 0.3, "num_predict": 160}}
    req = urllib.request.Request(host.rstrip("/") + "/api/generate", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = json.loads(r.read())["response"]
    dt = time.time() - t0
    try:
        ans = json.loads(raw)
    except ValueError:
        return None, raw, dt
    w = {}
    for k, v in (ans.get("weights") or {}).items():
        if k in opts and isinstance(v, (int, float)):
            w[k] = round(max(0.25, min(3.0, float(v))), 2)
    w = dict(sorted(w.items(), key=lambda kv: -abs(kv[1] - 1))[:5])
    line = re.sub(r"[^A-Za-z0-9 ,.'!?:%_-]", "", str(ans.get("line", ""))).strip()
    if len(line) > 60:
        line = line[:60].rsplit(" ", 1)[0]
    return {"line": line or "adjusting", "w": w, "why": str(ans.get("why", ""))[:200]}, raw, dt


def write_plan(path, pid, plan):
    ws = ", ".join(f"{k} = {v}" for k, v in plan["w"].items())
    text = f'return {{ id = {pid}, line = "{plan["line"]}", w = {{ {ws} }} }}\n'
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def follow(log, model, host):
    PLANS.mkdir(parents=True, exist_ok=True)
    plan_path = PLANS / (log.stem + ".lua")
    trace = PLANS / (log.stem + ".reasoner.jsonl")
    seen_rounds, pid, last_plan = 0, 0, None
    print(f"reasoner: following {log.name} with {model}")
    while True:
        rows = load(log)
        n = sum(1 for r in rows if "event" in r and r["event"].startswith("round_end"))
        if n > seen_rounds:
            seen_rounds = n
            summary, opts = summarize(rows, last_plan)
            try:
                plan, raw, dt = ask(model, host, summary, opts)
            except Exception as e:                       # the model being down never stops the match
                plan, raw, dt = None, f"error: {e}", 0
            rec = {"round": n, "summary": summary, "raw": raw, "latency_s": round(dt, 2), "plan": plan}
            with open(trace, "a") as f:
                f.write(json.dumps(rec) + "\n")
            if plan:
                pid += 1
                write_plan(plan_path, pid, plan)
                last_plan = plan
                print(f"round {n}: plan {pid} in {dt:.1f}s: {plan['line']} {plan['w']}")
            else:
                print(f"round {n}: no plan ({raw[:80]})")
        if any("event" in r and r["event"].startswith("set_end") for r in rows[-5:]):
            return
        if time.time() - log.stat().st_mtime > 60:      # the game closed (or stalled): nothing more to plan
            print("reasoner: the log went quiet, done")
            return
        time.sleep(0.5)


def find_log(tag, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        pat = f"spar-*-{tag}.jsonl" if tag else "spar-*.jsonl"
        fs = sorted(glob.glob(str(WATCH / pat)), key=lambda f: pathlib.Path(f).stat().st_mtime)
        if fs and time.time() - pathlib.Path(fs[-1]).stat().st_mtime < 60:
            return pathlib.Path(fs[-1])
        time.sleep(1)
    raise SystemExit("reasoner: no fresh spar log appeared")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--log")
    ap.add_argument("--model", default="qwen2.5:1.5b")
    ap.add_argument("--host", default="http://localhost:11434")
    a = ap.parse_args()
    follow(pathlib.Path(a.log) if a.log else find_log(a.tag), a.model, a.host)
