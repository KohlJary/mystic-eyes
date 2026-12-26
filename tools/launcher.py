"""The Mystic Eyes launcher: a menu you drive with a stick, a pad or a keyboard, before any game starts.

Game-neutral: the games come from games/*/pack.json, so a new game is a new pack, not new launcher code. Everything
it shows and does comes from tools/mystic.py (profiles, consent, regulars, settings, the launch itself); this file is
only the screens and the input.

Controls: stick or d-pad to move, left/right to change a setting. One button confirms (the first button until you
pick another under Buttons; Enter on a keyboard); every other button goes back (Esc on a keyboard). F11: fullscreen.

usage: python tools/launcher.py            (scripts/mystic --pad does the same)
"""
import json
import os
import pathlib
import random
import re
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mystic as M  # noqa: E402
import guide as G  # noqa: E402

INK, DIM, RED, BG, PANEL = (239, 234, 224), (154, 160, 184), (255, 68, 51), (14, 19, 40), (20, 26, 54)
W, H = 1280, 720
LETTERS = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_") + ["DEL", "OK"]


class Pad:
    """turns joystick, d-pad and keyboard input into up/down/left/right/ok/back, with key repeat for held directions."""
    REPEAT_START, REPEAT_EVERY = 0.35, 0.08

    def __init__(self):
        pygame.joystick.init()
        self.sticks = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
        self.held, self.held_axis, self.next_repeat = None, None, 0.0
        self.ok_buttons, self.back_buttons = {0}, None   # back: None means every button that isn't confirm
        self.raw = []                                     # raw button numbers this frame (for the buttons screen)

    def events(self):
        out, now = [], pygame.time.get_ticks() / 1000
        self.raw = []
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                out.append("quit")
            elif e.type == pygame.JOYDEVICEADDED:
                self.sticks.append(pygame.joystick.Joystick(e.device_index))
            elif e.type == pygame.KEYDOWN:
                k = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                     pygame.K_RETURN: "ok", pygame.K_SPACE: "ok", pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back",
                     pygame.K_F11: "fullscreen"}.get(e.key)
                if k:
                    out.append(k)
            elif e.type == pygame.JOYBUTTONDOWN:
                self.raw.append(e.button)
                if e.button in self.ok_buttons:
                    out.append("ok")
                elif self.back_buttons is None or e.button in self.back_buttons:
                    out.append("back")
            elif e.type == pygame.JOYHATMOTION:
                x, y = e.value
                d = "left" if x < 0 else "right" if x > 0 else "up" if y > 0 else "down" if y < 0 else None
                self._press(d, out, now)
            elif e.type == pygame.JOYAXISMOTION and e.axis in (0, 1):
                v = e.value
                d = None
                if abs(v) > 0.6:
                    d = ("left" if v < 0 else "right") if e.axis == 0 else ("up" if v < 0 else "down")
                if d or (self.held and self.held_axis == e.axis):
                    self.held_axis = e.axis
                    self._press(d, out, now)
        if self.held and now >= self.next_repeat:
            out.append(self.held)
            self.next_repeat = now + self.REPEAT_EVERY
        return out

    def _press(self, d, out, now):
        if d and d != self.held:
            out.append(d)
            self.next_repeat = now + self.REPEAT_START
        self.held = d


