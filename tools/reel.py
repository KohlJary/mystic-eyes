"""Cut a narrated sizzle reel from a recorded take and its logs.

usage: python tools/reel.py <take.mp4> <spar-log.jsonl> <out.mp4> [--voice <piper .onnx>] [--results "<line>"...]

The take comes from scripts/record-take.sh with MYSTIC_REC=1, so every video frame carries the game frame number in
a corner strip. That ties each frame of footage to the log: the cut is chosen from the log (a punish off the read,
the dummy changing habits, the read catching up, an anti-air), never by eye, and every number the narrator says is
read from the same log. Freezes zoom on the panel that matters; Piper reads each beat.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import wave

FPS = 60
CANVAS = (1920, 1080)
BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
REG = "/usr/share/fonts/noto/NotoSans-Regular.ttf"
PIPER = os.path.expanduser("~/.cache/mystic-eyes/tts/venv/bin/piper")
VOICE = os.path.expanduser("~/.cache/mystic-eyes/tts/en_US-ryan-high.onnx")
INK, BG, RED, BLUE = "white", "0x0b0f22", "0xff5a44", "0x6f9be0"
# regions in the recorded window (896 wide; game starts below the menu bar at y=20, 3.0 px per game pixel high)
GAME_Y, GAME_H = 32, 656           # crop: below the menu bar and the frame-number strip
READ_PANEL = (8, 145, 330, 290)     # x, y, w, h: "MY READ ON YOU"
PICK_PANEL = (546, 145, 348, 270)   # "WHAT I'M PICKING"
NAME = {"shoryu": "Dragon Punch", "throw": "throw", "crmk": "crouching medium kick", "chain_low": "low chain",
        "guard": "guard", "walk_out": "back off", "clmp": "close medium punch", "crmp": "crouching medium punch",
        "bait_dp": "DP bait", "crhp": "crouching heavy punch"}


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def frame_map(take):
    """video frame index -> game frame, decoded from the corner strip."""
    w, h = 160, 16
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", take, "-vf", f"crop={w}:{h}:0:18", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
    out = []
    for k in range(len(raw) // (w * h)):
        f = raw[k * w * h:(k + 1) * w * h]
        v = 0
        for i in range(16):
            if f[7 * w + int((i * 4 + 2) * 896 / 384)] > 128:
                v |= 1 << i
        out.append(v)
    return out


class Clock:
    def __init__(self, fmap):
        self.fmap = fmap

    def t(self, game_frame):
        """seconds into the take at which game_frame is first shown (16-bit counter, so compare low bits)."""
        g = game_frame & 0xFFFF
        best = None
        for k, v in enumerate(self.fmap):
            if v >= g and (best is None):
                best = k
                break
        return None if best is None else best / FPS

    def covers(self, game_frame):
        lo, hi = self.fmap[30], self.fmap[-30]
        return lo <= (game_frame & 0xFFFF) <= hi


def load(path):
    return [json.loads(l) for l in open(path, errors="replace") if l.strip()]


def top(t):
    tot = sum(t.values()) or 1
    k = max(t, key=t.get)
    return k, round(100 * t[k] / tot)


HABIT = {"mash": {"attack"}, "sit": {"nothing", "back"}}
COUNTER = {"mash": {"shoryu", "guard", "bait_dp"}, "sit": {"throw", "chain_low", "crmk", "clmp", "crmp"}}


def pick_moments(rows, clk):
    """Choose the beats from the log, best example of each, kept in chronological order:
    switch (the dummy changes habit) -> reread (the read's top answer catches up) -> punish (a counter picked off
    that read lands, chosen where the read was most sure) -> antiair (any, after the punish)."""
    rows = [r for r in rows if "t" in r and clk.covers(r["t"])]
    phase, sw_t, n_since, reread = "mash", None, 0, None
    best = None
    for k, r in enumerate(rows):
        e = r.get("event", "")
        sw = re.match(r"dummy_switch_\d+_to_(\w+)", e)
        if sw:
            phase, sw_t, n_since, reread = sw.group(1), r["t"], 0, None
            continue
        d = r.get("decision")
        if not (d and d["why"].startswith("your string ended") and d.get("read_on") and sw_t):
            continue
        n_since += 1
        k2, pct = top(d["after_block"])
        if reread is None and k2 in HABIT[phase]:
            reread = {"t": r["t"], "read": (k2, pct), "n": n_since, "chose": d["routine"]}
        if reread and d["routine"] in COUNTER[phase] and k2 in HABIT[phase]:
            nxt = next((x for x in rows[k + 1:] if "decision" in x or x.get("event") in ("p2_hit", "p1_hit")), None)
            if nxt and nxt.get("event") == "p2_hit" and (best is None or pct > best[0]):
                tot = sum(w for _, w in d["options"])
                odds = round(100 * dict(d["options"])[d["routine"]] / tot)
                best = (pct, {"phase": phase, "switch": {"t": sw_t}, "reread": dict(reread),
                              "punish": {"t": r["t"], "hit": nxt["t"], "read": (k2, pct), "odds": odds,
                                         "chose": d["routine"]}})
    if not best:
        return {}
    m = best[1]
    aa = [r["t"] for r in rows if r.get("event") == "p2_antiair" and r["t"] > m["punish"]["hit"]]
    if aa:
        m["antiair"] = {"t": aa[0]}
    return m


def tts(text, out, voice):
    subprocess.run([PIPER, "-m", voice, "-f", out, "--sentence-silence", "0.25"], input=text.encode(), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with wave.open(out) as w:
        return w.getnframes() / w.getframerate()


def esc(s):
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def caption(text, y=CANVAS[1] - 120, size=46):
    return (f"drawtext=fontfile={BOLD}:text='{esc(text)}':fontcolor={INK}:fontsize={size}:x=(w-text_w)/2:y={y}"
            f":box=1:boxcolor={BG}@0.82:boxborderw=18")


def game_chain(extra=""):
    """crop the game, scale to canvas height, pad to 16:9."""
    gw = round(896 * CANVAS[1] / GAME_H / 2) * 2
    return (f"crop=896:{GAME_H}:0:{GAME_Y},scale={gw}:{CANVAS[1]}:flags=lanczos,"
            f"pad={CANVAS[0]}:{CANVAS[1]}:(ow-iw)/2:0:color={BG}" + (f",{extra}" if extra else ""))


def seg_play(take, start, dur, out, cap=None, speed=1.0):
    vf = game_chain(caption(cap) if cap else "")
    if speed != 1.0:
        vf = f"setpts={1 / speed}*PTS," + vf
    run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{dur * speed:.3f}", "-i", take, "-vf", vf, "-r", str(FPS),
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


def seg_freeze(take, at, dur, out, region=None, cap=None, color=RED):
    """hold one frame, outline a region, zoom into it."""
    still = out + ".png"
    run(["ffmpeg", "-y", "-ss", f"{at:.3f}", "-i", take, "-frames:v", "1", still])
    n = int(dur * FPS)
    chain = ""
    if region:
        x, y, w, h = region
        chain = f"drawbox=x={x}:y={y}:w={w}:h={h}:color={color}:t=4,"
    chain += game_chain()
    if region:
        gw = round(896 * CANVAS[1] / GAME_H / 2) * 2
        sx = gw / 896
        ox = (CANVAS[0] - gw) / 2
        cx = ox + (x + w / 2) * sx
        cy = (y + h / 2 - GAME_Y) * sx
        z = min(2.2, 0.8 * CANVAS[0] / (w * sx), 0.8 * CANVAS[1] / (h * sx))
        chain += (f",scale={CANVAS[0] * 2}:{CANVAS[1] * 2},zoompan=z='min(1+({z:.3f}-1)*on/30,{z:.3f})'"
                  f":x='max(0,min(iw-iw/zoom,{cx * 2:.1f}-iw/zoom/2))':y='max(0,min(ih-ih/zoom,{cy * 2:.1f}-ih/zoom/2))'"
                  f":d={n}:s={CANVAS[0]}x{CANVAS[1]}:fps={FPS}")
    if cap:
        chain += "," + caption(cap)
    run(["ffmpeg", "-y", "-loop", "1", "-i", still, "-vf", chain, "-frames:v", str(n), "-r", str(FPS), "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


def seg_card(lines, dur, out):
    """title / results card: lines of (text, size, color)."""
    total = sum(s * 1.5 for _, s, _ in lines)
    y = (CANVAS[1] - total) / 2
    parts = []
    for text, size, color in lines:
        font = BOLD if size >= 50 else REG
        parts.append(f"drawtext=fontfile={font}:text='{esc(text)}':fontcolor={color}:fontsize={size}"
                     f":x=(w-text_w)/2:y={y:.0f}")
        y += size * 1.5
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s={CANVAS[0]}x{CANVAS[1]}:r={FPS}:d={dur:.3f}",
         "-vf", ",".join(parts), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         out])


def seg_over(take, start, lines, dur, out):
    """text over dimmed, blurred gameplay: the intro's look. lines of (text, size, color)."""
    total = sum(sz * 1.5 for _, sz, _ in lines)
    y = (CANVAS[1] - total) / 2
    parts = []
    for text, size, color in lines:
        font = BOLD if size >= 50 else REG
        parts.append(f"drawtext=fontfile={font}:text='{esc(text)}':fontcolor={color}:fontsize={size}"
                     f":x=(w-text_w)/2:y={y:.0f}")
        y += size * 1.5
    vf = game_chain("boxblur=12:2,eq=brightness=-0.32:saturation=0.6," + ",".join(parts))
    run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", take, "-vf", vf, "-r", str(FPS), "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


