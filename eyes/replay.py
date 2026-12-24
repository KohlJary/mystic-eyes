"""Stream a recorded watcher log over the live socket at game speed, as if the game were running.

    python -m eyes.replay LOG.jsonl [--speed 1.0] [--port 47243] [--start FRAME]
"""
from __future__ import annotations

import argparse
import socket
import sys
import time

from eyes.stream import DEFAULT_PORT


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--start", type=int, default=0, help="skip this many frame lines")
    a = ap.parse_args(argv)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    period = 1 / (60 * a.speed)
    nxt = time.perf_counter()
    with open(a.log, "rb") as f:
        for i, line in enumerate(f):
            if i and i <= a.start:
                continue
            sock.sendto(line.rstrip(b"\n"), ("127.0.0.1", a.port))
            nxt += period
            delay = nxt - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
