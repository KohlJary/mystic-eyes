"""See-through, click-through overlay pinned to the game window, fed by the live stream.

    python -m sensei.overlay [--title "MELTY BLOOD"] [--port 47243]

Game-agnostic: it follows any window whose title matches and draws whatever the stream says.
Needs a compositor (picom) for transparency.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from eyes.stream import DEFAULT_PORT, drain, open_socket
from sensei.inputs import InputTracker


def find_window(title: str) -> QRect | None:
    """The largest visible window whose title contains `title` (skips the game's small launcher dialogs)."""
    try:
        ids = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", title],
                             capture_output=True, text=True, timeout=2).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return None
    best = None
    for wid in ids:
        out = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid],
                             capture_output=True, text=True, timeout=2).stdout
        g = dict(line.split("=", 1) for line in out.split() if "=" in line)
        try:
            r = QRect(int(g["X"]), int(g["Y"]), int(g["WIDTH"]), int(g["HEIGHT"]))
        except (KeyError, ValueError):
            continue
        if r.width() >= 320 and (best is None or r.width() * r.height() > best.width() * best.height()):
            best = r
    return best


class Overlay(QWidget):
    def __init__(self, title: str, port: int):
        super().__init__()
        self.title = title
        self.sock = open_socket(port)
        self.tracker = InputTracker()
        self.last = None
        self.callout = ""
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowTransparentForInput | Qt.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(640, 480)
        t = QTimer(self); t.timeout.connect(self.tick); t.start(16)
        f = QTimer(self); f.timeout.connect(self.follow); f.start(500)
        self.follow()

    def follow(self):
        r = find_window(self.title)
        if r is None:
            self.hide()
            return
        if self.geometry() != r:
            self.setGeometry(r)
        if not self.isVisible():
            self.show()

    def tick(self):
        frames = drain(self.sock)
        for fr in frames:
            if "t" in fr and fr.get("intro") == 0:
                self.tracker.feed(fr)
                self.last = fr
        if frames:
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.height() / 480  # scale with the game window
        mono = QFont("DejaVu Sans Mono", max(7, int(9 * s)), QFont.Bold)
        p.setFont(mono)
        # input history, left edge, newest on top
        x, y, lh = int(6 * s), int(70 * s), int(13 * s)
        p.fillRect(0, y - lh, int(78 * s), lh * (len(self.tracker.history) + 1), QColor(0, 0, 0, 110))
        for n, held in reversed(self.tracker.history):
            p.setPen(QColor(255, 255, 255, 230))
            p.drawText(x, y, f"{min(held, 99):>2} {n}")
            y += lh
        # press rate and shields, bottom left
        p.fillRect(0, self.height() - int(42 * s), int(120 * s), int(42 * s), QColor(0, 0, 0, 140))
        rate = self.tracker.presses_per_sec()
        p.setPen(QColor(255, 210, 90) if rate > 2.5 else QColor(255, 255, 255, 220))
        p.drawText(int(6 * s), self.height() - int(28 * s), f"buttons/s {rate:4.1f}")
        p.setPen(QColor(120, 200, 255))
        p.drawText(int(6 * s), self.height() - int(14 * s), f"shields   {self.tracker.shields_round}")
        if self.callout:
            p.setFont(QFont("DejaVu Sans", max(9, int(14 * s)), QFont.Bold))
            p.setPen(QColor(255, 255, 255))
            p.drawText(self.rect().adjusted(0, int(60 * s), 0, 0), Qt.AlignHCenter | Qt.AlignTop, self.callout)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="MELTY BLOOD")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    a = ap.parse_args(argv)
    app = QApplication(sys.argv[:1])
    w = Overlay(a.title, a.port)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
