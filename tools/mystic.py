"""mystic: pick a game and a mode, or inspect what's under the hood.

usage: python tools/mystic.py              (interactive picker: game, mode, who's playing, settings)
       python tools/mystic.py inspect      (build and open the inspector page)
       python tools/mystic.py forget <name>  (delete a player's profile)
Games are folders under games/ with a pack.json. The picker checks your own romset (tools/find_romset.py), then
launches through the game's sandbox script. Nothing here ever copies or downloads a ROM.
"""
import collections
import html
import json
import os
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import find_romset  # noqa: E402

RED, DIM, BOLD, OFF = "\033[38;5;203m", "\033[2m", "\033[1m", "\033[0m"


def packs():
    out = []
    for p in sorted((REPO / "games").glob("*/pack.json")):
        d = json.loads(p.read_text())
        if d.get("modes"):                 # playable packs only; a scanned-only game (no engine scripts) waits
            out.append(d)
    return out


def ask(prompt, options):
    """options: list of (key, label, note). Returns the chosen key, or None on q."""
    for i, (_, label, note) in enumerate(options, 1):
        print(f"  {RED}{i}{OFF}  {BOLD}{label}{OFF}  {DIM}{note}{OFF}")
    while True:
        a = input(f"{prompt} [1-{len(options)}, q] ").strip().lower()
        if a == "q":
            return None
        if a.isdigit() and 1 <= int(a) <= len(options):
            return options[int(a) - 1][0]


def knowledge_status(pack):
    k = REPO / pack["knowledge"]
    labbed = sorted(f.stem.replace("-normals", "") for f in k.glob("*-normals.json"))
    return labbed


LOCAL = REPO / "local"
PLAYERS = LOCAL / "players"
SETTINGS = LOCAL / "settings.json"

# every knob a session has, with its env name, choices and default. The settings screen shows them all; the last
# values used are remembered in local/settings.json.
KNOBS = [
    # key, label, env, choices [(value, label)], default
    ("mode", "mode", "MYSTIC_SENSEI", [("", "spar: it plays you, reads you, plays against your habits"),
                                       ("1", "sensei: picks one habit, punishes only that, tells you between rounds")], ""),
    ("rounds", "rounds", "MYSTIC_SPAR_ROUNDS", [("1", "real rounds"), ("0", "endless (timer held, life refills)")], "1"),
    ("set", "set", "MYSTIC_SPAR_FT", [("3", "first to 3 games, then the set report"), ("2", "first to 2 games"),
                                      ("5", "first to 5 games"), ("0", "no end: play until you close it")], "3"),
    ("reasoner", "reasoner", "MYSTIC_REASONER", [("", "off"), ("1", "on: a local model nudges its stack mid-round "
                                                                    "(needs Ollama; in test)")], ""),
    ("read", "mid-match read", "MYSTIC_SPAR_READ", [("1", "on: tallies your habits, plays against them"),
                                                    ("0", "off: fixed habits")], "1"),
    ("learn", "what works", "MYSTIC_SPAR_LEARN", [("1", "on: scores its own options, leans on what pays"),
                                                  ("", "off")], "1"),
    ("combos", "combos", "MYSTIC_SPAR_COMBOS", [("", "off"), ("1", "on: uses the combos its lab found (Ken only, so far)")], ""),
    ("level", "level", "MYSTIC_LEVEL", [("0.3", "0.3 easy"), ("0.6", "0.6 default"), ("0.8", "0.8 sharp"),
                                        ("1.0", "1.0 max")], "0.6"),
    ("reaction", "reaction", "MYSTIC_REACTION", [("20", "20 frames: slower eyes"), ("15", "15 frames: human"),
                                                 ("12", "12 frames: sharp")], "15"),
    ("overlay", "overlay", "MYSTIC_OVERLAY", [("play", "play: set score, what it expects from you, its plan"),
                                              ("full", "full: everything, for testing (its picks, its read on you)"),
                                              ("off", "off")], "play"),
]


def load_settings():
    try:
        return json.loads(SETTINGS.read_text())
    except Exception:
        return {}


def save_settings(st):
    LOCAL.mkdir(exist_ok=True)
    SETTINGS.write_text(json.dumps(st, indent=1))


