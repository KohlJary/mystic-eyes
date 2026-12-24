"""Turn raw frames into the things the overlay shows. Pure functions, so they can be tested without a game."""
from __future__ import annotations

from collections import deque

BUTTONS = (("A", 0x10), ("B", 0x20), ("C", 0x08), ("D", 0x04), ("E", 0x80))
MIRROR = {1: 3, 3: 1, 4: 6, 6: 4, 7: 9, 9: 7}


def relative_dir(player: dict) -> int:
    """Numpad direction relative to facing (6 = forward). face 0 = facing right (checked against positions)."""
    d = player["dir"] or 5
    return MIRROR.get(d, d) if player["face"] == 1 else d


def notation(player: dict) -> str:
    btns = "".join(name for name, bit in BUTTONS if player["btn"] & bit)
    d = relative_dir(player)
    if d == 5:
        return btns or "5"  # standing button reads plain "B"; bare "5" is neutral
    return f"{d}{btns}"


class InputTracker:
    """Input history (one entry per change, with how many frames it was held), press rate and shield count."""

    def __init__(self, history: int = 18, rate_window: int = 300):
        self.history: deque[list] = deque(maxlen=history)  # [notation, frames held]
        self.presses: deque[int] = deque()  # frame times of button presses
        self.rate_window = rate_window
        self.prev_btn = 0
        self.shields_round = 0
        self.round_key = None
        self.after_neutral = False

    def feed(self, frame: dict, who: str = "p1") -> None:
        p = frame[who]
        key = (frame["round"], frame["wins"][0], frame["wins"][1])
        if key != self.round_key:
            self.round_key, self.shields_round = key, 0
        n = notation(p)
        if n == "5":
            # neutral isn't shown, but it separates presses: 2B, release, 2B stays two entries
            self.after_neutral = True
        elif self.history and self.history[-1][0] == n and not self.after_neutral:
            self.history[-1][1] += 1
        else:
            self.history.append([n, 1])
            self.after_neutral = False
        new = p["btn"] & ~self.prev_btn
        self.prev_btn = p["btn"]
        t = frame["t"]
        for _, bit in BUTTONS:
            if new & bit:
                self.presses.append(t)
        if new & 0x04:
            self.shields_round += 1
        while self.presses and t - self.presses[0] > self.rate_window:
            self.presses.popleft()

    def presses_per_sec(self) -> float:
        return len(self.presses) / (self.rate_window / 60)