INTRO = [
    ("I'm building the older brother who could play fight mans with me, that I never had.",
     [("\u201cI'm building the older brother who could play", 48, INK), ("fight mans with me I never had.\u201d", 48, INK),
      ("Kohl", 40, RED)]),
    ("This is Mystic Eyes: a sparring partner for fighting games. It sees you fifteen frames late, about "
     "human reaction time, and it learns your habits while you play.",
     [("What it is", 64, INK), ("a sparring partner that sees you 15 frames late, like a person would", 40, INK),
      ("and learns your habits while you play", 40, RED)]),
    ("It's for players who want practice that feels like a person, and tells you what it saw. And for developers "
     "who want an opponent that can explain why it did what it did.",
     [("Who it's for", 64, INK), ("players: practice that feels human, and a readout of your habits", 40, INK),
      ("developers: an AI that can explain every decision", 40, BLUE)]),
    ("A lot of game AI reacts to your button presses the instant you make them. That's input reading. This one "
     "can't. Everything it knows, it learned by watching, and every decision it makes is logged, so you can check.",
     [("How it's different", 64, INK), ("no input reading: it only sees what a person could see", 40, INK),
      ("it reads habits, not buttons, and every decision has a receipt", 40, RED)]),
]


OUTRO = [
    ("Where it goes next. It already keeps score of its own choices, remembers you between sets if you've said yes, "
     "and finds its own combos in the lab. Next it tracks meter, spends it on supers, and parries on a read.",
     [("Where it goes", 64, INK), ("now: scores its own choices, remembers you (opt-in), finds its own combos", 40, INK),
      ("next: meter, supers, and parries on a read", 40, BLUE)]),
    ("Then, a sensei that grades you by whether its own read on you stops working. A rival that follows you from "
     "one game to the next. And an arcade full of regulars, each with their own habits and their own trash talk.",
     [("The roadmap", 64, INK), ("a sensei that teaches you to break your habits", 40, INK),
      ("a rival that follows you from game to game", 40, INK), ("an arcade of regulars, trash talk included", 40, RED)]),
    ("And any game. Habits are situations, not buttons, so they carry. A shared format for game data means the next "
     "game is a memory map, not a rewrite. Like MIDI, for fighting game AI.",
     [("Any game", 64, INK), ("habits are situations, not buttons, so they carry", 40, INK),
      ("one open format per game: a memory map, not a rewrite", 40, INK), ("MIDI for fighting game AI", 44, RED)]),
]


