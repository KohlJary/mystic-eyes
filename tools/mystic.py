"""mystic: pick a game and a mode, or inspect what's under the hood.

usage: python tools/mystic.py              (interactive picker)
       python tools/mystic.py inspect      (build and open the inspector page)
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
        out.append(json.loads(p.read_text()))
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


def launch(pack, mode, env):
    sandbox = str(REPO / pack["sandbox"])
    cmd = ["flatpak", "run"] + [f"--env={k}={v}" for k, v in env.items()] + \
          [f"--command={sandbox}", "com.fightcade.Fightcade", pack["modes"][mode]["sandbox_mode"]]
    print(f"{DIM}launching {pack['title']} ({mode}){OFF}")
    os.execvp(cmd[0], cmd)


def picker():
    print(f"\n{RED}{BOLD}MYSTIC EYES{OFF}  {DIM}a fighting-game AI that sees what you see, a quarter second late{OFF}\n")
    ps = packs()
    rom_dir, sets = find_romset.find()
    opts = []
    for p in ps:
        have = [s for s in p["romsets"] if s in sets]
        note = f"romset found, {len(knowledge_status(p))} characters labbed" if have else "romset not found"
        opts.append((p["id"], p["title"], note))
    opts.append(("inspect", "Inspect", "frame data, profiles, sessions, audits: everything under the hood"))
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
    mode = ask("mode", [(k, m["label"], m["note"]) for k, m in pack["modes"].items()])
    if mode is None:
        return
    env = {}
    if mode == "play":
        chars = pack["characters"]
        print()
        c = ask("bot plays", [(cid, name, pack["graded"].get(cid, "")) for cid, name in
                              sorted(chars.items(), key=lambda kv: kv[1])])
        if c is None:
            return
        env["MYSTIC_SPAR_P2"] = c
        print()
        r = ask("mid-match read", [("1", "On", "it tallies your habits and plays against them"),
                                   ("0", "Off", "fixed habits, no adapting")])
        env["MYSTIC_SPAR_READ"] = r or "0"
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
    else:
        try:
            picker()
        except (KeyboardInterrupt, EOFError):
            print()
