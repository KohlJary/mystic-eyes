"""Original General MIDI power metal for the lab's combo video, written note by note (no samples, no borrowed tunes).

    python tools/crusty_music.py <out.mid> [--seed N] [--bars N]

E minor, 176 bpm: galloping double kick, palm-muted power-chord gallop, a root-note bass, a string pad, and a lead in
harmonized thirds that climbs the harmonic minor scale. Deterministic for a seed. Render with fluidsynth and a GM
soundfont; the crust comes later (ffmpeg, 22 kHz, low bitrate).
"""
import random
import struct
import sys

PPQ = 480
TEMPO_BPM = 176
E2 = 40
# chord roots as semitones above E (i, VI, VII, i / i, iv, V, V): the two progressions every power metal song owns
PROGS = [[0, 8, 10, 0], [0, 5, 7, 7], [0, 8, 3, 10], [8, 10, 0, 0]]
HARM_MINOR = [0, 2, 3, 5, 7, 8, 11]          # E harmonic minor, from E


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class Track:
    def __init__(self):
        self.ev = []                          # (tick, order, bytes)

    def note(self, t, dur, ch, key, vel):
        self.ev.append((t, 1, bytes([0x90 | ch, key, vel])))
        self.ev.append((t + dur, 0, bytes([0x80 | ch, key, 0])))

    def raw(self, t, data):
        self.ev.append((t, 0, data))

    def bytes(self):
        out, last = b"", 0
        for t, _, d in sorted(self.ev, key=lambda e: (e[0], e[1])):
            out += vlq(t - last) + d
            last = t
        out += vlq(0) + b"\xFF\x2F\x00"
        return b"MTrk" + struct.pack(">I", len(out)) + out


def scale_note(degree, octave_base):
    o, d = divmod(degree, 7)
    return octave_base + 12 * o + HARM_MINOR[d]