# --short (~90 s): one intro beat, the demo, results, two "where it goes" beats. Kohl: where it goes stays in.
INTRO_SHORT = [
    ("I'm building the older brother who could play fight mans with me, that I never had.",
     [("\u201cI'm building the older brother who could play", 48, INK), ("fight mans with me I never had.\u201d", 48, INK),
      ("Kohl", 40, RED)]),
    ("This is Mystic Eyes, a sparring partner for fighting games. No input reading: it sees you fifteen frames "
     "late, like you do, and it learns your habits while you play. Every decision it makes has a receipt.",
     [("Mystic Eyes", 64, INK), ("no input reading: it sees you 15 frames late, like a person would", 40, INK),
      ("it learns your habits, and every decision has a receipt", 40, RED)]),
]
OUTRO_SHORT = [
    ("Where it goes: it already scores its own choices, remembers you between sets if you've said yes, and finds "
     "its own combos. Then a sensei that teaches you to break your habits, and a rival who's honest about being a "
     "bot and always down for the runback, in any game you love.",
     [("Where it goes", 64, INK), ("now: scores its choices, remembers you (opt-in), finds its own combos", 40, INK),
      ("then: a sensei, and a rival who says it's a bot", 40, INK),
      ("and is always down for the runback", 40, BLUE)]),
    ("And any game. Habits are situations, not buttons, so they carry. Like MIDI, for fighting game AI.",
     [("Any game", 64, INK), ("habits are situations, not buttons, so they carry", 40, INK),
      ("MIDI for fighting game AI", 44, RED)]),
]


