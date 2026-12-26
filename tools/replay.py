"""Replays of real sets: list a spar session's rounds, verify a replay frame by frame, record one to mp4.

Spar saves a savestate at every round start (local/replays/, git-ignored, never shipped) and the watcher logs every
frame of the round, both players' inputs included. games/sfiii3/replay.lua loads the state and feeds those inputs back,
checking life and positions every frame, so a recording is the round exactly as it was played, or says where it
stopped being.

usage:
  python tools/replay.py list   [spar-log]                 rounds with a state and a round log (default: newest set)
  python tools/replay.py verify [spar-log] [--round N]     replay in turbo on a private display; exact or first divergence
  python tools/replay.py watch  [spar-log] [--round N]     on your screen, real time, captioned; closes when the
                                                           round ends (the launcher's "Watch a round")
  python tools/replay.py watch  [spar-log] [--round N] --moments [--headless]
                                                           the same, slowing to quarter speed into each key moment
                                                           (anti-airs, read-driven choices that led to a hit,
                                                           punishes, big hits) and freezing on it with a caption.
                                                           Alt+1 pauses or resumes anywhere, Alt+2 steps one frame
                                                           while paused. --headless: on a private display instead
  python tools/replay.py moments [spar-log] [--round N]    print the key moments the replay would stop on
  python tools/replay.py record [spar-log] [--round N] [--out FILE.mp4] [--seconds S]
                                                           real time, headless, captured with ffmpeg (default
                                                           ~/Videos/mystic-eyes/<set>-m<N>.mp4; never inside the repo)
spar-log: a spar-*.jsonl name or path in games/sfiii3/mystic-watch. Footage and states stay on this machine.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
STATES = REPO / "local" / "replays"
WIN = "Z:" + str(REPO).replace("/", "\\")
MENU = 18           # the emulator window's menu bar, cropped out
HOLD = 900          # frames the replay holds its first frame, so the recorder is rolling before it plays


def spar_log(arg):
    if arg:
        p = pathlib.Path(arg)
        return p if p.exists() else WATCH / p.name
    logs = sorted(WATCH.glob("spar-*.jsonl"), key=lambda p: p.stat().st_mtime)
    with_states = [p for p in logs if '"replay_state"' in p.read_text(errors="ignore")]
    if not with_states:
        sys.exit("no spar log with replay states yet (states are saved for sets played after this feature landed)")
    return with_states[-1]


def first_t(p):
    with open(p) as f:
        f.readline()
        m = re.match(r'\{"t":(\d+)', f.readline() or "")
    return int(m.group(1)) if m else None


def rounds(log):
    """[(n, frame, state path, round log path or None)]"""
    out = []
    logs = sorted(WATCH.glob("2*.jsonl"))
    for line in log.read_text(errors="ignore").splitlines():
        if '"replay_state"' not in line:
            continue
        r = json.loads(line)
        if not r.get("ok"):
            continue
        n = int(re.search(r"-m(\d+)\.fs$", r["replay_state"]).group(1))
        match = next((p for p in logs if p.name >= log.name[5:20] and first_t(p) == r["t"]), None)
        out.append((n, r["t"], STATES / r["replay_state"], match))
    return out


# ---- key moments: what the replay slows down for and explains ----------------------------------------------------
NAME = {"crmk": "cr.MK", "crmk_fb": "cr.MK > fireball", "stmk": "st.MK", "crmp": "cr.MP", "clmp": "cl.MP",
        "sweep": "sweep", "chain_low": "a low chain", "throw": "a throw", "grab": "a command grab",
        "shoryu": "Dragon Punch", "bait_dp": "a bait, then DP", "crhp": "cr.HP", "guard": "to block",
        "block_low": "to block low", "block_high": "to block high", "walk_in": "to walk in", "walk_out": "to back off",
        "dash_in": "to dash in", "hadoken": "a fireball", "jump_in": "a jump-in", "neutral_jmk": "neutral j.MK",
        "wait": "to wait"}
EXPECT = {"attack": "you to attack", "throw": "a throw", "jump": "a jump", "nothing": "you to wait",
          "back": "you to back off"}
DID = {"attack": "attacked", "throw": "went for a throw", "jump": "jumped", "nothing": "waited", "back": "backed off"}
PRIORITY = {"choice": 0, "antiair": 1, "punish": 2, "big": 3}
PASSIVE = {"guard", "block_low", "block_high", "walk_out", "walk_in", "wait"}
BONUS = {"antiair": 20, "punish": 15, "choice": 10, "big": 0}    # ranking: damage plus how much the kind teaches
MAX_MOMENTS = 6     # per round: each one costs about 5 s of watching
GAP = 90            # frames: two moments closer than this are one moment (the more telling one is kept)
SLOW = 45           # frames before a moment the replay drops to quarter speed (keep in step with replay.lua)
FREEZE = 150        # frames (2.5 s) it holds on the moment
BIG = 30            # life (of 160) one exchange takes to count as a big hit


def profile_names(chara):
    """the bot's character's own move names for its options, from the lab's profile (as the overlay names them)."""
    f = REPO / "knowledge" / "sfiii3" / "profiles.lua"
    try:
        line = next(l for l in f.read_text().splitlines() if re.match(rf"\s*\[{int(chara)}\] = ", l))
    except (StopIteration, OSError, ValueError, TypeError):
        return dict(NAME)
    def field(k):
        m = re.search(rf"\b{k} = \{{ name = \"([^\"]+)\"", line) or re.search(rf"\b{k} = \"([^\"]+)\"", line)
        return m.group(1) if m else None
    n = dict(NAME)
    poke, aa, sweep, fb, dp, grab = (field(k) for k in ("poke", "aa", "sweep", "fireball", "dp", "grab"))
    if poke:
        n["crmk"] = poke
        n["crmk_fb"] = f"{poke} > {fb}" if fb else poke
    if sweep:
        n["sweep"] = sweep
    if aa:
        n["crhp"] = aa
    if fb:
        n["hadoken"] = f"a fireball ({fb})"
    if dp or aa:
        n["shoryu"] = f"Dragon Punch ({dp})" if dp else aa
        n["bait_dp"] = f"a bait, then {dp or aa}"
    if grab:
        n["grab"] = f"a command grab ({grab})"
    return n


