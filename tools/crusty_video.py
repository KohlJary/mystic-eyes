"""The lab's combo video: a 2007 combo exhibition cut automatically from verified lab results.

    python tools/crusty_video.py record <chara ids...> [--top 2]   record each character's exhibition, headless
    python tools/crusty_video.py cut [--out NAME]                  cut the newest recordings into the video
    python tools/crusty_video.py cut-fast <game> --title "WRONG NAME"  cut a fast-lab reel (tools/fastlab/reel.py)

record: for each character, the bot plays one quick round, then the lab's exhibition (MYSTIC_LAB_EXHIBIT) measures
every combo knowledge/sfiii3/combos.lua verified for that character and plays the nastiest at normal speed, three
times each, on a private Xvfb display that ffmpeg records. Nothing appears on the real screen and no game audio is
recorded. The frame-number strip in each frame says which showing it belongs to (each savestate load sends the
counter back), and the lab's exhibit-*.json says which combo each showing was.
cut: spinning logo, title card, an unnecessarily long intro per character, each combo three ways (normal, slow-mo,
normal again), Movie Maker transitions, Comic Sans, original General MIDI power metal (tools/crusty_music.py), and
credits with the real lab numbers. Then crushed to 320x240, 15 fps, blocky MPEG-4 and 22 kHz mono.

Footage stays out of the repo: everything is written to ~/Videos/mystic-eyes/crusty.
"""
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCH = REPO / "games" / "sfiii3" / "mystic-watch"
OUT = pathlib.Path.home() / "Videos" / "mystic-eyes" / "crusty"
FONT = "/usr/share/fonts/TTF/comicbd.ttf"
SF2 = "/usr/share/soundfonts/FluidR3_GM.sf2"
W, H, FPS = 320, 240, 15
SRC_FPS = 60
GAME_Y, GAME_H = 32, 656            # the recorded window's game area (as tools/reel.py): below the menu bar and strip
sys.path.insert(0, str(REPO / "tools"))


def names():
    out = {}
    for line in (REPO / "knowledge" / "sfiii3" / "profiles.lua").read_text().splitlines():
        m = re.match(r"\s*\[(\d+)\] = .*--\s*([A-Za-z\-\. ]+?)\s*\(", line)
        if m:
            out[int(m.group(1))] = m.group(2)
    return out


def combos_for(chara):
    line = next((l for l in (REPO / "knowledge" / "sfiii3" / "combos.lua").read_text().splitlines()
                 if l.strip().startswith(f"[{chara}] = ")), "")
    return re.findall(r'a = "([^"]+)", b = "([^"]+)", k = (\d+)', line)


# ---- record ----------------------------------------------------------------------------------------------------
def free_display():
    for n in range(90, 121):
        if not os.path.exists(f"/tmp/.X11-unix/X{n}") and not os.path.exists(f"/tmp/.X{n}-lock"):
            return f":{n}"
    raise SystemExit("no free display")


def xdo(dpy, *args):
    return subprocess.run(["xdotool", *args], env={**os.environ, "DISPLAY": dpy}, capture_output=True, text=True).stdout


