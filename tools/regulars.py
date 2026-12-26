"""Sample players ("regulars"): pick their characters from the game data, run sets against the bot, keep records.

usage:
  python tools/regulars.py roster                      each regular's main and second, and why (the trait scores)
  python tools/regulars.py pick <name> [--bot 11]      the character they'd bring to a set against the bot now
  python tools/regulars.py set <name> [--bot 11] [--secs 240] [--turbo] [--learn] [--cold]
                                                       play a set (headless) and record it; --cold: the bot
                                                       ignores its profile of this regular (still records)
  python tools/regulars.py record                      every regular's history, per character

Mains come from knowledge/sfiii3/profiles.lua (the lab's roster data), never by hand: each regular weights traits
(fireball, DP, fast poke, poke reach, anti-air quality), every character is scored on them (z-scores across the
roster), and a little personal noise from the regular's seed breaks ties the way a person's taste would.
Per set: with probability `counterpick` (and enough history) they bring whatever has done best against the bot's
character; after `switch_after` losses in a row with their main, they swap main and second.
Records live outside the repo: ~/.local/share/mystic-eyes/regulars/<name>.json.
"""
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
KNOW = REPO / "knowledge" / "sfiii3"
STATE = pathlib.Path(os.environ.get("MYSTIC_REGULARS_DIR", "~/.local/share/mystic-eyes/regulars")).expanduser()
LOGS = REPO / "games" / "sfiii3" / "mystic-watch"


def roster():
    """chara id -> traits, parsed from the generated profiles.lua."""
    out = {}
    for line in (KNOW / "profiles.lua").read_text().splitlines():
        m = re.match(r"\s*\[(\d+)\] = (.*),\s*--\s*(\S+)", line)
        if not m:
            continue
        cid, body, name = int(m.group(1)), m.group(2), m.group(3)

        def num(part, field):
            mm = re.search(part + r" = \{[^}]*?" + field + r" = (-?\d+)", body)
            return int(mm.group(1)) if mm else None
        out[cid] = {"name": name,
                    "fast_poke": -(num("poke", "startup") or 10),
                    "poke_reach": num("poke", "reach") or 80,
                    "antiair": (num("aa", "top") or 80) - 3 * (num("aa", "startup") or 8),
                    "fireball": 1.0 if "fireball =" in body else 0.0,
                    "dp": 1.0 if "dp =" in body else 0.0}
        out[cid]["no_fireball"] = 1.0 - out[cid]["fireball"]
    return out


def zscores(rost):
    traits = [k for k in next(iter(rost.values())) if k != "name"]
    z = {c: {} for c in rost}
    for t in traits:
        vals = [rost[c][t] for c in rost]
        mu = sum(vals) / len(vals)
        sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals)) or 1
        for c in rost:
            z[c][t] = max(-1.5, min(1.5, (rost[c][t] - mu) / sd))   # one extreme number shouldn't decide a taste
    return z


def load_regulars():
    return {r["name"]: r for r in json.loads((KNOW / "regulars.json").read_text())["regulars"]}


def ranked(reg, rost, z):
    rng = random.Random(reg["seed"])
    scored = []
    for c in sorted(rost):
        s = sum(w * z[c].get(t, 0) for t, w in reg["prefers"].items()) + rng.gauss(0, 0.5)
        scored.append((s, c))
    scored.sort(reverse=True)
    return scored


def state(name):
    p = STATE / f"{name.lower()}.json"
    if p.exists():
        return json.loads(p.read_text())
    return {"name": name, "sets": [], "swapped": False, "streak": 0}


def save_state(st):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{st['name'].lower()}.json").write_text(json.dumps(st, indent=1))


def pick(reg, bot, rost, z, st, rng):
    """the character for this set, and why."""
    top = ranked(reg, rost, z)
    main, second = top[0][1], top[1][1]
    if st.get("swapped"):
        main, second = second, main
    vs = [s for s in st["sets"] if s["bot"] == bot]
    if vs and rng.random() < reg.get("counterpick", 0) and len(vs) >= 2:
        rec = {}
        for s in vs:
            w, n = rec.get(s["chara"], (0, 0))
            rec[s["chara"]] = (w + s["won"], n + s["won"] + s["lost"])
        best = max(rec, key=lambda c: (rec[c][0] + 1) / (rec[c][1] + 2))
        return best, f"counterpick: best record against chara {bot} ({rec[best][0]}/{rec[best][1]} rounds)"
    return main, ("main" if not st.get("swapped") else "switched to the other main after a losing streak")