def round_life(rl):
    """{frame: (p1 life, p2 life)} from the watcher's round log."""
    out = {}
    for line in open(rl, errors="ignore"):
        m = re.match(r'\{"t":(\d+).*?"p1":\{[^}]*?"life":(\d+).*?"p2":\{[^}]*?"life":(\d+)', line)
        if m:
            out[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    return out


def damage(life, side, t):
    """life one exchange took from side (0 = you, 1 = the bot) starting at frame t: drops until 40 frames go by
    without one (or a refill)."""
    frames = sorted(f for f in life if f >= t - 2)
    total, last_drop, prev = 0, t, None
    for f in frames:
        v = life[f][side]
        if prev is not None:
            if v < prev:
                total, last_drop = total + prev - v, f
            elif v > prev or f - last_drop > 40:
                break
        prev = v
    return total


def moments(log, n, t0, rl):
    """the key moments of round n (frames t0..end of the round log): [(frame, kind, headline, result)]."""
    life = round_life(rl)
    t1 = max(life) if life else t0
    ev, dec, seen, reads = [], [], [], []
    chara = None
    for line in log.read_text(errors="ignore").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t = r.get("t", -1)
        e = r.get("event", "")
        m = re.match(r"match_start_p2_chara_(\d+)", e)
        if m and t <= t0 + 5:
            chara = int(m.group(1))
        if not (t0 <= t <= t1 + 60):
            if "read" in r and t < t0:
                reads = [(t, r["read"])]
            continue
        if e:
            ev.append((t, e))
        elif "decision" in r:
            dec.append((t, r["decision"]))
        elif "seen_move" in r:
            seen.append((r["seen_move"]["seen_frame"], r["seen_move"]["sit"], r["seen_move"]["move"]))
        elif "read" in r:
            reads.append((t, r["read"]))
        elif "label" in r:
            ev.append((t, "label:" + r["label"]["kind"] + ":" + r["label"]["resp"]))
    names = profile_names(chara) if chara else dict(NAME)
    nm = lambda k: names.get(k, k.replace("_", " "))
    hits = [(t, e) for t, e in ev if e in ("p1_hit", "p2_hit", "p2_antiair")]
    def hit_after(t, within):
        return next(((h, e) for h, e in hits if t < h <= t + within), None)
    def routine_at(t):
        r = next((d for f, d in reversed(dec) if f <= t), None)
        return r["routine"] if r else None
    def dmg_txt(e, h):
        d = damage(life, 0 if e != "p1_hit" else 1, h)
        return f" ({d} damage)" if d else (" (the knockout)" if h >= t1 - 3 else "")
    out = []
    for t, e in ev:
        m = re.match(r"choice_(after_block|wakeup):(\w+?)_read_(\w+)", e)
        if m:                                                     # a read-driven choice that led to a hit either way
            kind, opt, arm = m.groups()
            hit = hit_after(t, 75)
            if not hit:
                continue
            h, he = hit
            sit = "after_block" if kind == "after_block" else "wakeup"
            mv = next((mv for f, s, mv in seen if s == sit and t - 20 <= f <= h and mv != "?"), None)
            resp = next((e2.split(":")[2] for t2, e2 in ev if e2.startswith(f"label:{kind}:") and t <= t2 <= t + 150), None)
            you = f"pressed {mv}" if mv else (DID.get(resp) if resp else None)
            if kind == "after_block":
                head = "Your string got blocked" + (f", then you {you}." if you else ".")
            else:
                head = "You got up" + (f" and {you}." if you else ".")
            rd = next((r[kind] for f, r in reversed(reads) if f <= t), None)
            if arm in ("on", "measured", "adaptive", "typed", "plan") and rd and max(rd.values()) > 0:
                top = max(rd, key=rd.get)
                why = (f"It read that and chose {nm(opt)}" if resp == top and you else
                       f"It expected {EXPECT.get(top, top)} and chose {nm(opt)}")
            else:
                why = f"It went with its habit: {nm(opt)}"
            dmg = damage(life, 0 if he != "p1_hit" else 1, h)
            if opt in PASSIVE:
                r = routine_at(h)
                if he == "p1_hit" or not r or r in PASSIVE:
                    continue                                  # it waited and nothing came of it: not a moment
                res = f"then punished with {nm(r)}"
                why += ","
            else:
                res = "it hit you" if he != "p1_hit" else "you hit it first"
            if dmg < 8 and opt not in ("shoryu", "bait_dp"):
                continue                                      # a chip-sized exchange isn't a key moment
            out.append((h, "choice", head, f"{why}{' ' if why.endswith(',') else ': '}{res}{f' ({dmg} damage)' if dmg else ''}.", dmg))
            continue
        m = re.match(r"jump_anti_aired_d(\d+)_bot_(\w+?)_air", e)
        if m or e == "p2_antiair":
            r = routine_at(t)
            what = nm(r) if r and r not in ("guard", "walk_in", "walk_out", "block_low", "block_high", "wait") else None
            if any(abs(f - t) < 5 for f, k, *_ in out if k == "antiair"):
                continue
            out.append((t, "antiair", "You jumped in.",
                        f"It anti-aired you{' with ' + what if what else ''}{dmg_txt('p2_hit', t)}.",
                        damage(life, 0, t)))
            continue
        if e == "p2_hit":
            d = next((d for f, d in reversed(dec) if t - 40 <= f <= t), None)
            blocked = any(t - 40 <= f < t for f, e2 in ev if e2 == "p2_block")
            whiffed = d and d.get("why", "").startswith("you whiffed")
            if whiffed or (blocked and d and d["routine"] not in ("guard", "block_low", "block_high")):
                mv = next((mv for f, s, mv in reversed(seen) if f <= t and mv != "?"), None)
                you = mv or "attack"
                head = f"You whiffed {you}." if whiffed else f"It blocked your {you}."
                out.append((t, "punish", head, f"Then it punished: {nm(d['routine'])}{dmg_txt('p2_hit', t)}.",
                            damage(life, 0, t)))
                continue
        if e in ("p1_hit", "p2_hit"):
            d = damage(life, 1 if e == "p1_hit" else 0, t)
            if d >= BIG:
                if e == "p1_hit":
                    mv = next((mv for f, s, mv in reversed(seen) if t - 40 <= f <= t and mv != "?"), None)
                    out.append((t, "big", "Big hit.", f"You took {d} off it{' with ' + mv if mv else ''}.", d))
                else:
                    r = routine_at(t)
                    out.append((t, "big", "Big hit.", f"It took {d} off you{' with ' + nm(r) if r else ''}.", d))
    out.sort()
    kept = []
    for m in out:                                   # one moment per exchange: the more telling one
        clash = [k for k in kept if abs(k[0] - m[0]) < GAP]
        if not clash:
            kept.append(m)
        elif PRIORITY[m[1]] < PRIORITY[clash[0][1]]:
            kept[kept.index(clash[0])] = m
    kept = [m for m in kept if t0 + 50 < m[0] <= t1]
    best = sorted(kept, key=lambda m: -(m[4] + BONUS[m[1]]))[:MAX_MOMENTS]   # the most telling few, in order
    return [m[:4] for m in sorted(best)]


def write_moments(ms, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{t}\t{h}\t{r}\n".replace("\t\t", "\t \t") for t, k, h, r in ms))


def win(p):
    return WIN + "\\" + str(pathlib.Path(p).resolve().relative_to(REPO)).replace("/", "\\")


def _held(n):
    """is display :n in use? A lock left by a server that died doesn't count (Xvfb clears those itself)."""
    lock = f"/tmp/.X{n}-lock"
    if not os.path.exists(lock):
        return os.path.exists(f"/tmp/.X11-unix/X{n}")
    try:
        os.kill(int(open(lock).read().strip() or 0), 0)
        return True
    except (ValueError, ProcessLookupError):
        return False
    except PermissionError:
        return True


def free_display():
    for n in range(90, 121):
        if not _held(n):
            return n
    sys.exit("no free display")


def launch(state, rlog, tag, turbo, hold):
    """start Xvfb and the replay on a private display and wine slot; returns (display, xvfb, sandbox proc)."""
    n = free_display()
    xvfb = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    time.sleep(2)
    if xvfb.poll() is not None:
        sys.exit(f"Xvfb failed on :{n}")
    env = dict(os.environ, DISPLAY=f":{n}", MYSTIC_SCRIPT="games/sfiii3/replay.lua", MYSTIC_RUN_TAG=tag,
               MYSTIC_WINE_SLOT=str(n), MYSTIC_REPLAY_STATE=win(state), MYSTIC_REPLAY_LOG=win(rlog),
               MYSTIC_REPLAY_HOLD=str(hold), MYSTIC_TURBO="1" if turbo else "0")
    sp = subprocess.Popen(["3s-spar"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return n, xvfb, sp


def stop(xvfb, sp):
    """stop only this run's emulator (its own process tree) and display."""
    tree = subprocess.run(["pstree", "-p", str(sp.pid)], capture_output=True, text=True).stdout
    for pid in re.findall(r"fcadefbneo\.exe\((\d+)\)", tree):
        try:
            os.kill(int(pid), 15)
        except OSError:
            pass
    time.sleep(3)
    if xvfb:
        xvfb.terminate()


def result(tag, wait):
    f = WATCH / f"replay-{tag}.txt"
    end = time.time() + wait
    while time.time() < end:
        if f.exists() and f.stat().st_size:
            return f.read_text().strip()
        time.sleep(1)
    return "no result (the replay didn't finish in time)"


def pick(log, n):
    rs = rounds(log)
    if not rs:
        sys.exit(f"{log.name}: no rounds with replay states")
    r = next((r for r in rs if r[0] == n), None) if n else rs[0]
    if not r:
        sys.exit(f"{log.name}: no round {n}")
    if not r[3]:
        sys.exit(f"round {r[0]}: no watcher log starting at frame {r[1]} (was the watcher on?)")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "verify", "record", "watch", "moments"])
    ap.add_argument("log", nargs="?")
    ap.add_argument("--round", type=int)
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, help="record only this many seconds of the round")
    ap.add_argument("--moments", action="store_true", help="watch: slow down and freeze on the key moments")
    ap.add_argument("--headless", action="store_true", help="watch: on a private display (for testing)")
    a = ap.parse_args()
    log = spar_log(a.log)
    if a.cmd == "list":
        for n, t, st, rl in rounds(log):
            frames = sum(1 for _ in open(rl)) - 1 if rl else 0
            print(f"round {n}: frame {t}, {frames / 60:.0f} s, state {'ok' if st.exists() else 'missing'}, "
                  f"log {rl.name if rl else 'missing'}")
        return
    n, t, st, rl = pick(log, a.round)
    frames = sum(1 for _ in open(rl)) - 1
    tag = f"rp-{log.stem[5:]}-m{n}"
    (WATCH / f"replay-{tag}.txt").unlink(missing_ok=True)
    if a.cmd == "moments":
        for t, k, h, r in moments(log, n, t, rl):
            print(f"t={t} {k:8s} {h} {r}")
        return
    if a.cmd == "watch":                        # on the real screen; its own wine slot, so it never touches a live game
        when = re.search(r"spar-\d{8}-(\d\d)(\d\d)", log.name)
        cap = f"REPLAY  your set {when.group(1)}:{when.group(2)}, round {n}" if when else f"REPLAY  round {n}"
        env = dict(os.environ, MYSTIC_SCRIPT="games/sfiii3/replay.lua", MYSTIC_RUN_TAG=tag, MYSTIC_WINE_SLOT="89",
                   MYSTIC_REPLAY_STATE=win(st), MYSTIC_REPLAY_LOG=win(rl), MYSTIC_REPLAY_HOLD="30",
                   MYSTIC_REPLAY_TAIL="90", MYSTIC_REPLAY_EXIT="1", MYSTIC_REPLAY_CAPTION=cap, MYSTIC_TURBO="0")
        extra = 0
        mlog = WATCH / f"replay-{tag}-moments.log"
        mlog.unlink(missing_ok=True)
        scratch = STATES / f"replay-{tag}-step.fs"
        if a.moments:
            ms = moments(log, n, t, rl)
            mf = STATES / f"replay-{tag}-moments.txt"
            write_moments(ms, mf)
            env.update(MYSTIC_REPLAY_MOMENTS=win(mf), MYSTIC_REPLAY_SCRATCH=win(scratch))
            extra = len(ms) * (SLOW * 4 / 60 + FREEZE / 60 + 2)
            print(f"{len(ms)} key moments:")
            for mt, k, h, r in ms:
                print(f"  t={mt} {k}: {h} {r}")
        xvfb = None
        if a.headless:                          # a private display and wine slot, never anyone's screen
            d = free_display()
            xvfb = subprocess.Popen(["Xvfb", f":{d}", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            time.sleep(2)
            if xvfb.poll() is not None:
                sys.exit(f"Xvfb failed on :{d}")
            env.update(DISPLAY=f":{d}", MYSTIC_WINE_SLOT=str(d))
            print(f"headless on :{d}")
        sp = subprocess.Popen(["3s-spar"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 90 + frames / 60 + extra    # wine's start, the round, the tail; past that it's stuck
        while sp.poll() is None and time.time() < end:
            time.sleep(1)
        if sp.poll() is None:                           # a script error leaves the emulator open: close our own
            stop(xvfb, sp)
        elif xvfb:
            xvfb.terminate()
        scratch.unlink(missing_ok=True)
        (STATES / f"replay-{tag}-moments.txt").unlink(missing_ok=True)
        if a.moments and mlog.exists():
            print(mlog.read_text().rstrip())
        print(result(tag, 2))
        return
    if a.cmd == "verify":
        d, xvfb, sp = launch(st, rl, tag, True, 0)
        print(result(tag, 30 + frames / 300))
        stop(xvfb, sp)
        return
    out = pathlib.Path(a.out or pathlib.Path.home() / "Videos" / "mystic-eyes" / f"{log.stem}-m{n}.mp4").expanduser()
    if REPO in out.resolve().parents:
        sys.exit("footage stays out of the repo: pick a path outside it")
    out.parent.mkdir(parents=True, exist_ok=True)
    d, xvfb, sp = launch(st, rl, tag, False, HOLD)
    dpy = {"DISPLAY": f":{d}"}
    try:
        g = None
        for _ in range(90):
            g = subprocess.run(["xdotool", "search", "--name", "Fightcade FBNeo"], env=dict(os.environ, **dpy),
                               capture_output=True, text=True).stdout.split()
            if g:
                break
            time.sleep(1)
        if not g:
            sys.exit("the game window never appeared")
        time.sleep(4)
        for name in ("Console", "Lua Script"):
            for w in subprocess.run(["xdotool", "search", "--name", name], env=dict(os.environ, **dpy),
                                    capture_output=True, text=True).stdout.split():
                subprocess.run(["xdotool", "windowmove", w, "2000", "2000"], env=dict(os.environ, **dpy))
        subprocess.run(["xdotool", "windowmove", g[0], "0", "0"], env=dict(os.environ, **dpy))
        time.sleep(1)
        geo = subprocess.run(["xdotool", "getwindowgeometry", "--shell", g[0]], env=dict(os.environ, **dpy),
                             capture_output=True, text=True).stdout
        w = int(re.search(r"WIDTH=(\d+)", geo).group(1)) // 2 * 2
        h = (int(re.search(r"HEIGHT=(\d+)", geo).group(1)) - MENU) // 2 * 2      # without the emulator's menu bar
        want = min(frames / 60 + 1, a.seconds or 1e9)       # seconds of play to keep
        secs = HOLD / 60 + want + 20                            # margin: wine's start time varies run to run
        raw = out.with_suffix(".raw.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                        "-framerate", "60", "-video_size", f"{w}x{h}", "-i", f":{d}+0,{MENU}", "-t", f"{secs:.1f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(raw)])
        # the replay holds its first frame while the recorder starts: cut that still opening (keep half a second)
        fd = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(raw), "-vf", "freezedetect=n=0.0005:d=1", "-an",
                             "-f", "null", "-"], capture_output=True, text=True).stderr
        # the hold is the longest still stretch (small flickers split it into pieces): cut where it ends
        segs = [(float(d), float(e)) for d, e in re.findall(r"freeze_duration: ([\d.]+).*?freeze_end: ([\d.]+)", fd, re.S)]
        longest = max(segs, default=None)
        start = max(0.0, longest[1] - 0.5) if longest and longest[0] >= 2 else 0.0
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", str(raw),
                        "-t", f"{want + 0.5:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out)])
        raw.unlink(missing_ok=True)
        capped = a.seconds and a.seconds < frames / 60
        print(f"recorded {out} ({w}x{h}, opening still cut at {start:.1f} s); verifier: " +
              ("not run to the end (recording capped by --seconds)" if capped else result(tag, 10)))
    finally:
        stop(xvfb, sp)


if __name__ == "__main__":
    main()