def main(argv):
    take, log, out = argv[0], argv[1], argv[2]
    voice = argv[argv.index("--voice") + 1] if "--voice" in argv else VOICE
    results = [argv[i + 1] for i, a in enumerate(argv) if a == "--results"]
    short = "--short" in argv
    intro, outro = (INTRO_SHORT, OUTRO_SHORT) if short else (INTRO, OUTRO)
    clk = Clock(frame_map(take))
    m = pick_moments(load(log), clk)
    if not m:
        sys.exit("take has no switch -> re-read -> landed counter sequence; record a longer take")
    p, s, rr, ph = m["punish"], m["switch"], m["reread"], m["phase"]
    T = clk.t

    def F(t, before=None):
        """freeze point for the pick panel: it shows the new decision a frame after the log does, so hold 2 frames
        after (never past the outcome). The read panel freezes on the decision frame itself, where it still shows
        the tally the decision used: an observation can land on the very next frame and move it."""
        return T(min(t + 2, before - 1) if before else t + 2)
    WORD = {"attack": "attacks", "nothing": "does nothing", "back": "backs off"}
    new_habit = "it sits in block after its strings" if ph == "sit" else "it mashes after its strings"
    old_habit = "mashing" if ph == "sit" else "sitting in block"
    chose = NAME.get(p["chose"], p["chose"])
    beats = [
        ("card", "The computer doesn't read your inputs. It reads your habits.",
         [("MYSTIC EYES", 110, INK), ("The computer doesn't read your inputs.", 48, INK),
          ("It reads your habits.", 48, RED)]),
        *[("over", line, (T(p["hit"]) + 5 + 13 * i, lines)) for i, (line, lines) in enumerate(intro)],
        ("play", "Here's how it looks. That's Ken on the right, played by the bot. It starts the set knowing nothing "
                 "about who it's fighting. On the left, a test dummy that changes its habits whenever it gets "
                 "punished for them.",
         (T(s["t"]) - 12, None, "the bot (right) vs. a test dummy that changes habits")),
        ("play", f"Like right here. Punished three times for {old_habit}, the dummy switches. Now {new_habit}.",
         (T(s["t"]) - 1.5, None, f"the dummy switches: now {new_habit}")),
        ("freeze", f"The left panel is the bot's read. Its old habit fades out with every exchange it sees. "
                   f"{rr['n']} exchanges after the switch, the top answer flips: after a blocked string, this "
                   f"opponent {WORD[rr['read'][0]]}.",
         (T(rr["t"]), READ_PANEL, "its read on you: caught up", RED)),
        ("freeze", f"A little later the read is sure. {p['read'][1]} percent: {WORD[p['read'][0]]}.",
         (T(p["t"]), READ_PANEL, f"{p['read'][1]}%: {WORD[p['read'][0]]}", RED)),
        ("freeze", f"The right panel is what it's picking. The read pushed a {chose} to {p['odds']} percent. "
                   f"Weighted dice, not certainty.",
         (F(p["t"], p["hit"]), PICK_PANEL, "what it's picking, and the odds", BLUE)),
        ("play", "And it lands.", (T(p["t"]) - 0.6, T(p["hit"]) + 1.0 - (T(p["t"]) - 0.6), None, 0.5)),
    ]
    if "antiair" in m:
        beats.append(("play", "And it anti-airs a jump it saw fifteen frames late. No input reading.",
                      (T(m["antiair"]["t"]) - 1.4, 2.6, None, 0.5)))
    if not short:
      beats.append(("card", "Every decision is logged: what it saw, what it chose, the odds, and why. The play by "
                          "play links each claim to the log line that backs it.",
                  [("Every decision has a receipt", 64, INK), ("what it saw · what it chose · the odds · why", 40, BLUE),
                   ("the play-by-play links each claim to its log line", 40, INK)]))
    if results:
        beats.append(("card", " ".join(results), [(r, 46, INK) for r in results]))
    beats += [("over", line, (T(s["t"]) + 20 + 13 * i, lines)) for i, (line, lines) in enumerate(outro)]
    beats.append(("card", "Mystic Eyes. Offline. Consenting players only.",
                  [("MYSTIC EYES", 96, INK), ("offline · consenting players only", 44, BLUE)]))

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="reel-"))
    segs = []
    for i, (kind, line, spec) in enumerate(beats):
        wav = str(tmp / f"{i:02d}.wav")
        talk = tts(line, wav, voice)
        dur = talk + 0.6
        vid = str(tmp / f"{i:02d}.mp4")
        if kind == "card":
            seg_card(spec, dur, vid)
        elif kind == "over":
            seg_over(take, max(0, spec[0]), spec[1], dur, vid)
        elif kind == "freeze":
            at, region, cap, color = spec
            seg_freeze(take, at, dur, vid, region, cap, color)
        else:
            start, length = spec[0], spec[1]
            cap = spec[2] if len(spec) > 2 else None
            speed = spec[3] if len(spec) > 3 else 1.0
            dur = max(dur, (length or 0) / speed)
            seg_play(take, max(0, start), dur, vid, cap, speed)
        muxed = str(tmp / f"{i:02d}-av.mp4")
        run(["ffmpeg", "-y", "-i", vid, "-i", wav, "-filter_complex", f"[1:a]adelay=250|250,apad[a]", "-map", "0:v",
             "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", muxed])
        segs.append(muxed)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", out])
    print(json.dumps({k: v for k, v in m.items()}, indent=1))
    print(f"wrote {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
