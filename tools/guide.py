"""The guide: what Mystic Eyes is and how it's different, for the launcher's "How it works" (and later a web page).

Every entry says what's true and measured, with its number, or says plainly that it's in test or coming. Diagrams
are drawn here from shapes, never game art or footage: the game's look belongs to its makers, and your own replays
stay on your machine.
"""
import math

MANIFESTO = [
    "Mystic Eyes is a sparring partner, not a fight bot.",
    "It plays you, not the game. It watches the screen you watch, sees you a human beat late, learns what you do "
    "and what beats it, and, if you say yes, remembers you between sets.",
    "It's never in the bracket. It's here so nobody has to learn fight mans alone, and so computer people can play "
    "3rd Strike with feeling.",
]

# (id, title, one line, paragraphs, diagram)
ENTRIES = [
    ("fair", "Plays fair", "It sees you 15 frames late, like a person.",
     ["The bot reads the game's memory, but only through a delay: what you do reaches its brain 15 frames (a quarter "
      "of a second) later, about a human's reaction time. Its own body it knows right away, the way you know where your "
      "own character is.",
      "An audit proves it on real logs: the brain's choices never depend on the last 15 frames, and simulated cheats "
      "get caught. Turbo runs go faster, but the delay is counted in game frames, so it's never faster than a person."],
     "delay"),
    ("read", "The read", "It counts what you do in each situation.",
     ["After your blocked string, on your wakeup, how often you jump: the bot tallies your answers, with recent ones "
      "counting most. That tally is its read on you, shown on the left of the overlay.",
      "Against test players built to be partly random, the read guesses your next answer right about 60% of the time. "
      "With the read on, it won 58% of rounds against them; with it off, 28.5%."],
     "read"),
    ("measured", "Measured, not typed", "What beats your habit is learned from how its own exchanges went.",
     ["A hand-written counter table said: they press buttons on wakeup, so bait their reversal. Scored exchange by "
      "exchange, that was the worst answer the bot had. The textbook was wrong for these hands.",
      "So the bot measures it: every exchange is labelled with what you actually did, and every option gets a running "
      "score per situation and per answer. It picks by expected score given its read on you. Nothing in it is specific "
      "to one game."],
     "measured"),
    ("stack", "The option stack", "Its choices, weighted, on screen.",
     ["Every time it decides, the bot weighs its options: guard, throw, low jabs, uppercut, walk away. The weights come "
      "from the read, the measured scores and its style, and you can watch them shift on the overlay as it learns you.",
      "It still rolls the dice: a stack that always picked the top option would be easy to read back."],
     "stack"),
    ("lab", "The lab", "Frame data by experiment, not by wiki.",
     ["The bot learns a character the way a lab monster does: load a savestate, press one button, watch what happens, "
      "rewind, repeat. Startup, active frames, recovery, advantage, reach.",
      "Ken's normals came out exact against the community wiki. The lab has measured all 19 characters: 502 moves, "
      "including command normals, jump normals and throws."],
     "lab"),
    ("names", "Move names", "It knows which move you pressed by what it looks like.",
     ["Each move has its own animation, so the eyes name a move from the animation id, using the lab's table, the way "
      "you'd recognise a move on sight.",
      "In the scored test, every move it named matched the buttons pressed. It named 71% of them before the lab "
      "measured throws and jump attacks; that rescore waits on a fresh set."],
     None),
    ("corner", "Corners", "You might play differently with your back to the wall.",
     ["The read splits by who's cornered: you, the bot, or nobody. A habit you only have in the corner gets its own "
      "count, and its own measured answer.",
      "It read a corner-only habit correctly the first time; the score waits on the measured counters behind it."],
     "corner"),
    ("profile", "Remembering you", "Opt-in, on your machine, yours to delete.",
     ["If you make a profile, what the bot learned about you carries to the next set, faded: a habit seen 10 times "
      "last set counts as 7 at the start of this one, so old habits have to keep showing up to stay.",
      "It lives on this computer only, and Your data shows all of it and deletes it."],
     "fade"),
    ("reasoner", "The reasoner", "In test: a small local model that nudges its plan mid-round.",
     ["Beside the game, never inside it, a small language model reads what the bot has seen and nudges its stack: lean "
      "on this answer here, avoid that one. It runs on your machine and can't invent moves, only tilt existing ones.",
      "Honest status: three tries so far, each closer, none ahead of the plain arithmetic yet. It now keeps a memory "
      "of you between sets, and a 4B model works, which is a size that could ship."],
     "reasoner"),
    ("sensei", "Sensei", "One habit at a time.",
     ["Sensei picks the habit you show most, punishes only that, and tells you between rounds what it's doing. When "
      "the habit fades, it moves to the next one. A first version, waiting on players' feedback."],
     None),
    ("regulars", "The regulars", "Six players with their own styles.",
     ["Authored players with distinct styles, mains and counterpicks, for when you want an opponent with a personality. "
      "A classifier that only sees their choices names the right regular 98% of the time."],
     None),
    ("temperament", "Temperament", "Coming: nerve that moves with the game.",
     ["People lock in at match point, choke with a round to close, tilt after three resets. The plan: reaction time "
      "drawn per decision, shifted by pressure through each personality's nerve, with a hard human floor it can never "
      "cross."],
     "nerve"),
    ("bets", "Bets and receipts", "Every claim is tested, misses included.",
     ["Before a check runs, a bet goes in a ledger: what should happen, and what would prove it wrong. Then the raw "
      "data, the commands and every output are kept as receipts. Most of what's on this page came from a bet, and a lot "
      "of what changed came from the misses."],
     None),
    ("remember", "Should it remember you?", "An open question for the community.",
     ["Players remember each other's habits all the time, without a waiver. But a bot never forgets, can be copied, and "
      "could do it to everyone it meets. Until people weigh in, only people who said yes are remembered between sets.",
      "One idea on the table: a setting that's yours, the way platforms already do friends: remember me nobody, "
      "friends, anyone, or ask me each time."],
     "tiers"),
]

