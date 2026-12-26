"""Write a sparring session out as a play-by-play, every line with links to the log lines that back it.

usage: python tools/playbyplay.py <spar-log.jsonl> [<watcher-log.jsonl>] [--all | --summary] > playbyplay.md
--summary: one short paragraph per round for casual reading (result, what the read concluded, how acting on it
went, up to three highlights with links). The full log is untouched; the summary only selects. A hit is credited
to a read-driven choice only if it lands before the bot's next decision, so no hit is ever credited twice.
Key moments only, by default: read-driven choices (after a blocked string, on wakeup), anti-airs, hits taken and
landed, and the read itself whenever it shifts. --all includes every decision. Links are relative paths with line
anchors (file.jsonl#L123), so they work when the logs sit next to the output, as they do in a receipt.
"""
import json
import pathlib
import sys

NAME = {"crmk": "cr.MK", "crmk_fb": "cr.MK into fireball", "stmk": "st.MK", "crmp": "cr.MP", "clmp": "close MP",
        "sweep": "sweep", "chain_low": "a low chain", "throw": "a throw", "shoryu": "a Dragon Punch",
        "bait_dp": "a DP bait", "crhp": "cr.HP anti-air", "guard": "guard", "block_low": "block low",
        "block_high": "block high", "walk_in": "walk in", "walk_out": "back off", "dash_in": "dash in",
        "hadoken": "a fireball", "jump_in": "jump in", "neutral_jmk": "neutral jump MK", "wait": "wait"}


def nm(k):
    return NAME.get(k, k)


def load(path):
    rows = []
    for i, line in enumerate(open(path, errors="replace"), 1):
        try:
            rows.append((i, json.loads(line)))
        except Exception:
            pass
    return rows


def top_read(t):
    tot = sum(t.values())
    if tot < 2:
        return None
    k, v = max(t.items(), key=lambda kv: kv[1])
    return k, round(100 * v / tot)


def odds(d):
    opts = d.get("options") or []
    tot = sum(w for _, w in opts)
    for k, w in opts:
        if k == d["routine"] and tot:
            return round(100 * w / tot)
    return None


def p1_action(watch, t):
    """What P1 visibly did around frame t, from the watcher (by frame), or None."""
    if not watch:
        return None
    r = watch.get(t)
    if not r:
        return None
    p1 = r[1]["p1"]
    if p1.get("y", 0) > 0:
        return "were in the air"
    if p1.get("atk"):
        return "were attacking"
    if p1.get("posture") == 0x26:
        return "were down"
    return None


VERB = {"attack": "attack", "throw": "throw", "jump": "jump", "nothing": "do nothing", "back": "back off"}


def summary(spar, rows):
    """One paragraph per round: result, the read's conclusions, how acting on it went, up to three highlights."""
    rounds, cur = [], None
    for i, r in rows:
        e = r.get("event", "")
        if e.startswith("round_start"):
            fac = "learn" if "_learn_" in e else "read"
            cur = {"n": e.split("_")[2], "arm": "on" if e.endswith("_on") else "off", "fac": fac, "items": [],
                   "start": r["t"]}
            rounds.append(cur)
        elif cur is not None:
            cur["items"].append((i, r))
            if e.startswith("round_end"):
                cur["res"] = "won" if "_bot_won" in e else ("lost" if "_bot_lost" in e else "drew")
                cur = None
    out = [f"# {spar.name}: the short version", ""]
    tot = {"on": [0, 0], "off": [0, 0]}
    for rd in rounds:
        if "res" not in rd:
            continue
        tot[rd["arm"]][0] += rd["res"] == "won"
        tot[rd["arm"]][1] += 1
    fac = "Learning" if any(rd.get("fac") == "learn" for rd in rounds) else "Read"
    for arm in ("on", "off"):
        if tot[arm][1]:
            out.append(f"- {fac} {arm}: the bot won {tot[arm][0]} of {tot[arm][1]} rounds.")
    out.append("")
    for rd in rounds:
        if "res" not in rd:
            continue
        items = rd["items"]
        last = None
        used = landed = punished = 0
        highlights = []
        for k, (i, r) in enumerate(items):
            d = r.get("decision")
            if d:
                last = d
                if d["why"].startswith(("your string ended", "you're getting up")) and d.get("read_on"):
                    used += 1
                    # outcome: the first hit either way while this decision was still the running one, i.e. before
                    # the bot's next decision. One hit can only ever belong to one decision.
                    for j, r2 in items[k + 1:]:
                        if "decision" in r2:
                            break
                        ev = r2.get("event")
                        if ev == "p2_hit" and d["routine"] in ("guard", "walk_out", "block_low", "block_high", "wait"):
                            break      # a hit after guarding isn't the guard's hit: no credit either way
                        if ev == "p2_hit":
                            landed += 1
                            o = odds(d)
                            highlights.append((o or 0, f"f{r['t']}: {d['why'].split('.')[0]}, it read you and chose "
                                               f"{nm(d['routine'])}" + (f" ({o}% odds)" if o else "") +
                                               f". It landed. [decision L{i}]({spar.name}#L{i}) · "
                                               f"[hit L{j}]({spar.name}#L{j})"))
                            break
                        if ev == "p1_hit":
                            punished += 1
                            break
            elif r.get("event") == "p2_antiair" and len(highlights) < 6:
                highlights.append((-1, f"f{r['t']}: anti-aired your jump, 15 frames after it could see it. "
                                   f"[log L{i}]({spar.name}#L{i})"))
        reads = []
        if last and last.get("read_on"):
            for kind, label in (("after_block", "after a blocked string"), ("wakeup", "when getting up")):
                tr = top_read(last.get(kind) or {})
                if tr:
                    reads.append(f"{label} you {VERB.get(tr[0], tr[0])} ({tr[1]}%)")
        lab = "learning" if rd.get("fac") == "learn" else "read"
        para = f"**Round {rd['n']}, {lab} {rd['arm']}: the bot {rd['res']}.** "
        if rd["arm"] == "on" or lab == "learning":
            para += (f"By the end its read said: {'; '.join(reads)}. " if reads else "") + \
                    f"It acted on the read {used} times: {landed} landed a hit, {punished} got hit, " \
                    f"{used - landed - punished} came to nothing."
        else:
            para += "Read off: it played its fixed habits."
        if lab == "learning":
            para += (" It used what it had learned about what works." if rd["arm"] == "on"
                     else " It kept score but chose without it.")
        out += [para, ""]
        for _, h in sorted(highlights, key=lambda x: -x[0])[:3]:
            out.append(f"- {h}")
        out.append("")
    print("\n".join(out))


