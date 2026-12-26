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
import os
import pathlib
import re
import time
import urllib.request
import urllib.error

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
DESC = {"shoryu": "invincible uppercut, very unsafe if blocked", "bait_dp": "block briefly, then uppercut",
        "guard": "block and wait", "throw": "throw", "chain_low": "fast low jabs", "crmk": "crouching medium kick",
        "crmk_fb": "crouching kick into fireball", "crmp": "crouching medium punch", "clmp": "close medium punch",
        "stmk": "standing medium kick", "hadoken": "fireball", "walk_in": "walk forward",
        "walk_out": "walk back out of range", "dash_in": "dash forward", "jump_in": "jump in with a kick",
        "neutral_jmk": "jump straight up with a kick",
        "grab": "command grab (beats blocking, more damage than a throw)"}
def opts(state, kind):
    """the options it has here: the usual ones plus any the hands used that aren't (a grappler's grab)."""
    seen = [o for k, o, _, _ in (state.outcomes if state else []) if k == kind]
    return OPTS[kind] + [o for o in dict.fromkeys(seen) if o not in OPTS[kind] and o in DESC]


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



# ---- v1: two loops, per-situation tilts, graded ------------------------------------------------------------------
# Bet #262 showed v0's free-form global x3 multipliers fighting the read. v1: the model picks, per situation, one
# option to lean on and one to avoid (multiple choice, so a small model can do it); each becomes a bounded nudge
# (x1.5 / x0.67) on top of the read's counters, never a replacement. A tactical call fires mid-round every few
# scored exchanges; a strategic call at round breaks writes one hypothesis into a notebook the tactical calls see.
# Every outcome carries the plan id that was live, so each tilt is graded and the grades go back into the prompt.
LEAN, AVOID = 1.5, 0.67
LOSER_N, LOSER_MEAN = 6, -0.15     # a record this bad (recent, in this situation) takes the option off the lean list
HOLD_N = 4                         # a live nudge stays until it has 4+ exchanges and is net losing (or 12+ and even)
STRATEGIC_EVERY = 3                # rounds between hypotheses
SCORED = ("after_block", "wakeup")
OPTS = {"after_block": ["guard", "throw", "chain_low", "shoryu", "walk_out", "crmk"],
        "wakeup": ["chain_low", "throw", "guard", "walk_out", "bait_dp"]}

TACTICAL = """You coach a fighting-game AI (Street Fighter III: 3rd Strike, Ken) live, mid-round. Its arithmetic
already reads the opponent's habits and counters them; you nudge it. For each situation pick one option to lean on
and one to avoid, or "none". Trust the measured scores (what each option actually scored when the opponent did that) over
any theory: lean on the option that scores best against their most common answer; avoid what keeps losing. Respect the record of your past nudges: if a lean lost, drop it. Don't change a nudge that is winning.
Answer JSON only."""

STRATEGIC = """You are the strategist for a fighting-game AI (Street Fighter III: 3rd Strike, Ken). The round just
ended. In one sentence, write your hypothesis about this opponent and what the AI should test next round. Base it on
the numbers, including which of your nudges won or lost. Answer JSON only: {"hypothesis": "..."}."""


class State:
    def __init__(self):
        self.read, self.rounds, self.won, self.lost = {}, 0, 0, 0
        self.outcomes = []           # (kind, option, score, plan id)
        self.measured = collections.defaultdict(lambda: [0.0, 0])   # (kind, their answer, option) -> [score sum, n]
        self.prior = {}              # the same, carried from earlier sets with this player (faded); kept apart for saving
        self.last_round = ""
        self.offset = 0

    def feed(self, path):
        with open(path) as f:
            f.seek(self.offset)
            data = f.read()
        cut = data.rfind("\n") + 1
        self.offset += len(data[:cut].encode())
        ends = []
        for line in data[:cut].splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if "read" in r:
                self.read = r["read"]
            elif "outcome" in r:
                o = r["outcome"]
                self.outcomes.append((o["kind"], o["option"], o["score"], o.get("plan", 0)))
                if o.get("resp"):
                    m = self.measured[(o["kind"], o["resp"], o["option"])]
                    m[0] += o["score"]; m[1] += 1
            elif "label" in r:
                o = r["label"]
                m = self.measured[(o["kind"], o["resp"], o["option"])]
                m[0] += o["score"]; m[1] += 1
            elif "event" in r and r["event"].startswith("round_end"):
                self.rounds += 1
                self.won += "_bot_won_" in r["event"]
                self.lost += "_bot_lost_" in r["event"]
                self.last_round = r["event"]
                ends.append(r["event"])
        return ends


