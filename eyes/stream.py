"""Live frame stream from the watcher DLL: one JSON line per UDP datagram on 127.0.0.1:47243."""
from __future__ import annotations

import json
import socket

DEFAULT_PORT = 47243


def open_socket(port: int = DEFAULT_PORT) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.setblocking(False)
    return s


def drain(sock: socket.socket) -> list[dict]:
    """Every frame that has arrived since the last call (non-blocking)."""
    out = []
    while True:
        try:
            data = sock.recv(65536)
        except BlockingIOError:
            return out
        try:
            out.append(json.loads(data))
        except json.JSONDecodeError:
            pass
