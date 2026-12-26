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

MODEL = "qwen3:8b"          # text-only fallback
VISION = "qwen2.5vl:7b"     # labels the screenshot itself; local, via Ollama
LABELS = ["title or attract", "insert coin / press start", "mode select", "character select", "super/option select",
          "loading or versus splash", "round in progress", "continue / game over", "settings or test menu", "other"]


GUIDE = "\n".join(f"- {k}: {v}" for k, v in {
    "title or attract": "logos, the title screen, intros, story or demo footage, high scores",
    "insert coin / press start": "a prompt to insert a coin or press start, with no menu",
    "mode select": "a menu of game modes (1 player, versus, practice, options)",
    "character select": "a grid or row of fighters to pick from, often a big portrait of the highlighted one",
    "super/option select": "after picking a fighter: choosing a super art, move set, color or other option",
    "loading or versus splash": "announces the matchup or stage before a fight (names, flags, VS, FIRST STAGE)",
    "round in progress": "two fighters on a stage mid-fight, with life bars at the top; not a select screen",
    "continue / game over": "continue countdown, game over, results",
    "settings or test menu": "options, configuration, test or service menus",
    "other": "anything else",
}.items())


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


def _tess_env():
    """Use ~/.local/share/tessdata when the system has no English data (no root needed to add it there)."""
    import os
    env = dict(os.environ)
    home = pathlib.Path.home() / ".local/share/tessdata"
    if "TESSDATA_PREFIX" not in env and not pathlib.Path("/usr/share/tessdata/eng.traineddata").exists() \
            and (home / "eng.traineddata").exists():
        env["TESSDATA_PREFIX"] = str(home)
    return env


def ocr(png):
    r = subprocess.run(["tesseract", str(png), "-", "--psm", "11"], capture_output=True, text=True, env=_tess_env())
    if r.returncode != 0:
        raise RuntimeError(f"tesseract failed on {png}: {r.stderr.strip()[:200]}")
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


def label_image(png, text):
    """Ask the local vision model which screen this is, with the OCR text as a hint. None if unavailable."""
    import base64
    from PIL import Image
    import io
    im = Image.open(png).convert("RGB").resize((384, 224))
    buf = io.BytesIO(); im.save(buf, "PNG")
    prompt = (f"This is a screenshot from a video game (a fighting game). OCR read this text from it, possibly garbled: "
              f"\"{text[:300]}\"\nWhich one of these screens is it?\n{GUIDE}\nAnswer with the label only.")
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"model": VISION, "prompt": prompt, "stream": False,
                                                  "images": [base64.b64encode(buf.getvalue()).decode()],
                                                  "options": {"temperature": 0}}).encode())
    try:
        out = json.loads(urllib.request.urlopen(req, timeout=300).read())["response"].strip().strip('"').lower()
    except Exception as e:
        print(f"vision model unavailable ({e}); falling back to text", file=sys.stderr)
        return None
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
        if not s["png"]:
            s["label"], s["by"] = "unknown", "none"
        else:
            v = label_image(p.parent / s["png"], s["text"])
            if v:
                s["label"], s["by"] = v, VISION
            elif s["text"].strip():
                s["label"], s["by"] = label(s["text"]), MODEL
            else:
                s["label"], s["by"] = "unknown", "none"   # no picture model and no text: don't guess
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
            adj[e["from"]].append((e["input"], e["to"], e.get("frames")))
    prev, q = {1: None}, collections.deque([1])
    while q:
        n = q.popleft()
        if goal in lab[n]:
            path_, end = [], n
            while prev[n]:
                inp, n0, fr = prev[n]
                path_.append((inp, fr))
                n = n0
            path_.reverse()
            print(" -> ".join(f"{i}" for i, _ in path_) or "(already there)", f"(ends at screen {end})")
            if all(fr is not None for _, fr in path_):
                replay = ",".join([f"boot:{m.get('boot_frames', m.get('settle', 90))}"] + [f"{i}:{fr}" for i, fr in path_])
                print("MYSTIC_ROUTE=" + replay)
            return path_
        for inp, to, fr in adj[n]:
            if to not in prev:
                prev[to] = (inp, n, fr)
                q.append(to)
    print(f"no screen labelled like '{goal}' is reachable")
    return None


if __name__ == "__main__":
    {"read": lambda: read(sys.argv[2]), "route": lambda: route(sys.argv[2], sys.argv[3])}[sys.argv[1]]()