INK, DIM, RED, PANEL, GOOD, BAD = (239, 234, 224), (154, 160, 184), (255, 68, 51), (52, 62, 108), (90, 200, 120), (230, 100, 90)   # the launcher palette; PANEL here is a slot on its panel


def draw(pg, screen, kind, rect, t, font):
    """an animated diagram in rect (x, y, w, h); t in seconds. Shapes only."""
    if not kind:
        return
    x, y, w, h = rect
    f = DRAW.get(kind)
    if f:
        f(pg, screen, x, y, w, h, t, font)


def _label(pg, screen, font, s, x, y, color=DIM):
    screen.blit(font.render(s, True, color), (x, y))


def d_delay(pg, s, x, y, w, h, t, font):
    # two lanes: what happens, and when the bot sees it, 15 frames later
    span = 90                                     # frames shown
    now = (t * 30) % span
    for lane, (name, off) in enumerate((("you", 0), ("the bot sees", 15))):
        ly = y + 30 + lane * 70
        pg.draw.line(s, DIM, (x, ly), (x + w, ly), 2)
        _label(pg, s, font, name, x, ly - 26)
        ev = 30                                   # you press at frame 30
        ex = x + (ev + off) / span * w
        if now >= ev + off:
            pg.draw.circle(s, RED if lane == 0 else INK, (int(ex), ly), 9)
    cx = x + now / span * w
    pg.draw.line(s, INK, (cx, y + 10), (cx, y + 120), 1)
    if now > 30:
        pg.draw.line(s, RED, (x + 30 / span * w, y + 140), (x + 45 / span * w, y + 140), 4)
        _label(pg, s, font, "15 frames = 1/4 second", x + 45 / span * w + 8, y + 130, INK)


def d_read(pg, s, x, y, w, h, t, font):
    _label(pg, s, font, "after your blocked string, you...", x, y, INK)
    target = {"attack": 0.55, "nothing": 0.25, "jump": 0.15, "back": 0.05}
    grow = min(1, t / 3)
    for i, (k, v) in enumerate(target.items()):
        by = y + 40 + i * 36
        _label(pg, s, font, k, x, by)
        pg.draw.rect(s, PANEL, (x + 110, by + 2, w - 170, 22), border_radius=4)
        pg.draw.rect(s, RED if i == 0 else DIM, (x + 110, by + 2, int((w - 170) * v * grow), 22), border_radius=4)
        _label(pg, s, font, f"{int(v * 100 * grow)}%", x + w - 50, by)


def d_measured(pg, s, x, y, w, h, t, font):
    _label(pg, s, font, "when you press on wakeup, it scored:", x, y, INK)
    rows = [("walk away", -0.10), ("low jabs", -0.11), ("block", -0.18), ("bait the reversal", -0.25)]
    n = int(t * 1.5) % (len(rows) + 3)
    for i, (k, v) in enumerate(rows[:n]):
        by = y + 40 + i * 34
        _label(pg, s, font, k, x, by, INK if i == 0 else DIM)
        _label(pg, s, font, f"{v:+.2f}" + ("  best" if i == 0 else ""), x + w - 130, by, INK if i == 0 else BAD)
    if n > len(rows):
        _label(pg, s, font, "the textbook said: bait the reversal", x, y + 40 + len(rows) * 34 + 10, RED)


def d_stack(pg, s, x, y, w, h, t, font):
    opts = ["guard", "throw", "low jabs", "uppercut", "walk away"]
    phase = (math.sin(t * 0.8) + 1) / 2
    ws = [3 - 2 * phase, 1 + phase, 1.5 + 1.5 * phase, 0.8 + 2 * phase * phase, 1]
    order = sorted(range(len(opts)), key=lambda i: -ws[i])
    tot = sum(ws)
    for r, i in enumerate(order):
        by = y + 10 + r * 36
        _label(pg, s, font, opts[i], x, by, INK if r == 0 else DIM)
        pg.draw.rect(s, RED if r == 0 else DIM, (x + 130, by + 3, int((w - 140) * ws[i] / tot * 2), 20), border_radius=4)


