"""The Mystic Eyes launcher: a menu you drive with a stick, a pad or a keyboard, before any game starts.

Game-neutral: the games come from games/*/pack.json, so a new game is a new pack, not new launcher code. Everything
it shows and does comes from tools/mystic.py (profiles, consent, regulars, settings, the launch itself); this file is
only the screens and the input.

Controls: stick or d-pad to move, left/right to change a setting, any button but the second to confirm (LP, A, or
Enter), the second button to go back (LK, B, or Esc). F11 toggles fullscreen.

usage: python tools/launcher.py            (scripts/mystic --pad does the same)
"""
import os
import pathlib
import random
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mystic as M  # noqa: E402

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

    def events(self):
        out, now = [], pygame.time.get_ticks() / 1000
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
                out.append("back" if e.button == 1 else "ok")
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

    def menu(self, title, items, start=0, side=None):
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
            self.frame(title, "stick: move    LP / A / Enter: choose    LK / B / Esc: back    F11: fullscreen")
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
            self.frame("Settings", "stick up/down: pick    left/right: change    LP / A on GO: play    LK / B: back")
            for r, row in enumerate(rows):
                y = 140 + r * 46
                sel = r == i
                if sel:
                    pygame.draw.rect(self.screen, PANEL, (30, y - 6, W - 60, 42), border_radius=6)
                    pygame.draw.rect(self.screen, RED, (30, y - 6, 6, 42))
                if row is None:
                    self.text("GO", self.mid, RED if sel else INK, 52, y)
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
            self.frame(title, "stick: pick a letter    LP / A: enter it    LK / B: delete    OK when done")
            self.text(name + "_", self.big, RED, 52, 150)
            for k, c in enumerate(LETTERS):
                x, y = 52 + (k % cols) * 92, 260 + (k // cols) * 72
                sel = k == i
                pygame.draw.rect(self.screen, PANEL if not sel else RED, (x, y, 80, 60), border_radius=6)
                self.text(c, self.mid if len(c) == 1 else self.small, INK, x + 40, y + (14 if len(c) == 1 else 20), center=True)
            pygame.display.flip()
            self.clock.tick(60)

    def confirm(self, title, body):
        """a yes/no screen. Returns True for yes."""
        return self.menu(title, [("yes", "Yes", body), ("no", "No", body)]) == "yes"


def run():
    ui = UI()
    ps = M.packs()
    rom_dir, sets = M.find_romset.find()
    while True:
        games = []
        for p in ps:
            have = [s for s in p["romsets"] if s in sets]
            note = (f"{len(M.knowledge_status(p))} characters labbed." if have else
                    f"No {'/'.join(p['romsets'])} romset found. Mystic Eyes never downloads games: set it up in Fightcade.")
            games.append((p["id"], p["title"], note))
        g = ui.menu("Pick a game", games)
        if g is None:
            pygame.quit()
            return
        pack = next(p for p in ps if p["id"] == g)
        if not any(s in sets for s in pack["romsets"]):
            continue
        env = game_menu(ui, pack)
        if env is not None:
            mode, env = env
            pygame.quit()
            M.launch(pack, mode, env)   # replaces this process with the game
            return


def game_menu(ui, pack):
    """returns (mode, env) to launch, or None to go back to the game list."""
    st = M.load_settings()
    while True:
        modes = [(k, m["label"], m["note"]) for k, m in pack["modes"].items()]
        modes.insert(1, ("regular", "Watch a regular", "One of the arcade's regulars plays the bot, on your screen."))
        mode = ui.menu(pack["title"], modes)
        if mode is None:
            return None
        env = {}
        if mode == "play":
            who = who_menu(ui)
            if who is None:
                continue
            if who:
                env["MYSTIC_PLAYER"] = who
            bot = character_menu(ui, pack, st)
            if bot is None:
                continue
            env["MYSTIC_SPAR_P2"] = bot
            s = ui.settings(st)
            if s is None:
                continue
            env.update(M.knob_env(s))
            if env.get("MYSTIC_SPAR_READ") == "0":
                env["MYSTIC_SPAR_LEARN"] = ""
            if env.get("MYSTIC_SENSEI") == "1":
                env["MYSTIC_SPAR_ROUNDS"] = "1"
            M.save_settings(s)
            return "play", env
        if mode == "regular":
            renv = regular_menu(ui, pack, st)
            if renv is None:
                continue
            M.save_settings(st)
            return "play", renv
        return mode, env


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