class UI:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Mystic Eyes")
        self.full = False
        self.screen = pygame.display.set_mode((W, H))
        self.big = pygame.font.Font(None, 64)
        self.mid = pygame.font.Font(None, 40)
        self.small = pygame.font.Font(None, 28)
        self.pad = Pad()
        self.clock = pygame.time.Clock()

    def text(self, s, font, color, x, y, center=False):
        img = font.render(s, True, color)
        r = img.get_rect()
        if center:
            r.midtop = (x, y)
        else:
            r.topleft = (x, y)
        self.screen.blit(img, r)
        return r

    def wrap(self, s, font, color, x, y, width):
        line = ""
        for word in s.split():
            t = (line + " " + word).strip()
            if font.size(t)[0] > width:
                self.text(line, font, color, x, y)
                y += font.get_linesize()
                line = word
            else:
                line = t
        if line:
            self.text(line, font, color, x, y)
            y += font.get_linesize()
        return y

    def frame(self, title, hint):
        self.screen.fill(BG)
        self.text("MYSTIC EYES", self.small, RED, 40, 24)
        self.text(title, self.big, INK, 40, 52)
        self.text(hint, self.small, DIM, 40, H - 40)

    def inputs(self):
        ev = self.pad.events()
        if "fullscreen" in ev:
            self.full = not self.full
            self.screen = pygame.display.set_mode((W, H), pygame.FULLSCREEN | pygame.SCALED if self.full else 0)
        if "quit" in ev:
            pygame.quit()
            sys.exit(0)
        return ev

    def menu(self, title, items, start=0, side=None, panel=None):
        """items: list of (key, label, note). Returns a key, or None for back. side(key) may return an image path."""
        i = min(start, len(items) - 1)
        top = 0
        rows = 11
        while True:
            for e in self.inputs():
                if e == "up":
                    i = (i - 1) % len(items)
                elif e == "down":
                    i = (i + 1) % len(items)
                elif e == "ok":
                    return items[i][0]
                elif e == "back":
                    return None
            top = min(max(top, i - rows + 1), i)
            self.frame(title, "stick: move    confirm button / Enter: choose    other buttons / Esc: back    F11: fullscreen")
            for r, (key, label, note) in enumerate(items[top:top + rows]):
                y = 150 + r * 48
                sel = top + r == i
                if sel:
                    pygame.draw.rect(self.screen, PANEL, (30, y - 6, 780, 44), border_radius=6)
                    pygame.draw.rect(self.screen, RED, (30, y - 6, 6, 44))
                self.text(label, self.mid, INK if sel else DIM, 52, y)
            note = items[i][2]
            if note:
                self.wrap(note, self.small, INK, 840, 160, W - 880)
            if panel:
                panel(items[i][0], pygame.time.get_ticks() / 1000)
            img = side(items[i][0]) if side else None
            if img and os.path.exists(img):
                try:
                    pic = pygame.image.load(img)
                    pic = pygame.transform.smoothscale(pic, (300, int(300 * pic.get_height() / pic.get_width())))
                    self.screen.blit(pic, (880, 300))
                except pygame.error:
                    pass
            pygame.display.flip()
            self.clock.tick(60)

    def settings(self, st):
        """the knobs from tools/mystic.py, changed with left/right. Returns st, or None for back."""
        rows = [k for k in M.KNOBS] + [None]
        i = len(rows) - 1
        while True:
            for e in self.inputs():
                if e == "up":
                    i = (i - 1) % len(rows)
                elif e == "down":
                    i = (i + 1) % len(rows)
                elif e in ("left", "right") and rows[i]:
                    key, _, _, choices, default = rows[i]
                    vals = [c[0] for c in choices]
                    cur = st.get(key, default)
                    j = vals.index(cur) if cur in vals else 0
                    st[key] = vals[(j + (1 if e == "right" else -1)) % len(vals)]
                elif e == "ok":
                    if rows[i] is None:
                        return st
                    i = len(rows) - 1
                elif e == "back":
                    return None
            self.frame("Settings", "stick up/down: pick    left/right: change    confirm on GO: save    other buttons: back")
            for r, row in enumerate(rows):
                y = 140 + r * 46
                sel = r == i
                if sel:
                    pygame.draw.rect(self.screen, PANEL, (30, y - 6, W - 60, 42), border_radius=6)
                    pygame.draw.rect(self.screen, RED, (30, y - 6, 6, 42))
                if row is None:
                    self.text("SAVE", self.mid, RED if sel else INK, 52, y)
                    continue
                key, label, _, choices, default = row
                cur = st.get(key, default)
                name = next((c[1] for c in choices if c[0] == cur), choices[0][1])
                self.text(label, self.mid, INK if sel else DIM, 52, y)
                self.text(("<  " if sel else "") + name + ("  >" if sel else ""), self.small, INK if sel else DIM, 330, y + 6)
            pygame.display.flip()
            self.clock.tick(60)

    def letters(self, title):
        """an arcade name entry. Returns the name, or None for back."""
        cols, i, name = 10, 0, ""
        while True:
            for e in self.inputs():
                if e == "left":
                    i = (i - 1) % len(LETTERS)
                elif e == "right":
                    i = (i + 1) % len(LETTERS)
                elif e == "up":
                    i = (i - cols) % len(LETTERS)
                elif e == "down":
                    i = (i + cols) % len(LETTERS)
                elif e == "ok":
                    c = LETTERS[i]
                    if c == "DEL":
                        name = name[:-1]
                    elif c == "OK":
                        if name:
                            return name
                    elif len(name) < 16:
                        name += c
                elif e == "back":
                    if name:
                        name = name[:-1]
                    else:
                        return None
            self.frame(title, "stick: pick a letter    confirm: enter it    other buttons: delete    OK when done")
            self.text(name + "_", self.big, RED, 52, 150)
            for k, c in enumerate(LETTERS):
                x, y = 52 + (k % cols) * 92, 260 + (k // cols) * 72
                sel = k == i
                pygame.draw.rect(self.screen, PANEL if not sel else RED, (x, y, 80, 60), border_radius=6)
                self.text(c, self.mid if len(c) == 1 else self.small, INK, x + 40, y + (14 if len(c) == 1 else 20), center=True)
            pygame.display.flip()
            self.clock.tick(60)

    def page(self, title, lines, items):
        """text lines, then a small menu under them. Returns a key, or None for back."""
        i = 0
        while True:
            for e in self.inputs():
                if e == "up":
                    i = (i - 1) % len(items)
                elif e == "down":
                    i = (i + 1) % len(items)
                elif e == "ok":
                    return items[i][0]
                elif e == "back":
                    return None
            self.frame(title, "stick: move    confirm button / Enter: choose    other buttons / Esc: back")
            y = 150
            for line in lines:
                y = self.wrap(line, self.small, INK, 52, y, W - 120) + 10
            y += 20
            for r, (key, label, note) in enumerate(items):
                sel = r == i
                if sel:
                    pygame.draw.rect(self.screen, PANEL, (30, y - 6, 560, 44), border_radius=6)
                    pygame.draw.rect(self.screen, RED, (30, y - 6, 6, 44))
                self.text(label, self.mid, INK if sel else DIM, 52, y)
                if sel and note:
                    self.text(note, self.small, DIM, 620, y + 6)
                y += 48
            pygame.display.flip()
            self.clock.tick(60)

    def learn_buttons(self):
        """press the button you want for confirm, then one for back. Returns (ok, back) or None."""
        got = []
        while len(got) < 2:
            ev = self.inputs()
            if "back" in ev and not self.pad.raw:     # Esc on the keyboard
                return None
            for b in self.pad.raw:
                if not got or b != got[0]:
                    got.append(b)
                    break
            self.frame("Buttons", "Esc: cancel")
            self.text("Press the button you want for CONFIRM" if not got else "Now press the button you want for BACK",
                      self.mid, INK, 52, 180)
            self.text("Every other button also goes back, so any button you don't use for confirm is safe.",
                      self.small, DIM, 52, 240)
            pygame.display.flip()
            self.clock.tick(60)
        return got[0], got[1]

    def play(self, cmd, title):
        """run the game; this window steps aside until it closes, then comes back."""
        import subprocess
        self.frame(f"Starting {title}", "the launcher comes back when the game closes")
        pygame.display.flip()
        pygame.display.quit()                 # free the screen (and the stick) for the game
        reasoner = None
        if os.environ.get("MYSTIC_REASONER") == "1" or "--env=MYSTIC_REASONER=1" in cmd:
            try:                                  # beside the game, never in it: it only writes a plan file
                who = next((c.split("=", 2)[2] for c in cmd if c.startswith("--env=MYSTIC_PLAYER=")), "")
                args = [sys.executable, str(pathlib.Path(__file__).with_name("reasoner.py"))] + (["--player", who] if who else [])
                reasoner = subprocess.Popen(args,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as e:
                print(f"reasoner didn't start: {e}")
        try:
            subprocess.run(cmd)
        except OSError as e:
            print(f"couldn't start the game: {e}")
        if reasoner and reasoner.poll() is None:
            reasoner.terminate()
        pygame.display.init()
        self.screen = pygame.display.set_mode((W, H), pygame.FULLSCREEN | pygame.SCALED if self.full else 0)
        pygame.display.set_caption("Mystic Eyes")
        pygame.joystick.quit()
        self.pad = self._repad(self.pad.ok_buttons)
        # presses made while the game ran (closing it included) queue up for this window: drop them, and ignore
        # input for half a second, or a stale "back" quits the launcher the moment it reappears
        pygame.time.wait(500)
        pygame.event.clear()
        self.pad.held = None

    def _repad(self, ok):
        p = Pad()
        p.ok_buttons = ok
        return p

    def report(self, title, sections):
        """a scrolling analysis: [(heading, [lines])]. Stick up/down scrolls; any button closes it."""
        lines = []
        for h, ls in sections:
            lines.append(("h", h))
            for l in ls:
                lines.append(("t", l))
            lines.append(("gap", ""))
        top = 0
        while True:
            for e in self.inputs():
                if e == "down":
                    top = min(top + 1, max(0, len(lines) - 5))
                elif e == "up":
                    top = max(top - 1, 0)
                elif e in ("ok", "back"):
                    return
            self.frame(title, "stick up/down: scroll    any button: done")
            y = 140
            for kind, text in lines[top:]:
                if y > H - 70:
                    break
                if kind == "h":
                    self.text(text, self.mid, RED, 52, y)
                    y += 44
                elif kind == "t":
                    y = self.wrap(text, self.small, INK, 72, y, W - 140) + 4
                else:
                    y += 14
            pygame.display.flip()
            self.clock.tick(60)

    def manifesto(self):
        """the home screen's few lines: what this is"""
        y = 430
        pygame.draw.line(self.screen, PANEL, (840, y - 16), (W - 40, y - 16), 2)
        for line in G.MANIFESTO:
            y = self.wrap(line, self.small, DIM, 840, y, W - 880) + 8

    def confirm(self, title, body):
        """a yes/no screen. Returns True for yes."""
        return self.menu(title, [("yes", "Yes", body), ("no", "No", body)]) == "yes"


def run():
    ui = UI()
    ps = M.packs()
    _, sets = M.find_romset.find()
    st = M.load_settings()
    if "pad_ok" in st:
        ui.pad.ok_buttons = {st["pad_ok"]}
    i = 0
    while True:
        who = st.get("player", "")
        knobs = {key: next((c[1] for c in choices if c[0] == st.get(key, default)), "") for key, _, _, choices, default in M.KNOBS}
        items = [("play", "Play", "Pick a game and a mode. Spar uses the player and settings below."),
                 ("player", f"Player: {who or 'guest'}",
                  (f"{who}: {M.profile_sets(who)} sets on file." if who else "Guest: no profile, nothing remembered.") +
                  " Pick someone else, make a profile, or play as a guest."),
                 ("settings", "Settings", "  ".join(f"{k}: {v.split(':')[0]}." for k, v in knobs.items())),
                 ("lastset", "Last set", "The analysis of your most recent set: how it went, your habits, "
                  "what the bot learned and how it worked them into its choices, across your sets."),
                 ("buttons", "Buttons", f"Confirm is button {st.get('pad_ok', 0) + 1} on your stick or pad; every other "
                  "button goes back. Pick which button confirms."),
                 ("watch", "Watch a round", "Replay a round from your last set in the game, exactly as it happened "
                  "(checked frame by frame), then come back here."),
                 ("guide", "How it works", "What's different here: the eyes, the read, measured counters, the lab, "
                  "remembering you, and the open questions. With diagrams."),
                 ("data", "Your data", "What the bot has learned about each player, and the full inspector. Delete a profile here too."),
                 ("quit", "Quit", "")]
        c = ui.menu("Mystic Eyes", items, start=i, panel=lambda key, t: ui.manifesto())
        if c is None:
            continue                 # back on the main menu does nothing: only Quit quits
        i = next((n for n, it in enumerate(items) if it[0] == c), 0)
        if c == "quit":
            pygame.quit()
            return
        if c == "player":
            w = who_menu(ui)
            if w is not None:
                st["player"] = w
                M.save_settings(st)
        elif c == "settings":
            s2 = ui.settings(dict(st))
            if s2 is not None:
                st = s2
                M.save_settings(st)
        elif c == "data":
            data_menu(ui)
        elif c == "guide":
            guide_menu(ui)
        elif c == "watch":
            watch_menu(ui)
        elif c == "lastset":
            show_last_set(ui)
        elif c == "buttons":
            got = ui.learn_buttons()
            if got:
                st["pad_ok"] = got[0]
                ui.pad.ok_buttons = {got[0]}
                M.save_settings(st)
        elif c == "play":
            out = play_menu(ui, ps, sets, st)
            if out:
                pack, mode, env = out
                M.save_settings(st)
                started = time.time()
                ui.play(M.launch_cmd(pack, mode, env), pack["title"])   # back here when the game closes
                show_last_set(ui, since=started)


def show_last_set(ui, since=None):
    """the after-set analysis (tools/setreport.py) of the newest set a person played; since: only one newer than that."""
    import setreport
    p = setreport.newest_log()
    if not p or (since and os.path.getmtime(p) < since):
        if since is None:
            ui.page("Last set", ["No set on file yet. Spar the bot and it shows up here."], [("back", "Back", "")])
        return
    a = setreport.analyze(p)
    if not a["rounds"]:
        if since is None:
            ui.page("Last set", ["That set ended before a round finished."], [("back", "Back", "")])
        return
    ui.report("Your set", setreport.report(a))


def watch_menu(ui):
    """the rounds of the newest set that saved replays; pick one and it plays in the game window, then back here."""
    import re
    import shutil
    import setreport
    import replay
    if not shutil.which("3s-spar"):
        ui.page("Watch a round", ["Replays play on the Linux setup for now."], [("back", "Back", "")])
        return
    log = setreport.newest_log()
    log = pathlib.Path(log) if log else None
    rs = [r for r in replay.rounds(log) if r[2].exists() and r[3]] if log else []
    if not rs:
        ui.page("Watch a round", ["No replays from your last set. Rounds are saved as you play, so the next set you "
                                  "play shows up here."], [("back", "Back", "")])
        return
    won = {int(m.group(1)): m.group(2) for m in
           re.finditer(r'round_end_(\d+)_\w*?_(bot_won|bot_lost)', log.read_text(errors="ignore"))}
    items = []
    for n, t, st, rl in rs:
        secs = (sum(1 for _ in open(rl)) - 1) / 60
        who = {"bot_won": "the bot took it", "bot_lost": "you took it"}.get(won.get(n), "")
        items.append((str(n), f"Round {n}", f"{secs:.0f} seconds{', ' + who if who else ''}. Plays at real speed "
                      "with a REPLAY caption; the launcher comes back when the round ends."))
    i = 0
    while True:
        c = ui.menu("Watch a round", items, start=i)
        if c is None:
            return
        i = next(k for k, it in enumerate(items) if it[0] == c)
        ui.play([sys.executable, str(pathlib.Path(__file__).with_name("replay.py")), "watch", str(log),
                 "--round", c], f"round {c}")


def play_menu(ui, ps, sets, st):
    """returns (pack, mode, env) to launch, or None to go back."""
    while True:
        games = []
        for p in ps:
            have = [s for s in p["romsets"] if s in sets]
            note = (f"{len(M.knowledge_status(p))} characters labbed." if have else
                    f"No {'/'.join(p['romsets'])} romset found. Mystic Eyes never downloads games: set it up in Fightcade.")
            games.append((p["id"], p["title"], note))
        g = games[0][0] if len(games) == 1 else ui.menu("Pick a game", games)
        if g is None:
            return None
        pack = next(p for p in ps if p["id"] == g)
        if not any(s in sets for s in pack["romsets"]):
            ui.menu("No romset", [("ok", "Back", games[[x[0] for x in games].index(g)][2])])
            return None
        out = game_menu(ui, pack, st)
        if out:
            return (pack,) + out
        if len(games) == 1:
            return None


def game_menu(ui, pack, st):
    """returns (mode, env) to launch, or None to go back."""
    who = st.get("player", "")
    while True:
        modes = [(k, m["label"], m["note"] + (f". Playing as {who or 'guest'}." if k == "play" else "."))
                 for k, m in pack["modes"].items()]
        modes.insert(1, ("regular", "Watch a regular", "One of the arcade's regulars plays the bot, on your screen."))
        mode = ui.menu(pack["title"], modes)
        if mode is None:
            return None
        if mode == "play":
            bot = character_menu(ui, pack, st)
            if bot is None:
                continue
            env = {"MYSTIC_SPAR_P2": bot}
            if who:
                env["MYSTIC_PLAYER"] = who
            env.update(M.knob_env(st))
            if env.get("MYSTIC_SPAR_READ") == "0":
                env["MYSTIC_SPAR_LEARN"] = ""
            if env.get("MYSTIC_SENSEI") == "1":
                env["MYSTIC_SPAR_ROUNDS"] = "1"
            return "play", env
        if mode == "regular":
            renv = regular_menu(ui, pack, st)
            if renv is None:
                continue
            # your settings too (set length, reasoner, combos), so a watched match is a set that ends, with the
            # same bot you'd face; what the regular brings wins
            env = M.knob_env(st)
            env.update(renv)
            env["MYSTIC_SENSEI"] = ""            # nobody to teach
            return "play", env
        return mode, {}


def read_profile(pid):
    """the profile's data as Python (the file is a plain Lua table)."""
    try:
        t = (M.PLAYERS / f"{pid}.lua").read_text()
    except OSError:
        return None
    t = "\n".join(l for l in t.splitlines() if not l.lstrip().startswith("--"))
    t = t.strip()
    t = t[len("return"):] if t.startswith("return") else t
    t = re.sub(r"\[(\d+)\]\s*=", r'"\1":', t)
    t = re.sub(r'\[("(?:[^"\\]|\\.)*")\]\s*=', r"\1:", t)
    t = re.sub(r"([A-Za-z_]\w*)\s*=", r'"\1":', t)
    t = re.sub(r",(\s*})", r"\1", t)
    try:
        return json.loads(t)
    except ValueError:
        return None


NAMES = {"after_block": "after the bot blocks your string", "wakeup": "when you get up",
         "attack": "attack", "throw": "throw", "jump": "jump", "nothing": "wait", "back": "back off"}


def profile_lines(pid, prof):
    out = []
    h = prof.get("history", {})
    runs = list(h.values()) if isinstance(h, dict) else h
    won = sum(r.get("bot_won", 0) for r in runs)
    lost = sum(r.get("bot_lost", 0) for r in runs)
    out.append(f"{len(runs)} sets on file. You won {lost} rounds, the bot won {won}.")
    reads = prof.get("reads", {})
    for kind in ("after_block", "wakeup"):
        t = reads.get(kind) or {}
        tot = sum(t.values()) or 1
        top = sorted(t.items(), key=lambda kv: -kv[1])
        out.append(f"{NAMES[kind].capitalize()}: " + ", ".join(f"{NAMES.get(k, k)} {100 * v / tot:.0f}%" for k, v in top if v / tot >= 0.05))
    if reads.get("neutral"):
        out.append(f"Jumps: {reads.get('jumps', 0) / (reads['neutral'] / 600 + 1):.1f} per 10 s of neutral.")
    res = prof.get("results", {})
    for kind, opts in res.items():
        scored = [(k, v["s"] / v["n"]) for k, v in opts.items() if v.get("n", 0) >= 3]
        if scored:
            scored.sort(key=lambda kv: -kv[1])
            best, worst = scored[0], scored[-1]
            out.append(f"Against you {NAMES.get(kind, kind)}: {best[0]} works best ({best[1]:+.2f}), "
                       f"{worst[0]} worst ({worst[1]:+.2f}).")
    return out


def guide_menu(ui):
    """How it works: the entries, each with its text and an animated diagram"""
    items = [(e[0], e[1], e[2]) for e in G.ENTRIES]
    i = 0
    while True:
        c = ui.menu("How it works", items, start=i, panel=lambda key, t: None)
        if c is None:
            return
        i = next(n for n, it in enumerate(items) if it[0] == c)
        guide_page(ui, G.ENTRIES[i])


def guide_page(ui, entry):
    key, title, line, paras, kind = entry
    t0 = pygame.time.get_ticks()
    while True:
        for e in ui.inputs():
            if e in ("ok", "back"):
                return
        ui.frame(title, "any button: back")
        y = ui.wrap(line, ui.mid, INK, 52, 140, 640) + 18
        for p in paras:
            y = ui.wrap(p, ui.small, INK, 52, y, 640) + 14
        if kind:
            pygame.draw.rect(ui.screen, PANEL, (740, 140, W - 780, 300), border_radius=10)
            G.draw(pygame, ui.screen, kind, (770, 170, W - 840, 240), (pygame.time.get_ticks() - t0) / 1000, ui.small)
        pygame.display.flip()
        ui.clock.tick(60)


def data_menu(ui):
    while True:
        ps = M.people()
        regs = sorted(p.stem for p in M.PLAYERS.glob("regular-*.lua")) if M.PLAYERS.exists() else []
        items = [(p, p, f"{M.profile_sets(p)} sets.") for p in ps]
        items += [(r, r.replace("regular-", "").capitalize() + " (regular)", f"{M.profile_sets(r)} sets.") for r in regs]
        items += [("__inspect", "Open the full inspector", "Frame data, profiles, regulars, sessions and audits, in your browser.")]
        c = ui.menu("Your data", items)
        if c is None:
            return
        if c == "__inspect":
            M.inspect(True)
            continue
        prof = read_profile(c)
        lines = profile_lines(c, prof) if prof else ["This profile couldn't be read."]
        a = ui.page(c, lines, [("back", "Back", ""), ("forget", "Delete this profile", "Gone for good. The match logs stay on this machine.")])
        if a == "forget" and ui.confirm(f"Delete {c}?", "The bot forgets everything it learned about this player."):
            (M.PLAYERS / f"{c}.lua").unlink(missing_ok=True)
            (M.PLAYERS / f"{c}.reasoner.json").unlink(missing_ok=True)   # and the reasoner's memory of them
            (M.PLAYERS / f"{c}.reasoner-history.json").unlink(missing_ok=True)


def who_menu(ui):
    """returns a profile id, "" for guest, or None for back."""
    while True:
        items = [(p, p, f"Your profile: {M.profile_sets(p)} sets so far. The bot starts from what it knows about you.")
                 for p in M.people()]
        items += [("__new", "New player", "Make a profile. It asks first, and you can delete it any time."),
                  ("__guest", "Guest", "No profile. The match log still stays on this machine.")]
        w = ui.menu("Who's playing?", items)
        if w is None:
            return None
        if w == "__guest":
            return ""
        if w == "__new":
            name = ui.letters("Your name")
            if not name:
                continue
            pid = M.safe_id(name)
            if not pid:
                continue
            if not ui.confirm(f"{name}: okay to remember you?", M.CONSENT):
                return ""
            M.PLAYERS.mkdir(parents=True, exist_ok=True)
            return pid
        return w


def character_menu(ui, pack, st):
    chars = pack["characters"]
    last = st.get("bot")
    items = sorted(chars.items(), key=lambda kv: kv[1])
    if last in chars:
        items = [(last, chars[last])] + [o for o in items if o[0] != last]
    c = ui.menu("The bot plays", [(cid, name, ("Last time. " if cid == last else "") + pack["graded"].get(cid, ""))
                                  for cid, name in items])
    if c:
        st["bot"] = c
    return c


def regular_menu(ui, pack, st):
    import regulars as R
    regs, rost = R.load_regulars(), R.roster()
    z = R.zscores(rost)
    items = []
    for name, reg in regs.items():
        main = R.ranked(reg, rost, z)[0][1]
        items.append((name, name, f"{reg['blurb']} Mains {rost[main]['name']}."))
    pics = {name: str(M.REPO / reg["portrait"]) for name, reg in regs.items() if reg.get("portrait")}
    name = ui.menu("Watch a regular", items, side=lambda k: pics.get(k))
    if not name:
        return None
    bot = character_menu(ui, pack, st)
    if not bot:
        return None
    reg = regs[name]
    rstate = R.state(name)
    chara, why = R.pick(reg, int(bot), rost, z, rstate, random.Random(reg["seed"] * 7919 + len(rstate["sets"])))
    warm = ui.menu(f"{name} brings {rost[chara]['name']}", [
        ("warm", "Warm", f"{why}. The bot starts from its profile of {name}."),
        ("cold", "Cold", f"{why}. The bot starts fresh (it still records the set).")])
    if not warm:
        return None
    return {"MYSTIC_SPAR_SELFTEST": "1", "MYSTIC_P1_CHARA": str(chara), "MYSTIC_P1_REGULAR": name,
            "MYSTIC_P1_STYLE": R.style_env(reg, pack["id"]),
            "MYSTIC_P1_SEED": str(reg["seed"] + len(rstate["sets"])), "MYSTIC_P1_LEVEL": str(reg.get("level", 0.6)),
            "MYSTIC_PLAYER": f"regular-{name.lower()}", "MYSTIC_PLAYER_COLD": "1" if warm == "cold" else "",
            "MYSTIC_SPAR_P2": bot}


if __name__ == "__main__":
    run()