def main(argv):
    show_all = "--all" in argv
    if "--summary" in argv:
        spar = pathlib.Path([a for a in argv if not a.startswith("--")][0])
        return summary(spar, load(spar))
    args = [a for a in argv if a != "--all"]
    spar = pathlib.Path(args[0])
    wpath = pathlib.Path(args[1]) if len(args) > 1 else None
    rows = load(spar)
    watch = {r["t"]: (i, r) for i, r in load(wpath) if "t" in r} if wpath else None
    out = [f"# Play-by-play: {spar.name}", "",
           "Each line: what the bot saw (15 frames after it happened), what it chose, the odds it rolled, why, and how "
           "it went. Links point at the log lines that back each claim.", ""]
    last_read = {}
    for i, r in rows:
        t = r.get("t")
        if "event" in r:
            e = r["event"]
            link = f"[log L{i}]({spar.name}#L{i})"
            if e.startswith("round_start"):
                arm = ("learning " if "_learn_" in e else "read ") + ("on" if e.endswith("_on") else "off")
                out += ["", f"## Round {e.split('_')[2]} ({arm})", ""]
            elif e.startswith("round_end"):
                res = "won" if "_bot_won" in e else ("lost" if "_bot_lost" in e else "drew")
                out.append(f"- **f{t}** round over: the bot {res}. {link}")
            elif e == "p2_antiair":
                out.append(f"- **f{t}** anti-aired your jump. {link}")
            elif e == "p2_hit":
                out.append(f"- **f{t}** landed a hit on you. {link}")
            elif e == "p1_hit":
                out.append(f"- **f{t}** you hit it. {link}")
            continue
        d = r.get("decision")
        if not d:
            continue
        key = d["why"].startswith(("your string ended", "you're getting up", "you jumped"))
        if not (key or show_all):
            continue
        link = f"[decision L{i}]({spar.name}#L{i})"
        sf = d["seen_frame"]
        wl = ""
        if watch and wpath and sf in watch:
            wi = watch[sf][0]
            wl = f" · [watcher L{wi}]({wpath.name}#L{wi})"
        did = p1_action(watch, sf)
        o = odds(d)
        line = f"- **f{t}** {d['why']}: chose {nm(d['routine'])}" + (f" ({o}% odds)" if o is not None else "")
        if did:
            line += f". At f{sf}, the frame it saw, you {did}"
        out.append(line + f". {link}{wl}")
        # the read, whenever its top answer changes
        if d.get("read_on"):
            for kind, label in (("after_block", "after your blocked strings"), ("wakeup", "when you get up")):
                tr = top_read(d.get(kind) or {})
                if tr and tr != last_read.get(kind) and (not last_read.get(kind) or tr[0] != last_read[kind][0]):
                    verb = VERB.get(tr[0], tr[0])
                    out.append(f"  - read update: {label} you tend to **{verb}** ({tr[1]}% of the tally).")
                    last_read[kind] = tr
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