def settings_screen(st):
    """show every knob; change any, or go. Returns the settings, or None on q."""
    while True:
        print()
        for i, (key, label, _, choices, default) in enumerate(KNOBS, 1):
            v = st.get(key, default)
            shown = next((l for c, l in choices if c == v), v)
            print(f"  {RED}{i}{OFF}  {label:15} {BOLD}{shown}{OFF}")
        a = input(f"change [1-{len(KNOBS)}], enter to go, q to quit: ").strip().lower()
        if a == "":
            return st
        if a == "q":
            return None
        if a.isdigit() and 1 <= int(a) <= len(KNOBS):
            key, label, _, choices, default = KNOBS[int(a) - 1]
            print()
            c = ask(label, [(c, l, "") for c, l in choices])
            if c is not None:
                st[key] = c


def knob_env(st):
    return {envname: st.get(key, default) for key, _, envname, _, default in KNOBS}


CONSENT = ("The bot will remember how you play (your habits per situation and what works against you) in a file on "
           "this machine, local/players/<name>.lua. Nothing leaves this machine. Delete it any time with "
           "`mystic forget <name>`. Every match also leaves a play log in games/sfiii3/mystic-watch, on this machine only.")


def safe_id(name):
    s = re.sub(r"[^\w-]", "_", name.strip().lower())
    return s if s and len(s) <= 64 else None


def people():
    """consenting players with a profile (regulars are listed separately)."""
    if not PLAYERS.exists():
        return []
    return sorted(p.stem for p in PLAYERS.glob("*.lua") if not p.stem.startswith("regular-"))


def profile_sets(pid):
    try:
        return int(re.search(r"sets = (\d+)", (PLAYERS / f"{pid}.lua").read_text()).group(1))
    except Exception:
        return 0


def who_is_playing():
    """returns ("", "guest") for no profile, (id, label) for a profile, or None on q."""
    opts = [(p, p, f"profile, {profile_sets(p)} sets") for p in people()]
    opts += [("__new", "New player", "make a profile (asks first)"), ("__guest", "Guest", "no profile (the match log stays on this machine)"),
             ("__forget", "Forget a player", "delete someone's profile")]
    while True:
        w = ask("who's playing", opts)
        if w is None:
            return None
        if w == "__guest":
            return "", "guest"
        if w == "__forget":
            forget_interactive()
            return who_is_playing()
        if w == "__new":
            name = input("name: ").strip()
            pid = safe_id(name)
            if not pid:
                print("letters, digits, - and _ only")
                continue
            print(f"\n{DIM}{CONSENT}{OFF}")
            if input(f"{name}, is that ok? [y/N] ").strip().lower() != "y":
                print("no profile, then: playing as guest")
                return "", "guest"
            PLAYERS.mkdir(parents=True, exist_ok=True)
            return pid, name
        return w, w


def forget(pid):
    p = PLAYERS / f"{pid}.lua"
    mem = PLAYERS / f"{pid}.reasoner.json"            # the reasoner's memory of them goes with the profile
    if mem.exists():
        mem.unlink()
    (PLAYERS / f"{pid}.reasoner-history.json").unlink(missing_ok=True)
    if p.exists():
        p.unlink()
        print(f"forgot {pid}: profile deleted")
        return True
    print(f"no profile named {pid}")
    return False


def forget_interactive():
    ps = people()
    if not ps:
        print("no profiles")
        return
    w = ask("forget", [(p, p, f"{profile_sets(p)} sets") for p in ps])
    if w and input(f"delete {w}'s profile? [y/N] ").strip().lower() == "y":
        forget(w)


def launch_cmd(pack, mode, env):
    sandbox = str(REPO / pack["sandbox"])
    return ["flatpak", "run"] + [f"--env={k}={v}" for k, v in env.items()] + \
           [f"--command={sandbox}", "com.fightcade.Fightcade", pack["modes"][mode]["sandbox_mode"]]


def launch(pack, mode, env):
    cmd = launch_cmd(pack, mode, env)
    print(f"{DIM}launching {pack['title']} ({mode}){OFF}")
    os.execvp(cmd[0], cmd)


def pick_bot_character(pack, st):
    chars = pack["characters"]
    print()
    last = st.get("bot")
    opts = sorted(chars.items(), key=lambda kv: kv[1])
    if last in chars:
        opts = [(last, chars[last])] + [o for o in opts if o[0] != last]
    c = ask("bot plays", [(cid, name, ("last time " if cid == last else "") + pack["graded"].get(cid, ""))
                          for cid, name in opts])
    if c:
        st["bot"] = c
    return c