def tilt_record(state, plans):
    """Each (situation, lean/avoid, option) the model has used, graded by the outcomes in that situation while it was live."""
    rec = collections.defaultdict(lambda: [0, 0])
    for kind, opt, score, pid in state.outcomes:
        p = plans.get(pid)
        if not p:
            continue
        for move, which in (p["picks"].get(kind) or {}).items():
            if which and which != "none":
                r = rec[(kind, move, which)]
                r[0] += score
                r[1] += 1
    return rec


def recent_record(state, kind, n=60):
    sc = collections.defaultdict(lambda: [0, 0])
    for k, o, s, _ in state.outcomes[-n:]:
        if k == kind:
            sc[o][0] += s
            sc[o][1] += 1
    return sc


def losers(state, kind):
    return {o for o, (s, n) in recent_record(state, kind).items() if n >= LOSER_N and s / n <= LOSER_MEAN}


def tactical_prompt(state, plans, notebook, live):
    out = [f"Rounds: the AI won {state.won}, lost {state.lost}."]
    recent = state.outcomes[-60:]
    for kind in SCORED:
        t = state.read.get(kind) or {}
        tot = sum(t.values()) or 0
        out.append(f"\nSituation {kind} ({SIT[kind]}):")
        if tot > 0:
            top = sorted(t.items(), key=lambda kv: -kv[1])
            out.append("  opponent does: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in top if v / tot >= 0.05))
            for resp, v in top[:2]:
                if v / tot < 0.15:
                    continue
                both = collections.defaultdict(lambda: [0.0, 0])
                for src in (state.prior, state.measured):
                    for key, (sc, nn) in src.items():
                        both[key][0] += sc
                        both[key][1] += nn
                ms = sorted(((o, sn) for (k2, r2, o), sn in both.items() if k2 == kind and r2 == resp and sn[1] >= 3),
                            key=lambda kv: -kv[1][0] / kv[1][1])
                if ms:
                    out.append(f"  measured, when they {resp}: " + ", ".join(f"{o} {sn[0] / sn[1]:+.2f} ({sn[1]:.0f})" for o, sn in ms[:4]))
        sc = collections.defaultdict(lambda: [0, 0])
        for k, o, s, _ in recent:
            if k == kind:
                sc[o][0] += s
                sc[o][1] += 1
        if sc:
            out.append("  AI options, net exchanges won over tries (recent): "
                       + ", ".join(f"{o} {v[0]:+d}/{v[1]}" for o, v in sorted(sc.items(), key=lambda kv: -kv[1][0])))
        out.append("  choices: " + ", ".join(f"{o} ({DESC.get(o, o)})" for o in opts(state, kind)))
        bad = losers(state, kind)
        if bad:
            out.append("  losing here, whatever the theory (you can't lean on these): " + ", ".join(sorted(bad)))
        if live and live["picks"].get(kind):
            pk = live["picks"][kind]
            out.append(f"  current nudge: lean {pk.get('lean', 'none')}, avoid {pk.get('avoid', 'none')}")
    rec = tilt_record(state, plans)
    if rec:
        out.append("\nRecord of your nudges (net exchanges in that situation while the nudge was live):")
        for (kind, move, which), (n, tries) in sorted(rec.items(), key=lambda kv: -kv[1][1])[:8]:
            out.append(f"  {move} {which} in {kind}: {n:+d} over {tries}")
    if notebook:
        out.append("\nYour notebook: " + " | ".join(notebook[-3:]))
    return "\n".join(out)


# When the GPU is full (another model holds it), Ollama can't load ours and answers HTTP 500. Then run on the CPU:
# slower (20-30 s a call instead of ~2), but it keeps answering. Try the GPU again every few minutes.
CPU_RETRY_S = 300
_cpu_since = None


def call(model, host, system, prompt, schema, num_predict=200):
    global _cpu_since
    if _cpu_since and time.time() - _cpu_since > CPU_RETRY_S:
        _cpu_since = None                                  # time to see whether the GPU is free again
    def once(cpu):
        opts = {"temperature": 0.2, "num_predict": num_predict}   # no thinking: it can eat the whole budget
        if cpu:
            opts["num_gpu"] = 0
        body = {"model": model, "system": system, "prompt": prompt, "stream": False, "format": schema, "think": False,
                "options": opts}
        req = urllib.request.Request(host.rstrip("/") + "/api/generate", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120 if cpu else 60) as r:
            return json.loads(r.read())["response"]
    t0 = time.time()
    try:
        raw = once(_cpu_since is not None)
    except urllib.error.HTTPError as e:
        if e.code != 500 or _cpu_since is not None:
            raise
        print("reasoner: the GPU is full (HTTP 500 loading the model); falling back to the CPU")
        _cpu_since = time.time()
        raw = once(True)
    return raw, time.time() - t0


def on_cpu():
    return _cpu_since is not None


def tactical(model, host, prompt, state=None):
    lean_ok = {k: [o for o in opts(state, k) if not (state and o in losers(state, k))] for k in SCORED}
    sit = {k: {"type": "object", "properties": {"lean": {"enum": lean_ok[k] + ["none"]},
                                                 "avoid": {"enum": opts(state, k) + ["none"]}},
               "required": ["lean", "avoid"]} for k in SCORED}
    # the picks first: a wordy model (qwen3:4b) can run out of tokens inside "why", and then the answer is lost
    schema = {"type": "object", "properties": {**sit, "line": {"type": "string"}, "why": {"type": "string"}},
              "required": [*SCORED, "line", "why"]}
    raw, dt = call(model, host, TACTICAL, prompt, schema, num_predict=400)
    try:
        ans = json.loads(raw)
    except ValueError:                       # cut off in "why": the picks before it still count
        cut = raw.rfind(', "line"')
        cut = cut if cut > 0 else raw.rfind(',\n  "line"')
        try:
            ans = json.loads(raw[:cut] + "}") if cut > 0 else None
        except ValueError:
            ans = None
        if not ans:
            return None, raw, dt
    picks, sit_w = {}, {}
    for k in SCORED:
        a = ans.get(k) or {}
        lean = a.get("lean") if a.get("lean") in lean_ok[k] else "none"
        avoid = a.get("avoid") if a.get("avoid") in opts(state, k) and a.get("avoid") != lean else "none"
        picks[k] = {"lean": lean, "avoid": avoid}
        w = {}
        if lean != "none":
            w[lean] = LEAN
        if avoid != "none":
            w[avoid] = AVOID
        if w:
            sit_w[k] = w
    line = re.sub(r"[^A-Za-z0-9 ,.'!?:%_-]", "", str(ans.get("line", ""))).strip()
    # the overlay line: the model's own words only when they're words (small models echo "none" or option ids);
    # otherwise said from its picks, which are what actually changed
    if len(line.split()) < 3 or line.lower().startswith("none") or "_" in line:
        line = picks_line(picks)
    if len(line) > 80:
        line = line[:80].rsplit(" ", 1)[0]
    return {"line": line, "picks": picks, "sit": sit_w, "why": str(ans.get("why", ""))[:200]}, raw, dt


SHORT = {"shoryu": "uppercut", "guard": "blocking", "throw": "throws", "chain_low": "low jabs", "walk_out": "stepping back",
         "crmk": "cr.MK", "bait_dp": "baiting reversals", "grab": "grabs", "crmp": "cr.MP", "clmp": "close MP"}


def picks_line(picks):
    """e.g. 'after your string: +low jabs -blocking. your wakeup: +baiting reversals -throws'"""
    parts = []
    for k, label in (("after_block", "after your string"), ("wakeup", "your wakeup")):
        p = picks.get(k) or {}
        bits = [f"+{SHORT.get(p['lean'], p['lean'])}"] if p.get("lean", "none") != "none" else []
        bits += [f"-{SHORT.get(p['avoid'], p['avoid'])}"] if p.get("avoid", "none") != "none" else []
        if bits:
            parts.append(f"{label}: " + " ".join(bits))
    return ". ".join(parts) or "no change: the read is doing fine"


def write_plan_v1(path, pid, plan):
    sits = ", ".join(f"{k} = {{ " + ", ".join(f"{o} = {v}" for o, v in w.items()) + " }" for k, w in plan["sit"].items())
    text = f'return {{ id = {pid}, line = "{plan["line"]}", sit = {{ {sits} }} }}\n'
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(path)


# ---- memory per player (Kohl: no development over time) ---------------------------------------------------------
# For a consenting player (MYSTIC_PLAYER, the same opt-in as the profile), the reasoner keeps what it learned about
# them next to their profile: its notebook of hypotheses, the record of its nudges, and the measured scores, faded by
# CARRY between sets like the profile. Deleting the profile deletes this too (tools/mystic.py forget).
CARRY = 0.7
PLAYERS = REPO / "local" / "players"


def safe_id(pid):
    s = re.sub(r"[^a-z0-9_-]", "_", (pid or "").lower())
    return s if 0 < len(s) <= 64 else None


def memory_path(pid):
    sid = safe_id(pid)
    return PLAYERS / f"{sid}.reasoner.json" if sid else None


def load_memory(pid):
    p = memory_path(pid)
    if not p or not p.exists():
        return {"sets": 0, "notebook": [], "nudges": {}, "measured": {}}
    try:
        m = json.loads(p.read_text())
    except ValueError:
        return {"sets": 0, "notebook": [], "nudges": {}, "measured": {}}
    for table in ("nudges", "measured"):
        m[table] = {k: [v[0] * CARRY, v[1] * CARRY] for k, v in (m.get(table) or {}).items() if v[1] * CARRY >= 0.5}
    return m


def save_memory(pid, mem, state, plans, notebook):
    p = memory_path(pid)
    if not p:
        return
    nudges = dict(mem.get("nudges") or {})
    for (kind, move, which), (n, tries) in tilt_record(state, plans).items():
        k = f"{kind}|{which}|{move}"
        old = nudges.get(k, [0, 0])
        nudges[k] = [old[0] + n, old[1] + tries]
    measured = dict(mem.get("measured") or {})
    for (kind, resp, opt), (sc, n) in state.measured.items():
        k = f"{kind}|{resp}|{opt}"
        old = measured.get(k, [0, 0])
        measured[k] = [old[0] + sc, old[1] + n]
    out = {"sets": mem.get("sets", 0) + 1, "notebook": (mem.get("notebook", []) + notebook)[-8:],
           "nudges": nudges, "measured": measured}
    PLAYERS.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(p)
    # the whole notebook, set by set (the memory keeps only the last 8 lines): what it thought of them, when.
    # Local like the rest, deleted with the profile; it's what tools/story.py tells the story from.
    h = p.with_name(p.name.replace(".reasoner.json", ".reasoner-history.json"))
    try:
        hist = json.loads(h.read_text()) if h.exists() else {}
    except ValueError:
        hist = {}
    hist[str(out["sets"])] = {"saved": time.strftime("%Y-%m-%d %H:%M:%S"), "notebook": notebook}
    h.write_text(json.dumps(hist, indent=1))


def memory_lines(mem):
    out = []
    if mem.get("sets"):
        out.append(f"\nFrom {mem['sets']} earlier set(s) with this player:")
        for k, (n, tries) in sorted((mem.get("nudges") or {}).items(), key=lambda kv: -kv[1][1])[:6]:
            kind, which, move = k.split("|")
            if tries >= 2:
                out.append(f"  your nudge {move} {which} in {kind}: {n:+.1f} over {tries:.0f}")
        for line in (mem.get("notebook") or [])[-3:]:
            out.append(f"  earlier hypothesis: {line}")
    return out


def follow_v1(log, model, host, every=4, min_gap=2.0, player=None):
    PLANS.mkdir(parents=True, exist_ok=True)
    plan_path = PLANS / (log.stem + ".lua")
    trace = PLANS / (log.stem + ".reasoner.jsonl")
    st, plans, notebook = State(), {}, []
    mem = load_memory(player) if player else None
    if mem:                                                # what earlier sets measured, as a head start
        for k, v in (mem.get("measured") or {}).items():
            kind, resp, opt = k.split("|")
            st.prior[(kind, resp, opt)] = [v[0], v[1]]
    pid, live, at_n, last_call = 0, None, 0, 0.0
    down = False
    since = {k: 0 for k in SCORED}              # outcome index where each situation's live nudge started
    print(f"reasoner v1: following {log.name} with {model}")
    while True:
        ends = st.feed(log)
        rec = None
        if ends and st.rounds % STRATEGIC_EVERY == 0:      # strategic: a hypothesis every few round breaks
            try:
                raw, dt = call(model, host, STRATEGIC, tactical_prompt(st, plans, notebook, live) +
                               f"\nThe round that ended: {ends[-1]}",
                               {"type": "object", "properties": {"hypothesis": {"type": "string"}}, "required": ["hypothesis"]}, 120)
                h = str(json.loads(raw).get("hypothesis", ""))[:200]
                notebook.append(f"after round {st.rounds}: {h}")
                rec = {"kind": "strategic", "round": st.rounds, "raw": raw, "latency_s": round(dt, 2)}
            except Exception as e:
                rec = {"kind": "strategic", "round": st.rounds, "raw": f"error: {e}"}
            with open(trace, "a") as f:
                f.write(json.dumps(rec) + "\n")
        if ends and mem is not None:
            save_memory(player, mem, st, plans, notebook)
        n = len(st.outcomes)
        if (ends or n - at_n >= every) and time.time() - last_call >= min_gap:
            at_n, last_call = n, time.time()
            prompt = tactical_prompt(st, plans, notebook, live)
            if mem:
                prompt += "\n" + "\n".join(memory_lines(mem))
            try:
                plan, raw, dt = tactical(model, host, prompt, st)
            except Exception as e:
                plan, raw, dt = None, f"error: {e}", 0
                if not down:                               # never fail silently: say so on the overlay
                    why = ("Ollama isn't running" if "refused" in str(e) else
                           "the model wouldn't load (GPU full?)" if "500" in str(e) else "no answer from the model")
                    pid += 1
                    write_plan_v1(plan_path, pid, {"line": "reasoner offline: " + why, "sit": {}})
                    print(f"reasoner offline: {e}")
                    down, live = True, None
            else:
                down = False
            with open(trace, "a") as f:
                f.write(json.dumps({"kind": "tactical", "round": st.rounds, "outcomes": n, "prompt": prompt,
                                    "raw": raw, "latency_s": round(dt, 2), "plan": plan}) + "\n")
            if plan and live:                             # hysteresis: a live nudge holds until it has lost
                for k in SCORED:
                    if plan["picks"][k] == live["picks"].get(k):
                        continue
                    rec = [s for kk, _, s, _ in st.outcomes[since[k]:] if kk == k]
                    old = live["picks"].get(k) or {}
                    still_ok = old.get("lean", "none") not in losers(st, k)
                    if still_ok and (len(rec) < HOLD_N or (sum(rec) >= 0 and len(rec) < 12)):
                        plan["picks"][k] = old            # keep it
                        if k in live["sit"]:
                            plan["sit"][k] = live["sit"][k]
                        else:
                            plan["sit"].pop(k, None)
                    else:
                        since[k] = n
            if plan:
                if live and plan["picks"] == live["picks"]:
                    pass                                   # same nudges: keep the plan id, so its grade keeps adding up
                else:
                    pid += 1
                    plans[pid] = plan
                    live = plan
                    write_plan_v1(plan_path, pid, plan)
                    print(f"r{st.rounds} x{n}: plan {pid} in {dt:.1f}s: {plan['line']} {plan['sit']}")
        if time.time() - log.stat().st_mtime > 60:
            print("reasoner: the log went quiet, done")
            return
        time.sleep(0.25)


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
    ap.add_argument("--model", default="qwen3:8b")     # the bets' model; the shipped build will want smaller
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--format", default="v1", choices=["v0", "v1"])
    ap.add_argument("--player", default=os.environ.get("MYSTIC_PLAYER"), help="consenting player: keep memory per player")
    a = ap.parse_args()
    log = pathlib.Path(a.log) if a.log else find_log(a.tag)
    if a.format == "v0":
        follow(log, a.model, a.host)
    else:
        follow_v1(log, a.model, a.host, player=a.player)
