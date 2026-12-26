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
    ap.add_argument("cmd", choices=["list", "verify", "record", "watch"])
    ap.add_argument("log", nargs="?")
    ap.add_argument("--round", type=int)
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, help="record only this many seconds of the round")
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
    if a.cmd == "watch":                        # on the real screen; its own wine slot, so it never touches a live game
        when = re.search(r"spar-\d{8}-(\d\d)(\d\d)", log.name)
        cap = f"REPLAY  your set {when.group(1)}:{when.group(2)}, round {n}" if when else f"REPLAY  round {n}"
        env = dict(os.environ, MYSTIC_SCRIPT="games/sfiii3/replay.lua", MYSTIC_RUN_TAG=tag, MYSTIC_WINE_SLOT="89",
                   MYSTIC_REPLAY_STATE=win(st), MYSTIC_REPLAY_LOG=win(rl), MYSTIC_REPLAY_HOLD="30",
                   MYSTIC_REPLAY_TAIL="90", MYSTIC_REPLAY_EXIT="1", MYSTIC_REPLAY_CAPTION=cap, MYSTIC_TURBO="0")
        sp = subprocess.Popen(["3s-spar"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 90 + frames / 60           # wine's start, the round, the tail; past that it's stuck
        while sp.poll() is None and time.time() < end:
            time.sleep(1)
        if sp.poll() is None:                           # a script error leaves the emulator open: close our own
            stop(None, sp)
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