def record_one(chara, top):
    cs = combos_for(chara)
    if not cs:
        print(f"{chara}: no verified combos; skipped")
        return
    tag = f"cv{chara}"
    done = WATCH / f"lab-progress-{tag}.txt"
    done.unlink(missing_ok=True)
    before = set(glob.glob(str(WATCH / f"exhibit-{chara}-*-{tag}.json")))
    dpy = free_display()
    xv = subprocess.Popen(["Xvfb", dpy, "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    if xv.poll() is not None:
        raise SystemExit(f"Xvfb on {dpy} failed; not recording on someone else's display")
    before_fp = set(subprocess.run(["flatpak", "ps", "--columns=instance"], capture_output=True, text=True).stdout.split())
    env = {**os.environ, "DISPLAY": dpy, "MYSTIC_RUN_TAG": tag, "MYSTIC_WINE_SLOT": dpy[1:], "MYSTIC_TURBO": "1", "MYSTIC_SPAR_THEN_LAB": "1",
           "MYSTIC_P1_CHARA": str(chara), "MYSTIC_SPAR_SELFTEST": "1", "MYSTIC_SPAR_ROUNDS": "1",
           "MYSTIC_OVERLAY": "off", "MYSTIC_LAB_EXHIBIT": ";".join(f"{a}>{b}@{k}" for a, b, k in cs),
           "MYSTIC_LAB_EXHIBIT_TOP": str(top)}
    sp = subprocess.Popen(["3s-spar"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    take = OUT / "takes" / f"take-{chara}.mp4"
    take.parent.mkdir(parents=True, exist_ok=True)
    ff = None
    try:
        g = ""
        for _ in range(90):
            g = xdo(dpy, "search", "--name", "Fightcade FBNeo").split()
            if g:
                break
            time.sleep(1)
        if not g:
            raise RuntimeError("no game window")
        g = g[0]
        time.sleep(12)
        for nm in ("Console", "Lua Script"):
            for w in xdo(dpy, "search", "--name", nm).split():
                xdo(dpy, "windowmove", w, "2000", "2000")
        xdo(dpy, "windowmove", g, "0", "0")
        time.sleep(1)
        geo = dict(l.split("=") for l in xdo(dpy, "getwindowgeometry", "--shell", g).split())
        ww, wh = int(geo["WIDTH"]) // 2 * 2, int(geo["HEIGHT"]) // 2 * 2
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                               "-framerate", str(SRC_FPS), "-video_size", f"{ww}x{wh}", "-i", f"{dpy}+0,0",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(take)],
                              stdin=subprocess.PIPE)
        t0 = time.time()
        while time.time() - t0 < 900:
            last = done.read_text(errors="replace").strip().splitlines()[-1:] if done.exists() else []
            if last == ["done"]:
                break
            time.sleep(2)
        time.sleep(2)
    finally:
        if ff:
            try:
                ff.communicate(b"q", timeout=20)
            except subprocess.TimeoutExpired:
                ff.kill()
        tree = subprocess.run(["pstree", "-p", str(sp.pid)], capture_output=True, text=True).stdout
        for pid in re.findall(r"fcadefbneo\.exe\((\d+)\)", tree):
            subprocess.run(["kill", pid])
        time.sleep(3)
        sp.terminate()
        xv.terminate()
        # flatpak instances this run started (tagged with its run tag), as scripts/headless.sh does
        for row in subprocess.run(["flatpak", "ps", "--columns=instance,child-pid"], capture_output=True, text=True).stdout.splitlines():
            parts = row.split()
            if len(parts) < 2 or parts[0] in before_fp:
                continue
            try:
                envs = open(f"/proc/{parts[1]}/environ", "rb").read().split(b"\0")
            except OSError:
                continue
            if f"MYSTIC_RUN_TAG={tag}".encode() in envs:
                subprocess.run(["flatpak", "kill", parts[0]])
    new = sorted(set(glob.glob(str(WATCH / f"exhibit-{chara}-*-{tag}.json"))) - before)
    if not new:
        print(f"{chara}: the exhibition didn't finish; no exhibit file")
        return
    shutil.copy(new[-1], OUT / "takes" / f"exhibit-{chara}.json")
    print(f"{chara}: recorded {take.name}, {len(json.load(open(new[-1]))['shown'])} showings")


# ---- cut -------------------------------------------------------------------------------------------------------
def index_map(take):
    """video frame -> showing index from the strip's second row (game rows 4-7); 0 when none is drawn."""
    w, h = 160, 32
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(take), "-vf", f"crop={w}:{h}:0:18", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
    out = []
    for k in range(len(raw) // (w * h)):
        f = raw[k * w * h:(k + 1) * w * h]
        v = 0
        for i in range(8):
            if f[18 * w + int((i * 4 + 2) * 896 / 384)] > 128:
                v |= 1 << i
        out.append(v)
    return out


def showings(take, n=None):
    """[(start, end)] video frame ranges, one per showing. Newer takes name each showing in the strip's second row;
    older ones are split where the frame counter jumps back."""
    from reel import frame_map
    if n:
        ix = index_map(take)
        found = []
        for k in range(1, n + 1):
            frames = [i for i, v in enumerate(ix) if v == k]
            if len(frames) < 60:
                break
            found.append((frames[0], frames[-1] + 1))
        if len(found) == n:
            return found
    fm = frame_map(str(take))
    segs, start = [], None
    for i in range(1, len(fm)):
        steady = 0 <= (fm[i] - fm[i - 1]) <= 5          # a loaded machine drops capture frames
        if steady and start is None:
            start = i - 1
        elif not steady and start is not None:
            if i - start >= 100:
                segs.append((start, i))
            start = None
    if start is not None and len(fm) - start >= 100:
        segs.append((start, len(fm)))
    # every showing starts from the close state, so from the same counter value; the lab's last reload does too, but
    # it comes after them, so the first ones that start there are the showings
    from collections import Counter
    starts = Counter(fm[a] for a, _ in segs)
    s0 = starts.most_common(1)[0][0] if starts else None
    return [(a, b) for a, b in segs if abs(fm[a] - s0) <= 2]


def ff(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def txt(path, s):
    path.write_text(s)
    return str(path).replace(":", r"\:")


def card(out, secs, lines, bg="0x10004a", bg2="0xc0007a", spin=False, scroll=False):
    """a Comic Sans card over a gradient. lines: (text, size, color, y). spin: the whole card rotates."""
    work = out.parent
    dt = []
    for i, (s, size, col, y) in enumerate(lines):
        tf = txt(work / f"{out.stem}-{i}.txt", s)
        yy = f"{y}+{H}-t*{H * 1.6 / secs}" if scroll else str(y)
        dt.append(f"drawtext=fontfile={FONT}:textfile='{tf}':fontsize={size}:fontcolor={col}:borderw=2:bordercolor=black"
                  f":shadowx=3:shadowy=3:x=(w-text_w)/2:y={yy}")
    vf = ",".join(dt)
    if spin:
        vf += f",rotate=a=2*PI*t/{secs / 2}:fillcolor=black"
    ff("-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0={bg}:c1={bg2}:speed=0.03:d={secs}:r={FPS}",
       "-vf", vf + ",format=yuv420p", "-c:v", "libx264", "-crf", "20", str(out))


def clip(out, take, seg, caption, sub, slow=False):
    s, e = seg
    work = out.parent
    cap = txt(work / f"{out.stem}-c.txt", caption)
    sb = txt(work / f"{out.stem}-s.txt", sub)
    speed = "setpts=2.5*PTS," if slow else ""
    vf = (f"crop=iw:{GAME_H}:0:{GAME_Y},scale={W}:{H},{speed}fps={FPS},"
          f"drawtext=fontfile={FONT}:textfile='{cap}':fontsize=20:fontcolor=yellow:borderw=2:bordercolor=black"
          f":x=(w-text_w)/2:y=h-48,"
          f"drawtext=fontfile={FONT}:textfile='{sb}':fontsize=13:fontcolor=0x00ffff:borderw=2:bordercolor=black"
          f":x=(w-text_w)/2:y=h-24,format=yuv420p")
    ff("-ss", f"{s / SRC_FPS:.3f}", "-t", f"{(e - s) / SRC_FPS:.3f}", "-i", str(take), "-vf", vf, "-an",
       "-c:v", "libx264", "-crf", "20", str(out))


def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


TRANSITIONS = ["circleopen", "pixelize", "radial", "dissolve", "wiperight", "hblur", "squeezeh", "diagtl", "fadewhite",
               "circlecrop", "slideup", "zoomin"]
HYPE = ["OWNED!!!", "~*~ SICK ~*~", "BOOYAH", "UNBLOCKABLE??", "TOTALLY LEGIT", "GG NO RE", "1337 LINK"]


def lab_numbers():
    hours = 0.0
    for f in glob.glob(str(WATCH / "lab-progress-*.txt")):
        st = os.stat(f)
        born = getattr(st, "st_birthtime", None)
        if born is None:
            out = subprocess.run(["stat", "-c", "%W", f], capture_output=True, text=True).stdout.strip()
            born = int(out) if out.isdigit() and int(out) > 0 else st.st_mtime
        hours += max(0, st.st_mtime - born) / 3600
    moves = sum(len(c) for c in json.load(open(REPO / "knowledge" / "sfiii3" / "moves-anim.json"))["characters"].values())
    combos = sum(len(re.findall(r"\{ a = ", l)) for l in (REPO / "knowledge" / "sfiii3" / "combos.lua").read_text().splitlines())
    pun = (REPO / "knowledge" / "sfiii3" / "punish.lua").read_text().count(" = { y = ")
    runs = len(glob.glob(str(WATCH / "lab-*.json")))
    return hours, moves, combos, pun, runs


def cut(name="mystic-eyes-combo-exhibition"):
    work = OUT / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    nm = names()
    pieces, intros = [], []                            # intros: (piece index, chara) for the entrance themes
    card(work / "00-logo.mp4", 4, [("MYSTIC EYES", 40, "white", 80), ("PRODUCTIONS", 28, "0xffd700", 130)],
         bg="0x000000", bg2="0x2a0060", spin=True)
    card(work / "01-title.mp4", 5, [("KARNOV'S REVENGE", 30, "0xff3030", 50), ("COMBO EXHIBITION", 28, "white", 95),
                                    ("~ every combo found by a bot ~", 14, "0x00ffff", 150),
                                    ("~ verified in the lab ~", 14, "0x00ffff", 172)])
    pieces += [work / "00-logo.mp4", work / "01-title.mp4"]
    takes = sorted(glob.glob(str(OUT / "takes" / "take-*.mp4")), key=lambda p: int(re.search(r"take-(\d+)", p).group(1)))
    for n, take in enumerate(takes):
        chara = int(re.search(r"take-(\d+)", take).group(1))
        ex = OUT / "takes" / f"exhibit-{chara}.json"
        if not ex.exists():
            continue
        shown = json.load(open(ex))["shown"]
        segs = showings(take, len(shown))
        segs = segs[:len(shown)]
        if len(segs) < len(shown):
            print(f"{chara}: found {len(segs)} showings in the take, expected {len(shown)}; skipped")
            continue
        who = nm.get(chara, f"#{chara}").upper()
        ncombo = len(combos_for(chara))
        best = max(s["dmg"] for s in shown)
        card(work / f"{n:02d}-intro.mp4", 7,
             [("~*~ NOW ENTERING ~*~", 16, "0x00ffff", 20), (who, 44, "0xffd700", 50),
              (f"COMBOS VERIFIED: {ncombo}", 16, "white", 120), (f"NASTIEST: {best} DMG", 16, "white", 145),
              ("SKILL LEVEL: BOT", 16, "white", 170), ("prepare 2 b amazed", 14, "0xff80ff", 205)],
             bg="0x300000", bg2="0x0030a0")
        intros.append((len(pieces), chara))
        pieces.append(work / f"{n:02d}-intro.mp4")
        for i, (s, seg) in enumerate(zip(shown, segs)):
            if s["rep"] == 3:
                continue                               # two showings each: normal, then the slow-mo replay
            cap = f"{s['a']} > {s['b']}" if s["b"].startswith(("st.", "cr.")) else f"{s['a']} xx {s['b']}"   # xx: a cancel
            sub = f"{s['dmg']} DMG" if s["rep"] == 1 else "SLOW-MO! " + HYPE[(n + i) % len(HYPE)]
            p = work / f"{n:02d}-clip{i:02d}.mp4"
            clip(p, take, seg, cap, sub, slow=s["rep"] == 2)
            pieces.append(p)
    hours, moves, combos, pun, runs = lab_numbers()
    card(work / "99-credits.mp4", 14,
         [("CREDITS", 30, "0xffd700", 0), ("combos found + performed by", 14, "white", 50), ("THE MYSTIC EYES BOT", 18, "0x00ffff", 70),
          ("(no humans on the sticks)", 12, "white", 95),
          (f"LAB HOURS: {hours:.1f}", 16, "white", 130), (f"LAB RUNS: {runs}", 16, "white", 155),
          (f"MOVES MEASURED: {moves}", 16, "white", 180), (f"COMBOS VERIFIED: {combos}", 16, "white", 205),
          (f"PUNISHES FOUND: {pun}", 16, "white", 230),
          ("MUSIC: LAB TAPES", 16, "0xff80ff", 270), ("(original General MIDI power metal)", 12, "white", 292),
          ("THANKS 2 KOHL", 18, "0xffd700", 330), ("no ROMs were harmed in the making", 12, "white", 360),
          ("MYSTIC EYES PRODUCTIONS 2007", 14, "0x00ffff", 390)],
         bg="0x000000", bg2="0x200040", scroll=True)
    pieces.append(work / "99-credits.mp4")
    # join with transitions, every one different
    durs = [duration(p) for p in pieces]
    T = 0.6
    inputs, fc, last, off = [], [], "[0:v]", 0.0
    for p in pieces:
        inputs += ["-i", str(p)]
    for i in range(1, len(pieces)):
        off += durs[i - 1] - T
        lab = f"[v{i}]"
        fc.append(f"{last}[{i}:v]xfade=transition={TRANSITIONS[(i - 1) % len(TRANSITIONS)]}:duration={T}:offset={off:.3f}{lab}")
        last = lab
    total = off + durs[-1]
    joined = work / "joined.mp4"
    ff(*inputs, "-filter_complex", ";".join(fc), "-map", last, "-c:v", "libx264", "-crf", "18", str(joined))
    # the music, long enough, faded out
    bars = int(total * 176 / 240) + 4
    mid, wav = work / "theme.mid", work / "theme.wav"
    subprocess.run([sys.executable, str(REPO / "tools" / "crusty_music.py"), str(mid), "--bars", str(bars)], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(["fluidsynth", "-ni", "-r", "22050", "-g", "0.8", "-F", str(wav), SF2, str(mid)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # each intro card gets its character's entrance (tools/entrance.py); the bed ducks under it
    starts = [sum(durs[:i]) - T * i for i in range(len(pieces))]
    ent_dir = OUT / "entrances"
    ents = [(starts[i], ent_dir / f"entrance-{c}.wav") for i, c in intros if (ent_dir / f"entrance-{c}.wav").exists()]
    mixed = work / "mixed.wav"
    if ents:
        duck = "+".join(f"between(t,{a:.2f},{a + 7:.2f})" for a, _ in ents)
        ins, fc = ["-i", str(wav)], [f"[0]volume=0.15:enable='{duck}'[bed]"]
        for k, (a, p) in enumerate(ents, 1):
            ins += ["-i", str(p)]
            fc.append(f"[{k}]aresample=22050,adelay={int(a * 1000)}[e{k}]")
        fc.append("[bed]" + "".join(f"[e{k}]" for k in range(1, len(ents) + 1)) +
                  f"amix={len(ents) + 1}:normalize=0:duration=first,alimiter")
        ff(*ins, "-filter_complex", ";".join(fc), "-ar", "22050", "-ac", "1", str(mixed))
        wav = mixed
    final = OUT / f"{name}.mp4"
    ff("-i", str(joined), "-i", str(wav), "-map", "0:v", "-map", "1:a",
       "-vf", f"scale={W}:{H},fps={FPS},eq=saturation=1.4:contrast=1.1", "-af", f"afade=t=out:st={total - 3:.2f}:d=3",
       "-t", f"{total:.2f}", "-c:v", "mpeg4", "-q:v", "9", "-c:a", "libmp3lame", "-ar", "22050", "-ac", "1", "-b:a", "48k",
       str(final))
    print(f"wrote {final}: {total:.0f} s, {len(pieces)} pieces")


def clip_fast(out, src, caption, sub, slow=False):
    work = out.parent
    cap = txt(work / f"{out.stem}-c.txt", caption)
    sb = txt(work / f"{out.stem}-s.txt", sub)
    speed = "setpts=2.5*PTS," if slow else ""
    vf = (f"scale={W}:{H},{speed}fps={FPS},"
          f"drawtext=fontfile={FONT}:textfile='{cap}':fontsize=20:fontcolor=yellow:borderw=2:bordercolor=black"
          f":x=(w-text_w)/2:y=h-48,"
          f"drawtext=fontfile={FONT}:textfile='{sb}':fontsize=13:fontcolor=0x00ffff:borderw=2:bordercolor=black"
          f":x=(w-text_w)/2:y=h-24,format=yuv420p")
    ff("-i", str(src), "-vf", vf, "-an", "-c:v", "libx264", "-crf", "20", str(out))


def join_and_score(pieces, intros, out_dir, name, ent_dir=None):
    """the shared back half of a cut: transitions (every one different), the power metal, entrances, the crush"""
    work = out_dir / "work"
    durs = [duration(p) for p in pieces]
    T = 0.6
    inputs, fc, last, off = [], [], "[0:v]", 0.0
    for p in pieces:
        inputs += ["-i", str(p)]
    for i in range(1, len(pieces)):
        off += durs[i - 1] - T
        lab = f"[v{i}]"
        fc.append(f"{last}[{i}:v]xfade=transition={TRANSITIONS[(i - 1) % len(TRANSITIONS)]}:duration={T}:offset={off:.3f}{lab}")
        last = lab
    total = off + durs[-1]
    joined = work / "joined.mp4"
    ff(*inputs, "-filter_complex", ";".join(fc), "-map", last, "-c:v", "libx264", "-crf", "18", str(joined))
    bars = int(total * 176 / 240) + 4
    mid, wav = work / "theme.mid", work / "theme.wav"
    subprocess.run([sys.executable, str(REPO / "tools" / "crusty_music.py"), str(mid), "--bars", str(bars)], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(["fluidsynth", "-ni", "-r", "22050", "-g", "0.8", "-F", str(wav), SF2, str(mid)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    starts = [sum(durs[:i]) - T * i for i in range(len(pieces))]
    ents = [(starts[i], ent_dir / f"entrance-{c}.wav") for i, c in intros
            if ent_dir and (ent_dir / f"entrance-{c}.wav").exists()]
    if ents:
        mixed = work / "mixed.wav"
        duck = "+".join(f"between(t,{a:.2f},{a + 7:.2f})" for a, _ in ents)
        ins, fc = ["-i", str(wav)], [f"[0]volume=0.15:enable='{duck}'[bed]"]
        for k, (a, p) in enumerate(ents, 1):
            ins += ["-i", str(p)]
            fc.append(f"[{k}]aresample=22050,adelay={int(a * 1000)}[e{k}]")
        fc.append("[bed]" + "".join(f"[e{k}]" for k in range(1, len(ents) + 1)) +
                  f"amix={len(ents) + 1}:normalize=0:duration=first,alimiter")
        ff(*ins, "-filter_complex", ";".join(fc), "-ar", "22050", "-ac", "1", str(mixed))
        wav = mixed
    final = out_dir / f"{name}.mp4"
    ff("-i", str(joined), "-i", str(wav), "-map", "0:v", "-map", "1:a",
       "-vf", f"scale={W}:{H},fps={FPS},eq=saturation=1.4:contrast=1.1", "-af", f"afade=t=out:st={total - 3:.2f}:d=3",
       "-t", f"{total:.2f}", "-c:v", "mpeg4", "-q:v", "9", "-c:a", "libmp3lame", "-ar", "22050", "-ac", "1", "-b:a", "48k",
       str(final))
    print(f"wrote {final}: {total:.0f} s, {len(pieces)} pieces")
    return final


def cut_fast(game, title, name=None):
    """a combo exhibition from the fast lab's own film (tools/fastlab/reel.py): same recipe, its own wrong title"""
    out_dir = OUT.parent / f"crusty-{game}"
    takes = out_dir / "takes"
    work = out_dir / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    pack = json.load(open(REPO / "games" / game / "pack.json"))
    nm = {int(k): v for k, v in pack.get("characters", {}).items()}
    card(work / "00-logo.mp4", 4, [("MYSTIC EYES", 40, "white", 80), ("PRODUCTIONS", 28, "0xffd700", 130)],
         bg="0x000000", bg2="0x2a0060", spin=True)
    card(work / "01-title.mp4", 5, [(title, 30, "0xff3030", 50), ("COMBO EXHIBITION", 28, "white", 95),
                                    ("~ every combo found by a bot ~", 14, "0x00ffff", 150),
                                    ("~ in a lab that runs 30x fast ~", 14, "0x00ffff", 172)])
    pieces, intros = [work / "00-logo.mp4", work / "01-title.mp4"], []
    lists = sorted(takes.glob("shown-*.json"), key=lambda p: int(p.stem.split("-")[1]))
    found_total, tested_total = 0, 0
    for n, lst in enumerate(lists):
        d = json.load(open(lst))
        found_total += d["found"]
        if not d["shown"]:
            continue
        who = nm.get(d["chara"], f"#{d['chara']}").upper()
        card(work / f"{n:02d}-intro.mp4", 7,
             [("~*~ NOW ENTERING ~*~", 16, "0x00ffff", 20), (who, 40 if len(who) < 11 else 30, "0xffd700", 50),
              (f"COMBOS FOUND: {d['found']}", 16, "white", 120), (f"NASTIEST: {max(s['dmg'] for s in d['shown'])} DMG", 16, "white", 145),
              ("SKILL LEVEL: BOT", 16, "white", 170), ("prepare 2 b amazed", 14, "0xff80ff", 205)],
             bg="0x300000", bg2="0x0030a0")
        intros.append((len(pieces), d["chara"]))
        pieces.append(work / f"{n:02d}-intro.mp4")
        for i, s in enumerate(d["shown"]):
            cap = f"{s['a']} > {s['b']}" if s["b"].startswith(("st.", "cr.")) else f"{s['a']} xx {s['b']}"
            for rep, slow in ((1, False), (2, True)):
                sub = f"{s['dmg']} DMG" if rep == 1 else "SLOW-MO! " + HYPE[(n + i) % len(HYPE)]
                p = work / f"{n:02d}-clip{i:02d}-{rep}.mp4"
                clip_fast(p, takes / s["clip"], cap, sub, slow=slow)
                pieces.append(p)
    card(work / "99-credits.mp4", 14,
         [("CREDITS", 30, "0xffd700", 0), ("combos found + performed by", 14, "white", 50), ("THE MYSTIC EYES BOT", 18, "0x00ffff", 70),
          ("(no humans on the sticks)", 12, "white", 95),
          (f"CHARACTERS: {len(lists)}", 16, "white", 130), (f"COMBOS FOUND: {found_total}", 16, "white", 155),
          ("MENUS LEARNED BY EXPERIMENT", 14, "white", 180), ("(nobody told it the addresses)", 12, "white", 200),
          ("not yet checked in the real engine", 12, "0xff8080", 225),
          ("MUSIC: LAB TAPES", 16, "0xff80ff", 270), ("(original General MIDI power metal)", 12, "white", 292),
          ("THANKS 2 KOHL", 18, "0xffd700", 330), ("no ROMs were harmed in the making", 12, "white", 360),
          ("MYSTIC EYES PRODUCTIONS 2007", 14, "0x00ffff", 390)],
         bg="0x000000", bg2="0x200040", scroll=True)
    pieces.append(work / "99-credits.mp4")
    return join_and_score(pieces, intros, out_dir, name or f"mystic-eyes-{game}-combo-exhibition",
                          ent_dir=out_dir / "entrances")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["record"]:
        top = int(a[a.index("--top") + 1]) if "--top" in a else 2
        ids = [int(x) for x in a[1:a.index("--top") if "--top" in a else len(a)]]
        OUT.mkdir(parents=True, exist_ok=True)
        for c in ids:
            record_one(c, top)
    elif a[:1] == ["cut-fast"]:
        cut_fast(a[1], a[a.index("--title") + 1] if "--title" in a else "SAVAGE REIGN",
                 a[a.index("--out") + 1] if "--out" in a else None)
    elif a[:1] == ["cut"]:
        cut(a[a.index("--out") + 1] if "--out" in a else "mystic-eyes-combo-exhibition")
    else:
        print(__doc__)