def compose(bars=40, seed=2007):
    rng = random.Random(seed)
    beat, bar = PPQ, PPQ * 4
    six = PPQ // 4                            # sixteenth
    tracks = [Track() for _ in range(6)]
    meta, drums, bass, rhythm, lead, pad = tracks
    meta.raw(0, b"\xFF\x51\x03" + struct.pack(">I", int(60_000_000 / TEMPO_BPM))[1:])
    meta.raw(0, b"\xFF\x03" + vlq(len(b"MYSTIC EYES - LAB TAPES")) + b"MYSTIC EYES - LAB TAPES")
    for ch, prog in ((1, 33), (2, 30), (3, 29), (4, 48), (5, 30)):   # fingered bass, distortion, overdrive, strings
        tracks[[0, 0, 2, 3, 1, 5][ch]].raw(0, bytes([0xC0 | ch, prog]))
    lead.raw(0, bytes([0xC3, 30]))
    lead.raw(0, bytes([0xC5, 30]))
    # structure: intro (4 bars of pad + drums build), then sections of 8 bars, lead from bar 8
    for b in range(bars):
        t0 = b * bar
        prog = PROGS[(b // 8) % len(PROGS)]
        root = prog[b % 4]
        intro = b < 4
        # drums: gallop kick (x.xx), snare on 2 and 4, crash every 4 bars, china-ish ride on 8ths
        for s in range(16):
            t = t0 + s * six
            if not intro or b >= 2:
                if s % 4 in (0, 2, 3):
                    drums.note(t, six, 9, 36, 100 if s % 4 == 0 else 80)
                if s % 2 == 0:
                    drums.note(t, six, 9, 51 if b % 2 else 42, 70)
            if s in (4, 12) and not intro:
                drums.note(t, six, 9, 38, 115)
        if b % 4 == 0:
            drums.note(t0, beat, 9, 49, 120)
        if b == 3:                             # the fill into the first section: snare roll
            for s in range(8, 16):
                drums.note(t0 + s * six, six, 9, 38, 70 + s * 3)
        # pad: whole-bar chord
        for iv in (0, 7, 12):
            pad.note(t0, bar - 10, 4, E2 + 12 + root + iv, 55 if intro else 45)
        if intro:
            continue
        # bass and rhythm: the gallop (8th, two 16ths) on the root, power chord = root + fifth + octave
        for g in range(4):
            for off, ln in ((0, 2), (2, 1), (3, 1)):
                t = t0 + g * beat + off * six
                bass.note(t, ln * six - 10, 1, E2 - 12 + root, 95)
                for iv in (0, 7, 12):
                    rhythm.note(t, ln * six - 20, 2, E2 + root + iv, 90)
        # lead from bar 8: climbing runs of 16ths on the harmonic minor, a held note to end each 2 bars, thirds above
        if b >= 8:
            deg = {0: 0, 8: 5, 10: 6, 3: 2, 5: 3, 7: 4}.get(root, 0)
            if b % 2 == 0:
                d = deg + rng.choice([0, 2, 4])
                for s in range(16):
                    step = rng.choice([1, 1, 1, 2, -1]) if s < 12 else 1
                    d += step
                    key = scale_note(d, E2 + 24)
                    lead.note(t0 + s * six, six - 15, 3, key, 100)
                    lead.note(t0 + s * six, six - 15, 5, scale_note(d + 2, E2 + 24), 80)
            else:
                key = scale_note(deg + 7, E2 + 24)
                lead.note(t0, bar - 30, 3, key, 110)
                lead.note(t0, bar - 30, 5, scale_note(deg + 9, E2 + 24), 85)
    # the big ending: one last crash and a held E power chord
    tend = bars * bar
    drums.note(tend, beat * 2, 9, 49, 127)
    for iv in (0, 7, 12):
        rhythm.note(tend, bar * 2, 2, E2 + iv, 110)
    bass.note(tend, bar * 2, 1, E2 - 12, 110)
    head = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    return head + b"".join(t.bytes() for t in tracks)


def compose_numetal(bars=48, seed=2001):
    """Original 2001-style nu-metal: D minor at 100 bpm. Quiet verse (piano arpeggio, filtered beat, sub bass),
    a loud chorus (drop-D power-chord chugs, open hats, a big string pad), synth "scratch" stabs in the gaps. Its own
    riffs and melody, generated per seed: the era's sound, not anyone's song."""
    rng = random.Random(seed)
    beat, bar, six = PPQ, PPQ * 4, PPQ // 4
    tracks = [Track() for _ in range(7)]
    meta, drums, bass, gtr, keys, pad, fx = tracks
    meta.raw(0, b"\xFF\x51\x03" + struct.pack(">I", int(60_000_000 / 100))[1:])
    for t, ch, prog in ((bass, 1, 34), (gtr, 2, 30), (keys, 3, 0), (pad, 4, 49), (fx, 5, 81)):
        t.raw(0, bytes([0xC0 | ch, prog]))
    D1 = 26                                    # drop-D low string
    prog_v = [0, 5, 3, 10]                     # i, iv, III, VII (from D): Dm, Gm, F, C
    prog_c = [0, 10, 5, 3]
    # one chug rhythm and one piano figure per song, generated, reused like a real song does
    chug = [s16 for s16 in range(16) if s16 in (0, 3, 6, 8, 10) or (s16 in (12, 13, 14) and rng.random() < 0.7)]
    figure = [rng.choice([0, 3, 7, 12, 15, 10]) for _ in range(8)]
    hook = [rng.choice([0, 3, 5, 7, 10, 12]) for _ in range(4)]
    for b in range(bars):
        t0 = b * bar
        sec = (b // 8) % 3                     # 0 verse, 1 chorus, 2 verse...
        loud = sec == 1 or b >= bars - 8
        prog = prog_c if loud else prog_v
        root = prog[(b // 2) % 4]
        # drums: half-time feel, kick on 1 and the "and" of 2, snare on 3; louder hats in the chorus
        for s16 in range(16):
            t = t0 + s16 * six
            if s16 in (0, 6, 10) or (loud and s16 == 14):
                drums.note(t, six, 9, 36, 110 if loud else 85)
            if s16 in (8,):
                drums.note(t, six, 9, 38, 120 if loud else 90)
            if s16 % 2 == 0:
                drums.note(t, six, 9, 46 if loud else 42, 75 if loud else 50)
        if b % 8 == 0:
            drums.note(t0, beat, 9, 57, 120)
        if loud:
            for s16 in chug:                   # palm-muted drop-D chugs: root + fifth + octave
                for iv in (0, 7, 12):
                    gtr.note(t0 + s16 * six, six - 20, 2, D1 + 12 + root + iv, 105)
            for iv in (0, 3, 7):
                pad.note(t0, bar - 10, 4, 62 + root + iv, 60)
            bass.note(t0, bar // 2 - 10, 1, D1 + root, 100)
            bass.note(t0 + bar // 2, bar // 2 - 10, 1, D1 + root, 100)
            if b % 2 == 0:                     # the chorus hook, on the lead synth an octave up
                for i, h in enumerate(hook):
                    fx.note(t0 + i * beat, beat - 30, 5, 74 + root + h, 95)
        else:
            for i, f in enumerate(figure):     # the sad piano arpeggio
                keys.note(t0 + i * 2 * six, 2 * six, 3, 62 + root + f, 70)
                keys.note(t0 + bar // 2 + i * six, six, 3, 62 + root + figure[(i + 3) % 8], 55) if i < 4 else None
            bass.note(t0, bar - 20, 1, D1 + 12 + root, 80)
            if b % 4 == 3:                     # synth "scratch" stabs into the next bar
                for k in range(4):
                    fx.note(t0 + 3 * beat + k * (six // 1), six // 2, 5, 84 + (k % 2) * 5, 100)
    tend = bars * bar
    for iv in (0, 7, 12):
        gtr.note(tend, bar, 2, D1 + 12 + iv, 115)
    drums.note(tend, beat, 9, 57, 127)
    head = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    return head + b"".join(t.bytes() for t in tracks)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(1)
    seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 2007
    bars = int(a[a.index("--bars") + 1]) if "--bars" in a else 40
    if "--numetal" in a:
        open(a[0], "wb").write(compose_numetal(bars, seed if "--seed" in a else 2001))
        print(f"wrote {a[0]}: {bars} bars of nu-metal at 100 bpm, about {bars * 4 * 60 / 100:.0f} s")
    else:
        open(a[0], "wb").write(compose(bars, seed))
        print(f"wrote {a[0]}: {bars} bars at {TEMPO_BPM} bpm, about {bars * 4 * 60 / TEMPO_BPM:.0f} s")