def d_lab(pg, s, x, y, w, h, t, font):
    steps = ["load the savestate", "press one button", "watch the frames", "rewind"]
    k = int(t) % len(steps)
    cx, cy, r = x + w // 2, y + 90, 70
    for i, name in enumerate(steps):
        a = -math.pi / 2 + i * 2 * math.pi / len(steps)
        px, py = cx + r * math.cos(a), cy + r * math.sin(a)
        pg.draw.circle(s, RED if i == k else PANEL, (int(px), int(py)), 12)
        img = font.render(name, True, INK if i == k else DIM)
        s.blit(img, (int(px - img.get_width() / 2), int(py + (16 if py >= cy else -36))))


def d_corner(pg, s, x, y, w, h, t, font):
    gy = y + 110
    pg.draw.line(s, DIM, (x, gy), (x + w, gy), 2)
    pg.draw.rect(s, RED, (x, gy - 90, 8, 90))
    pg.draw.rect(s, RED, (x + w - 8, gy - 90, 8, 90))
    p = (math.sin(t * 0.7) + 1) / 2
    you = x + 20 + p * (w * 0.6)
    bot = you + 70
    pg.draw.circle(s, INK, (int(you), gy - 20), 14)
    pg.draw.circle(s, DIM, (int(bot), gy - 20), 14)
    cornered = you - x < 90
    _label(pg, s, font, "you: cornered" if cornered else "you: midscreen", x, gy + 16, RED if cornered else INK)


def d_fade(pg, s, x, y, w, h, t, font):
    _label(pg, s, font, "a habit seen 10 times, set by set if you stop:", x, y, INK)
    for i in range(6):
        v = 10 * 0.7 ** i
        bx = x + i * (w // 6)
        bh = int(v * 10)
        pg.draw.rect(s, RED if i == 0 else DIM, (bx, y + 150 - bh, w // 6 - 14, bh), border_radius=3)
        _label(pg, s, font, f"{v:.1f}", bx, y + 156)


def d_reasoner(pg, s, x, y, w, h, t, font):
    pg.draw.rect(s, PANEL, (x, y + 20, w * 0.42, 110), border_radius=8)
    _label(pg, s, font, "the game + its brain", x + 12, y + 30, INK)
    pg.draw.rect(s, PANEL, (x + w * 0.58, y + 20, w * 0.42, 110), border_radius=8)
    _label(pg, s, font, "a small local model", x + w * 0.58 + 12, y + 30, INK)
    k = (t * 0.6) % 2
    a, b = x + w * 0.42, x + w * 0.58
    if k < 1:
        px = a + (b - a) * k
        _label(pg, s, font, "what it saw", x + w * 0.38, y + 140)
    else:
        px = b - (b - a) * (k - 1)
        _label(pg, s, font, "a nudge: lean on low jabs", x + w * 0.3, y + 140, RED)
    pg.draw.circle(s, RED, (int(px), y + 75), 7)


def d_nerve(pg, s, x, y, w, h, t, font):
    pressure = (math.sin(t * 0.6) + 1) / 2
    _label(pg, s, font, f"pressure {int(pressure * 100)}%", x, y, INK)
    for row, (name, sign) in enumerate((("locks in", -1), ("chokes", 1))):
        by = y + 50 + row * 80
        _label(pg, s, font, name, x, by - 22)
        mu = 15 + sign * 2.5 * pressure
        sd = 2 * (1 + (1.5 * pressure if sign > 0 else -0.5 * pressure))
        pts = []
        for i in range(0, w - 20, 4):
            fr = 8 + 16 * i / (w - 20)
            v = 0 if fr < 12 else math.exp(-((fr - mu) ** 2) / (2 * sd * sd))   # nothing below the human floor
            pts.append((x + 10 + i, by + 50 - 45 * v))
        pg.draw.lines(s, RED if sign < 0 else DIM, False, pts, 2)
        fx = x + 10 + (12 - 8) / 16 * (w - 20)
        pg.draw.line(s, INK, (fx, by), (fx, by + 50), 1)
    _label(pg, s, font, "the human floor: 12 frames, never crossed", x, y + 210, INK)


def d_tiers(pg, s, x, y, w, h, t, font):
    tiers = ["nobody", "friends", "anyone", "ask me each time"]
    k = int(t * 0.8) % len(tiers)
    _label(pg, s, font, "remember me:", x, y, INK)
    for i, name in enumerate(tiers):
        by = y + 36 + i * 38
        pg.draw.circle(s, RED if i == k else PANEL, (x + 12, by + 10), 9)
        _label(pg, s, font, name, x + 32, by, INK if i == k else DIM)


DRAW = {"delay": d_delay, "read": d_read, "measured": d_measured, "stack": d_stack, "lab": d_lab, "corner": d_corner,
        "fade": d_fade, "reasoner": d_reasoner, "nerve": d_nerve, "tiers": d_tiers}