def style_env(reg, game="sfiii3"):
    """the regular's game-neutral style, mapped through this game's intents.json into the brain's style string."""
    m = json.loads((REPO / "knowledge" / game / "intents.json").read_text())
    out = {}
    for k, v in reg["style"].items():
        if k in m["options"]:
            for opt in m["options"][k]:
                out[opt] = v
        elif k in m["scalars"]:
            out[m["scalars"][k]] = v
        elif k in m["ranges"]:
            r = m["ranges"][k]
            out[r["key"]] = r[v] if isinstance(v, str) else v
        else:
            print(f"warning: {reg['name']}: style '{k}' has no meaning in {game} (intents.json)", file=sys.stderr)
    return ",".join(f"{k}={v}" for k, v in out.items())


def run_set(reg, chara, bot, secs, turbo, learn, cold=False):
    tag = f"reg-{reg['name'].lower()}-{int(time.time())}"
    env = dict(os.environ, MYSTIC_SPAR_SELFTEST="1", MYSTIC_SPAR_ROUNDS="1", MYSTIC_SPAR_READ="1",
               MYSTIC_SPAR_P2=str(bot), MYSTIC_P1_CHARA=str(chara), MYSTIC_P1_REGULAR=reg["name"],
               MYSTIC_P1_STYLE=style_env(reg),
               MYSTIC_P1_SEED=str(reg["seed"] + len(state(reg["name"])["sets"])),
               MYSTIC_P1_LEVEL=str(reg.get("level", 0.6)), MYSTIC_P1_LEARN="1" if learn else "",
               MYSTIC_TURBO="1" if turbo else "0",
               # the bot keeps a profile of each regular (synthetic players: no consent question)
               MYSTIC_PLAYER=f"regular-{reg['name'].lower()}", MYSTIC_PLAYER_COLD="1" if cold else "",
               MYSTIC_SPAR_SEED=str(91 + 13 * len(state(reg["name"])["sets"])))
    subprocess.run(["bash", str(REPO / "scripts" / "headless.sh"), str(secs), tag], env=env, check=True)
    log = sorted(LOGS.glob(f"spar-*-{tag}.jsonl"))
    if not log:
        sys.exit(f"no log for {tag}: the set didn't start")
    won = lost = 0
    for line in log[-1].read_text(errors="replace").splitlines():
        if '"round_end' in line:
            if "_bot_won" in line:
                lost += 1           # the bot won: the regular lost the round
            elif "_bot_lost" in line:
                won += 1
    return log[-1].name, won, lost


def main(argv):
    cmd = argv[0] if argv else "roster"
    regs, rost = load_regulars(), roster()
    z = zscores(rost)
    bot = int(argv[argv.index("--bot") + 1]) if "--bot" in argv else 11
    if cmd == "roster":
        for reg in regs.values():
            top = ranked(reg, rost, z)
            why = lambda c: ", ".join(f"{t} {z[c][t]:+.1f}" for t in reg["prefers"])
            print(f"{reg['name']:7} ({reg['blurb']})")
            for s, c in top[:2]:
                print(f"    {rost[c]['name']:8} score {s:+.2f}   [{why(c)}]")
    elif cmd == "pick":
        reg = regs[argv[1]]
        st = state(reg["name"])
        c, why = pick(reg, bot, rost, z, st, random.Random(reg["seed"] * 7919 + len(st["sets"])))
        print(f"{reg['name']} brings {rost[c]['name']} (chara {c}): {why}")
    elif cmd == "set":
        reg = regs[argv[1]]
        st = state(reg["name"])
        c, why = pick(reg, bot, rost, z, st, random.Random(reg["seed"] * 7919 + len(st["sets"])))
        secs = int(argv[argv.index("--secs") + 1]) if "--secs" in argv else 240
        print(f"{reg['name']} brings {rost[c]['name']} (chara {c}): {why}")
        log, won, lost = run_set(reg, c, bot, secs, "--turbo" in argv, "--learn" in argv, "--cold" in argv)
        st["sets"].append({"chara": c, "bot": bot, "won": won, "lost": lost, "log": log, "why": why})
        st["streak"] = st["streak"] + 1 if lost > won else 0
        if st["streak"] >= reg.get("switch_after", 99):
            st["swapped"], st["streak"] = not st.get("swapped"), 0
            print(f"  {reg['name']} has lost {reg['switch_after']} sets in a row with that main: switching")
        save_state(st)
        print(f"  {reg['name']} won {won}, lost {lost} rounds. log: {log}")
    elif cmd == "record":
        for reg in regs.values():
            st = state(reg["name"])
            per = {}
            for s in st["sets"]:
                w, l = per.get(s["chara"], (0, 0))
                per[s["chara"]] = (w + s["won"], l + s["lost"])
            line = ", ".join(f"{rost[c]['name']} {w}-{l}" for c, (w, l) in per.items()) or "no sets yet"
            print(f"{reg['name']:7} {line}")


if __name__ == "__main__":
    main(sys.argv[1:])