def regular_session(pack, st):
    """watch one of the regulars play the bot, on your screen."""
    import random
    import regulars as R
    regs, rost = R.load_regulars(), R.roster()
    z = R.zscores(rost)
    print()
    opts = []
    for name, reg in regs.items():
        main = R.ranked(reg, rost, z)[0][1]
        opts.append((name, name, f"{reg['blurb']} (mains {rost[main]['name']})"))
    name = ask("regular", opts)
    if not name:
        return None
    bot = pick_bot_character(pack, st)
    if not bot:
        return None
    reg = regs[name]
    rstate = R.state(name)
    chara, why = R.pick(reg, int(bot), rost, z, rstate, random.Random(reg["seed"] * 7919 + len(rstate["sets"])))
    print(f"\n{name} brings {BOLD}{rost[chara]['name']}{OFF}: {why}")
    print()
    warm = ask("the bot's memory of them", [("warm", "Warm", "starts from its profile of them"),
                                            ("cold", "Cold", "starts fresh (still records the set)")])
    if not warm:
        return None
    return {"MYSTIC_SPAR_SELFTEST": "1", "MYSTIC_P1_CHARA": str(chara), "MYSTIC_P1_REGULAR": name,
            "MYSTIC_P1_STYLE": R.style_env(reg, pack["id"]),
            "MYSTIC_P1_SEED": str(reg["seed"] + len(rstate["sets"])), "MYSTIC_P1_LEVEL": str(reg.get("level", 0.6)),
            "MYSTIC_PLAYER": f"regular-{name.lower()}", "MYSTIC_PLAYER_COLD": "1" if warm == "cold" else "",
            "MYSTIC_SPAR_P2": bot}


def picker():
    print(f"\n{RED}{BOLD}MYSTIC EYES{OFF}  {DIM}a fighting-game AI that sees you a quarter second late{OFF}\n")
    ps = packs()
    rom_dir, sets = find_romset.find()
    opts = []
    for p in ps:
        have = [s for s in p["romsets"] if s in sets]
        note = f"romset found, {len(knowledge_status(p))} characters labbed" if have else "romset not found"
        opts.append((p["id"], p["title"], note))
    opts.append(("inspect", "Inspect", "frame data, profiles, regulars, sessions, audits: everything under the hood"))
    g = ask("game", opts)
    if g is None:
        return
    if g == "inspect":
        return inspect()
    pack = next(p for p in ps if p["id"] == g)
    if not any(s in sets for s in pack["romsets"]):
        print(f"{RED}No {'/'.join(pack['romsets'])} romset found.{OFF} Set MYSTIC_ROMS to your FBNeo ROM folder "
              "(your own romset; mystic never downloads one).")
        return
    print()
    modes = [(k, m["label"], m["note"]) for k, m in pack["modes"].items()]
    modes.insert(1, ("regular", "Watch a regular", "one of the arcade's sample players vs the bot, on your screen"))
    mode = ask("mode", modes)
    if mode is None:
        return
    st = load_settings()
    env = {}
    if mode == "play":
        print()
        who = who_is_playing()
        if who is None:
            return
        if who[0]:
            env["MYSTIC_PLAYER"] = who[0]
        if not pick_bot_character(pack, st):
            return
        env["MYSTIC_SPAR_P2"] = st["bot"]
    elif mode == "regular":
        renv = regular_session(pack, st)
        if renv is None:
            return
        env.update(renv)
        mode = "play"
    if mode == "play":
        st = settings_screen(st)
        if st is None:
            return
        env.update(knob_env(st))
        if env.get("MYSTIC_SPAR_READ") == "0":
            env["MYSTIC_SPAR_LEARN"] = ""     # learning rides on the read's situations
        if env.get("MYSTIC_SENSEI") == "1":
            env["MYSTIC_SPAR_ROUNDS"] = "1"   # sensei grades round by round
    save_settings(st)
    launch(pack, mode, env)


# ---------------------------------------------------------------- inspector
def esc(v):
    return html.escape("" if v is None else str(v))


