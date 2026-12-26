"""Read and route a menuscan map (games/common/menuscan.lua). Local only: Tesseract for text, a small local model
(Ollama, default qwen3:8b) to label each screen. No frontier model.

usage: python tools/menuscan.py read <menuscan-*.json>            PNGs + OCR + labels -> <json>-read.json
       python tools/menuscan.py route <menuscan-*-read.json> <goal> shortest input path from screen 1 to the first
                                                                   screen whose label matches <goal> (e.g. "round")
"""
import collections
import json
import pathlib
import struct
import subprocess
import sys
import urllib.request

MODEL = "qwen3:8b"
LABELS = ["title or attract", "insert coin / press start", "mode select", "character select", "super/option select",
          "loading or versus splash", "round in progress", "continue / game over", "settings or test menu", "other"]


def gd_to_png(gd, png):
    from PIL import Image
    b = pathlib.Path(gd).read_bytes()
    sig, w, h = struct.unpack(">HHH", b[:6])
    if sig != 0xFFFE:
        raise ValueError(f"{gd}: not a truecolor gd image")
    off = 6 + 1 + 4
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            argb = struct.unpack(">I", b[off:off + 4])[0]
            off += 4
            px[x, y] = ((argb >> 16) & 255, (argb >> 8) & 255, argb & 255)
    img.resize((w * 3, h * 3)).save(png)          # upscaled: Tesseract reads small arcade fonts better


def ocr(png):
    r = subprocess.run(["tesseract", str(png), "-", "--psm", "11"], capture_output=True, text=True)
    return " ".join(r.stdout.split())


def label(text):
    prompt = (f"An arcade fighting game's screen shows this OCR text (may be garbled or empty): \"{text}\"\n"
              f"Which one of these is it most likely? {LABELS}\nAnswer with the label only. /no_think")
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"model": MODEL, "prompt": prompt, "stream": False,
                                                  "options": {"temperature": 0}}).encode())
    out = json.loads(urllib.request.urlopen(req, timeout=120).read())["response"]
    out = out.split("</think>")[-1].strip().strip('"').lower()
    return next((l for l in LABELS if l in out), "other")


def read(path):
    p = pathlib.Path(path)
    m = json.loads(p.read_text())
    for s in m["screens"]:
        gd = p.parent / s["shot"]
        png = gd.with_suffix(".png")
        try:
            gd_to_png(gd, png)
            s["png"], s["text"] = png.name, ocr(png)
        except Exception as e:
            s["png"], s["text"] = None, ""
            print(f"screen {s['id']}: {e}", file=sys.stderr)
        s["label"] = label(s["text"])
        print(f"screen {s['id']:3}: {s['label']:28} | {s['text'][:70]}")
    out = p.with_name(p.stem + "-read.json")
    out.write_text(json.dumps(m, indent=1))
    print("wrote", out)


def route(path, goal):
    m = json.loads(pathlib.Path(path).read_text())
    lab = {s["id"]: s.get("label", "") for s in m["screens"]}
    adj = collections.defaultdict(list)
    for e in m["edges"]:
        if e["to"] != e["from"]:
            adj[e["from"]].append((e["input"], e["to"]))
    prev, q = {1: None}, collections.deque([1])
    while q:
        n = q.popleft()
        if goal in lab[n]:
            path_ = []
            while prev[n]:
                inp, n0 = prev[n]
                path_.append(inp)
                n = n0
            print(" -> ".join(reversed(path_)) or "(already there)")
            return list(reversed(path_))
        for inp, to in adj[n]:
            if to not in prev:
                prev[to] = (inp, n)
                q.append(to)
    print(f"no screen labelled like '{goal}' is reachable")
    return None


if __name__ == "__main__":
    {"read": lambda: read(sys.argv[2]), "route": lambda: route(sys.argv[2], sys.argv[3])}[sys.argv[1]]()
