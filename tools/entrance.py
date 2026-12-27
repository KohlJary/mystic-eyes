"""Entrance themes for the combo video: a signature sting, a beat of silence, then the character's own theme.

    python tools/entrance.py build [ids...]     render each character's entrance to ~/Videos/mystic-eyes/crusty/entrances
    python tools/entrance.py --game vsav build  Vampire Savior's cast, to ~/Videos/mystic-eyes/crusty-vsav/entrances

The arena treatment: every character gets a sting nobody else has (shatter, gong, organ blast, siren, bell...), a pyro
boom on the name reveal and a crowd swell, all synthesized here from noise and oscillators (no samples). The theme
under it comes from ACE-Step through the house GPU broker when local/broker.key holds a client key for mystic-eyes
(minted by the owner on the broker's dashboard); without one, a short motif from tools/crusty_music.py. The theme
prompts describe genre, instruments, tempo and mood only: no artists, songs or game soundtracks, so each track is new.
"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path.home() / "Videos" / "mystic-eyes" / "crusty" / "entrances"
KEY = REPO / "local" / "broker.key"
BROKER = "http://127.0.0.1:8095"
ACE = "http://127.0.0.1:8001"
SF2 = "/usr/share/soundfonts/FluidR3_GM.sf2"
SR = 22050

# id: (theme prompt, bpm, key, sting, GM program for the fallback motif)
THEMES = {
    1: ("gritty grunge-funk instrumental, slap bass, fuzzed guitar riff, heavy live drums, swaggering and tough", 118, "E minor", "shatter", 30),
    2: ("stoic martial arts rock instrumental, taiko drums, breathy bamboo flute lead over distorted guitars, determined", 140, "D minor", "gong", 73),
    3: ("fast hip-hop breakbeat instrumental, vinyl scratches, bowed two-string fiddle lead, cocky street energy", 96, "A minor", "scratch", 110),
    4: ("big band swing instrumental, punchy brass section, upright bass, brushed snare, a gentleman's swagger", 168, "B flat major", "bell", 61),
    5: ("industrial electro instrumental, glitchy synths, metallic percussion, eerie and twisted", 128, "F minor", "siren", 81),
    6: ("stomping arena rock instrumental, huge floor toms, crunchy power chords, gang claps, enormous", 98, "E minor", "boom", 29),
    7: ("ninja drum and bass instrumental, plucked three-string lute riffs, rapid breakbeats, sly and quick", 174, "G minor", "whoosh", 106),
    8: ("afro-house instrumental, joyful hand percussion, thumb piano melody, warm bass, sunny and free", 122, "C major", "chime", 108),
    9: ("mystic ambient rock instrumental, droning plucked strings, tabla, deep cave reverb, ancient and playful", 108, "D dorian", "gong", 104),
    10: ("fast hip-hop breakbeat instrumental, vinyl scratches, plucked zither lead, cool and precise", 98, "E minor", "scratch", 107),
    11: ("hot-blooded hard rock instrumental, crunchy guitars, driving double-time drums, soaring lead guitar, cocky", 152, "A minor", "shatter", 30),
    12: ("samba rock instrumental, surdo and cuica, bright clean guitars, energetic and sunny", 132, "D major", "whistle", 27),
    13: ("regal dark orchestral metal instrumental, low choir pads, timpani, slow heavy riffs, imperial", 88, "C minor", "organ", 19),
    14: ("menacing dark taiko instrumental, low brass drones, distorted sub bass, slow and ominous", 78, "C sharp minor", "gong", 117),
    15: ("upbeat dance pop instrumental, plucked zither hook, four-on-the-floor kick, bright and fierce", 128, "F major", "chime", 107),
    16: ("upbeat dance pop instrumental, plucked zither hook, four-on-the-floor kick, bright and fierce", 128, "F major", "chime", 107),
    17: ("intense funk rock instrumental, hard brass stabs, slap bass, tight drums, disciplined and fiery", 136, "G minor", "bell", 62),
    18: ("mysterious spy jazz instrumental, muted trumpet, walking upright bass, brushed drums, noir", 100, "A minor", "siren", 59),
    19: ("cold minimal techno instrumental, metallic textures, clicking hats, shapeshifting synth, inhuman", 130, "F sharp minor", "glitch", 80),
    20: ("melancholy synthwave instrumental, accordion-flavoured lead over gated drums, brooding and proud", 116, "E minor", "organ", 22),
}
# Vampire Savior's cast (ids from the scan, games/vsav/pack.json): the same rules, a gothic-horror arena
VSAV_THEMES = {
    0: ("creepy toy-box waltz instrumental, music box, detuned celesta, pizzicato strings, sweet and sinister", 132, "A minor", "chime", 10),
    1: ("gothic symphonic metal instrumental, pipe organ, pounding double kick, aristocratic and cruel", 120, "D minor", "organ", 19),
    2: ("feral tribal rock instrumental, war drums, howling distorted guitar, wild and restless", 146, "E minor", "boom", 30),
    3: ("industrial steampunk march instrumental, clanking metal percussion, tesla-coil synth buzz, lumbering and tragic", 84, "C minor", "glitch", 81),
    4: ("sleazy horror punk instrumental, fast surf guitar, upright bass, cackling energy", 180, "E minor", "scratch", 30),
    5: ("dark seductive synthpop instrumental, velvet pads, slinky bass, breathy synth lead, playful and dangerous", 118, "F minor", "chime", 89),
    6: ("ominous desert dirge instrumental, droning double-reed lead, frame drums, sand and ancient curses", 92, "D phrygian", "gong", 68),
    7: ("bouncy jazz fusion instrumental, slap bass, bright electric piano, cheerful and quick", 144, "G major", "whistle", 4),
    8: ("haunted samurai doom instrumental, shakuhachi over slow sludgy guitars, temple bells, vengeful", 76, "C sharp minor", "gong", 77),
    9: ("deep sea prog rock instrumental, watery chorus guitars, undulating bass, noble and melancholy", 112, "B minor", "whoosh", 92),
    10: ("goofy polka metal instrumental, accordion, oom-pah tuba, blast beats, big and friendly", 160, "C major", "boom", 21),
    12: ("buzzing minimal techno instrumental, insectile arpeggios, clicking percussion, alien and regal", 134, "F sharp minor", "siren", 81),
    13: ("eerie folk ghost instrumental, plucked moon lute, temple woodblocks, sorrowful and spry", 124, "E minor", "bell", 107),
    14: ("dreamy dark pop instrumental, glassy bells, soft synths, half-asleep and mischievous", 104, "A minor", "chime", 98),
    15: ("grand apocalyptic orchestral instrumental, massive choir pads, timpani, brass swells, a would-be savior", 70, "C minor", "organ", 49),
}
GAMES = {"sfiii3": (None, "crusty"), "vsav": (VSAV_THEMES, "crusty-vsav")}
KEY_ROOT = {"C": 0, "C sharp": 1, "D": 2, "E": 4, "F": 5, "F sharp": 6, "G": 7, "A": 9, "B flat": 10, "B": 11}


def ff(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


# ---- stings and arena sounds, synthesized ------------------------------------------------------------------------
STINGS = {
    # each: an ffmpeg lavfi source expression (aevalsrc / anoisesrc chains), about 1 s
    "shatter": "anoisesrc=d=1.0:c=white:a=0.9,highpass=f=3500,afade=t=out:st=0.02:d=0.9[a];"
               "aevalsrc='0.4*sin(2*PI*2900*t)*exp(-6*t)+0.3*sin(2*PI*4100*t)*exp(-8*t)':d=1.0[b];[a][b]amix=2",
    "gong": "aevalsrc='0.6*sin(2*PI*110*t)*exp(-1.2*t)+0.35*sin(2*PI*113*t)*exp(-1.0*t)+0.2*sin(2*PI*271*t)*exp(-2*t)':d=1.6",
    "organ": "aevalsrc='0.25*(sgn(sin(2*PI*131*t))+sgn(sin(2*PI*196*t))+sgn(sin(2*PI*262*t)))*exp(-0.8*t)':d=1.4",
    "siren": "aevalsrc='0.5*sin(2*PI*(600+350*sin(2*PI*1.5*t))*t)*exp(-0.6*t)':d=1.4",
    "bell": "aevalsrc='0.5*sin(2*PI*880*t)*exp(-2.5*t)+0.3*sin(2*PI*2210*t)*exp(-4*t)+0.4*sin(2*PI*880*(t-0.25))*exp(-2.5*(t-0.25))*gte(t,0.25)':d=1.3",
    "boom": "anoisesrc=d=1.2:c=brown:a=1.0,lowpass=f=180,afade=t=out:st=0.05:d=1.1,volume=3",
    "scratch": "aevalsrc='0.5*sin(2*PI*(300+900*abs(sin(2*PI*5*t)))*t)*lt(t,0.6)':d=0.8,afade=t=out:st=0.5:d=0.3",
    "whoosh": "anoisesrc=d=0.9:c=pink:a=0.8,bandpass=f=1500:w=1200,afade=t=in:d=0.5,afade=t=out:st=0.5:d=0.4",
    "chime": "aevalsrc='0.35*sin(2*PI*1319*t)*exp(-3*t)+0.35*sin(2*PI*1568*(t-0.12))*exp(-3*(t-0.12))*gte(t,0.12)+0.35*sin(2*PI*2093*(t-0.24))*exp(-3*(t-0.24))*gte(t,0.24)':d=1.3",
    "whistle": "aevalsrc='0.4*sin(2*PI*2400*t)*lt(t,0.15)+0.4*sin(2*PI*2400*t)*gte(t,0.25)*lt(t,0.7)':d=0.9",
    "glitch": "aevalsrc='0.4*sgn(sin(2*PI*(200+1800*floor(mod(t*13,4))/4)*t))*lt(mod(t,0.12),0.07)':d=0.9",
}


def sting(name, out):
    graph = STINGS[name]
    if "[a]" in graph:
        ff("-filter_complex", graph + ",aresample=" + str(SR), "-ac", "1", str(out))
    else:
        ff("-f", "lavfi", "-i", graph, "-ar", str(SR), "-ac", "1", str(out))


def arena(out, secs):
    """the crowd swell and the pyro boom: pink noise shaped like a crowd pop, a low noise thump at 0.0 s"""
    ff("-f", "lavfi", "-i", f"anoisesrc=d={secs}:c=pink:a=0.5", "-f", "lavfi", "-i", "anoisesrc=d=1.0:c=brown:a=1.0",
       "-filter_complex", f"[0]bandpass=f=900:w=1400,afade=t=in:d=0.4,afade=t=out:st={secs - 2}:d=2,volume=0.35[c];"
                          "[1]lowpass=f=120,afade=t=out:st=0.05:d=0.9,volume=2.5[b];[c][b]amix=2:normalize=0",
       "-ar", str(SR), "-ac", "1", str(out))


# ---- the theme: ACE-Step through the broker, or the MIDI motif -------------------------------------------------
def broker_key():
    return KEY.read_text().strip() if KEY.exists() else None


def http(method, url, body=None, key=None, timeout=30):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw[:1] in (b"{", b"[") else raw


def ace_themes(ids, secs):
    """render the themes for ids through one broker session; returns {id: path} for the ones that came back."""
    key = broker_key()
    if not key:
        return {}
    got = {}
    sess = http("POST", f"{BROKER}/v1/sessions", {"model": "acestep"}, key)
    sid = sess.get("id") or sess.get("session_id")
    try:
        for _ in range(120):                                   # wait for the card and the service
            s = http("GET", f"{BROKER}/v1/sessions/{sid}", key=key)
            if s.get("live"):
                try:
                    http("GET", f"{ACE}/health", timeout=5)
                    break
                except OSError:
                    pass
            time.sleep(3)
        for c in ids:
            prompt, bpm, keyname, _, _ = THEMES[c]
            t = http("POST", f"{ACE}/release_task", {"prompt": prompt, "lyrics": "[instrumental]", "bpm": bpm,
                                                     "key_scale": keyname, "audio_duration": secs, "audio_format": "wav",
                                                     "thinking": False, "use_random_seed": False, "seed": 1000 + c})
            tid = (t.get("data") or t).get("task_id")
            for _ in range(200):
                r = http("POST", f"{ACE}/query_result", {"task_id_list": [tid]})
                items = r.get("data") or []
                item = items[0] if items else {}
                if item.get("status") == 1:
                    res = item.get("result")
                    res = json.loads(res) if isinstance(res, str) else res
                    first = res[0] if isinstance(res, list) else res
                    url = first.get("file") or first.get("url") or first.get("audio_url")
                    path = OUT / f"theme-{c}.wav"
                    data = http("GET", url if url.startswith("http") else ACE + url, timeout=120)
                    path.write_bytes(data)
                    got[c] = path
                    break
                if item.get("status") == 2:
                    print(f"{c}: ACE-Step failed: {item}")
                    break
                time.sleep(2)
    finally:
        try:
            http("POST", f"{BROKER}/v1/sessions/end", {"id": sid}, key)
        except OSError:
            pass
    return got


def midi_theme(c, secs, out):
    """the fallback: a short original motif in the character's key and tempo on their GM instrument."""
    sys.path.insert(0, str(REPO / "tools"))
    import crusty_music as M
    _, bpm, keyname, _, prog = THEMES[c]
    root = KEY_ROOT[keyname.rsplit(" ", 1)[0]]
    minor = "minor" in keyname or "dorian" in keyname
    scale = [0, 2, 3, 5, 7, 8, 10] if minor else [0, 2, 4, 5, 7, 9, 11]
    import random
    rng = random.Random(c)
    beat, six = M.PPQ, M.PPQ // 4
    bars = max(2, int(secs * bpm / 240))
    meta, drums, lead, bass = (M.Track() for _ in range(4))
    meta.raw(0, b"\xFF\x51\x03" + int(60_000_000 / bpm).to_bytes(3, "big"))
    lead.raw(0, bytes([0xC2, prog]))
    bass.raw(0, bytes([0xC1, 34]))
    motif = [rng.choice(range(7)) for _ in range(6)]
    for b in range(bars):
        t0 = b * 4 * beat
        for s16 in range(16):
            t = t0 + s16 * six
            if s16 in (0, 6, 8, 10) or (bpm > 140 and s16 % 4 == 0):
                drums.note(t, six, 9, 36, 105)
            if s16 in (4, 12):
                drums.note(t, six, 9, 38, 110)
            if s16 % 2 == 0:
                drums.note(t, six, 9, 42, 60)
        for i, d in enumerate(motif):
            o, dd = divmod(d + (b % 2) * 2, 7)
            lead.note(t0 + i * (beat * 2 // 3), beat // 2, 2, 60 + root + 12 * o + scale[dd], 105)
        bass.note(t0, 2 * beat - 20, 1, 36 + root, 100)
        bass.note(t0 + 2 * beat, 2 * beat - 20, 1, 36 + root + (7 if b % 2 else 5), 100)
    mid = out.with_suffix(".mid")
    tracks = [meta, drums, lead, bass]
    mid.write_bytes(b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + len(tracks).to_bytes(2, "big")
                    + M.PPQ.to_bytes(2, "big") + b"".join(t.bytes() for t in tracks))
    subprocess.run(["fluidsynth", "-ni", "-r", str(SR), "-g", "0.9", "-F", str(out), SF2, str(mid)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build(ids, secs=7.0):
    """entrance-<id>.wav: sting, 0.3 s of silence, the theme (with the pyro boom and crowd swell under its first bar)"""
    OUT.mkdir(parents=True, exist_ok=True)
    ace = ace_themes(ids, secs + 2)
    for c in ids:
        st, ar = OUT / f"sting-{c}.wav", OUT / f"arena-{c}.wav"
        sting(THEMES[c][3], st)
        arena(ar, secs)
        theme = ace.get(c) or OUT / f"theme-{c}-midi.wav"
        if c not in ace:
            midi_theme(c, secs + 2, theme)
        sl = 0.3
        sd = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(st)],
                                  capture_output=True, text=True).stdout)
        drop = min(sd, 1.0) + sl
        ff("-i", str(st), "-i", str(theme), "-i", str(ar), "-filter_complex",
           f"[0]atrim=0:{min(sd, 1.6)},volume=1.2[s];"
           f"[1]aresample={SR},atrim=0:{secs - drop},afade=t=out:st={secs - drop - 0.8}:d=0.8,adelay={int(drop * 1000)}[t];"
           f"[2]adelay={int(drop * 1000)}[a];[s][t][a]amix=3:normalize=0:duration=longest,alimiter,"
           f"acrusher=bits=8:samples=2:mix=0.35:mode=log,atrim=0:{secs}",
           "-ar", str(SR), "-ac", "1", str(OUT / f"entrance-{c}.wav"))
        print(f"{c}: entrance ({'ACE-Step' if c in ace else 'MIDI motif'} theme, {THEMES[c][3]} sting)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--game" in a:                    # another game's cast: its themes, its own entrances folder
        g = a.pop(a.index("--game") + 1); a.remove("--game")
        table, folder = GAMES[g]
        if table:
            THEMES = table
        OUT = pathlib.Path.home() / "Videos" / "mystic-eyes" / folder / "entrances"
    if a[:1] == ["build"]:
        build([int(x) for x in a[1:]] or sorted(THEMES))
    else:
        print(__doc__)