def inspect(open_it=True):
    out = pathlib.Path(os.environ.get("XDG_CACHE_HOME", pathlib.Path.home() / ".cache")) / "mystic-eyes" / "inspect.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for pack in packs():
        k = REPO / pack["knowledge"]
        parts.append(f"<h2>{esc(pack['title'])}</h2>")
        # frame data, one table per character
        parts.append("<h3>Frame data</h3><p class=dim>Measured by savestate experiment. Startup = frames before the "
                     "first active frame. Graded characters were checked against the community wiki; the rest are "
                     "measured, unverified.</p>")
        for f in sorted(k.glob("*-normals.json")):
            d = json.loads(f.read_text())
            cid = str(d.get("chara_id", ""))
            badge = "graded" if cid in pack.get("graded", {}) or d.get("character") == "Ken" else "unverified"
            rows = "".join(
                f"<tr><td>{esc(n)}</td><td>{esc(m.get('startup'))}</td><td>{esc(m.get('active'))}</td>"
                f"<td>{esc(m.get('recovery'))}</td><td>{esc(m.get('adv_hit'))}</td><td>{esc(m.get('reach', ''))}</td></tr>"
                for n, m in d["moves"].items() if isinstance(m, dict))
            parts.append(f"<details><summary>{esc(d.get('character'))} <span class='b {badge}'>{badge}</span></summary>"
                         "<table><tr><th>move</th><th>startup</th><th>active</th><th>recovery</th><th>on hit</th>"
                         f"<th>reach</th></tr>{rows}</table></details>")
        # profiles
        prof = k / "profiles.lua"
        if prof.exists():
            parts.append("<h3>Sparring profiles</h3><p class=dim>Chosen by written rules over the measured numbers "
                         "(tools/profiles.py), not hand-picked.</p><table><tr><th>character</th><th>poke</th>"
                         "<th>anti-air</th><th>fireball</th><th>DP</th><th>range scale</th></tr>")
            for line in prof.read_text().splitlines():
                m = re.search(r"\[(\d+)\] = (.*),  -- (\S+)", line)
                if not m:
                    continue
                body = m.group(2)
                g = lambda key: (re.search(key + r' = \{ name = "([^"]+)"', body) or [None, "—"])[1]
                s = lambda key: (re.search(key + r' = "([^"]+)"', body) or [None, "—"])[1]
                sc = (re.search(r"scale = ([\d.]+)", body) or [None, "—"])[1]
                parts.append(f"<tr><td>{esc(m.group(3))}</td><td>{esc(g('poke'))}</td><td>{esc(g('aa'))}</td>"
                             f"<td>{esc(s('fireball'))}</td><td>{esc(s('dp'))}</td><td>{esc(sc)}</td></tr>")
            parts.append("</table>")
        # sessions
        logs = sorted((REPO / "games" / pack["id"] / "mystic-watch").glob("spar-*.jsonl"), reverse=True)[:8]
        if logs:
            parts.append("<h3>Recent sparring sessions</h3><p class=dim>Every choice the bot made is logged with the "
                         "situation behind it.</p>")
        for lg in logs:
            ev = []
            for line in lg.read_text(errors="replace").splitlines():
                try:
                    ev.append(json.loads(line)["event"])
                except Exception:
                    pass
            hits = collections.Counter(e for e in ev if e in ("p1_hit", "p2_hit", "p2_antiair", "p2_block"))
            rounds = collections.Counter(re.sub(r"round_end_\d+_read_(\w+?)_bot_(won|lost|draw).*", r"\1 \2", e)
                                         for e in ev if e.startswith("round_end"))
            choices = collections.Counter(e.split("_read_")[0][7:] for e in ev if e.startswith("choice_"))
            head = ev[0] if ev else ""
            parts.append(f"<details><summary>{esc(lg.stem)} <span class=dim>{esc(head)}</span></summary>"
                         f"<p>you hit it {hits['p1_hit']}, it hit you {hits['p2_hit']}, anti-airs {hits['p2_antiair']}, "
                         f"blocks {hits['p2_block']}</p>"
                         + (f"<p>rounds: {esc(dict(rounds))}</p>" if rounds else "")
                         + (f"<p>read choices: {esc(dict(choices.most_common(8)))}</p>" if choices else "")
                         + "</details>")
    # players (consenting people) and the regulars: what the bot remembers, and how the regulars have done
    parts.append("<h2>Players</h2><p class=dim>Profiles of people who said yes, kept in local/players on this machine "
                 "only. <code>mystic forget &lt;name&gt;</code> deletes one.</p>")
    ppl = people()
    if ppl:
        rows = "".join(f"<tr><td>{esc(p)}</td><td>{profile_sets(p)}</td></tr>" for p in ppl)
        parts.append(f"<table><tr><th>player</th><th>sets</th></tr>{rows}</table>")
    else:
        parts.append("<p class=dim>no profiles yet</p>")
    try:
        import regulars as R
        regs, rost = R.load_regulars(), R.roster()
        z = R.zscores(rost)
        rows = ""
        for name, reg in regs.items():
            top = R.ranked(reg, rost, z)
            stt = R.state(name)
            w = sum(x["won"] for x in stt["sets"])
            l = sum(x["lost"] for x in stt["sets"])
            style = ", ".join(f"{k} {v}" if isinstance(v, str) else f"{k} x{v}" for k, v in reg["style"].items())
            bio = reg.get("bio", {})
            img = REPO / bio.get("portrait", "-")
            pic = (f"<img src='{img.as_uri()}' alt='{esc(name)}' style='width:96px;border-radius:8px;float:left;"
                   f"margin-right:10px'>" if img.is_file() else "")
            rows += (f"<tr><td>{pic}<b>{esc(name)}</b> <span class=dim>({esc(bio.get('pronouns', ''))})</span><br>"
                     f"{esc(bio.get('hook', ''))}<br><span class=dim>{esc(reg['blurb'])}. Tilts: "
                     f"{esc(bio.get('tilt', ''))}</span></td>"
                     f"<td>{esc(rost[top[0][1]]['name'])} / {esc(rost[top[1][1]]['name'])}</td>"
                     f"<td>{len(stt['sets'])} sets, rounds {w}-{l}</td><td class=dim>{esc(style)}</td></tr>")
        parts.append("<h2>Regulars</h2><p class=dim>Synthetic sample players: each is the bot's brain driving P1 with "
                     "a style. Mains are picked from the roster data above.</p><table><tr><th>regular</th>"
                     f"<th>main / second</th><th>record vs the bot</th><th>style</th></tr>{rows}</table>")
    except Exception as e:  # the inspector should still build if the regulars file is missing
        parts.append(f"<p class=dim>regulars unavailable: {esc(e)}</p>")
    parts.append("<h2>Audits</h2><p>The delay audit replays a recorded session and proves the bot's decisions never "
                 "depend on the last 15 frames: <code>lua tools/audit_delay.lua &lt;watcher log&gt;</code>. Tests: "
                 "<code>python -m pytest tests</code>, <code>lua tests/lua/test_perception.lua</code>.</p>")
    page = ("<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Mystic Eyes: under the hood</title><style>"
            ":root{color-scheme:light dark}body{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:24px auto;"
            "padding:0 16px}h1{font-style:italic}h1 b{color:#ff4433}table{border-collapse:collapse;margin:8px 0 16px;"
            "font-variant-numeric:tabular-nums}td,th{padding:3px 10px;border-bottom:1px solid #8884;text-align:left}"
            "summary{cursor:pointer;padding:4px 0;font-weight:600}.dim{opacity:.65;font-weight:400}.b{font-size:12px;"
            "padding:1px 7px;border-radius:9px;margin-left:6px}.graded{background:#2a7;color:#fff}.unverified{"
            "background:#8885}code{font-size:13px}</style></head><body><h1><b>Mystic Eyes</b>: under the hood</h1>"
            + "".join(parts) + "</body></html>")
    out.write_text(page)
    print(f"inspector: {out}")
    if open_it:
        subprocess.Popen(["xdg-open", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["inspect"]:
        inspect()
    elif sys.argv[1:2] == ["forget"] and len(sys.argv) == 3:
        sys.exit(0 if forget(safe_id(sys.argv[2]) or "") else 1)
    else:
        # the pad launcher (stick, pad or keyboard) when there's a screen and pygame; --text for this terminal menu
        use_pad = "--text" not in sys.argv and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
                                                or sys.platform == "win32")
        if use_pad:
            try:
                import launcher
            except ImportError:
                print(f"{DIM}(pygame isn't installed, so here's the text menu){OFF}")
                use_pad = False
        if use_pad:
            launcher.run()
        else:
            try:
                picker()
            except (KeyboardInterrupt, EOFError):
                print()
