"""Generate regulars' portraits with a local ComfyUI (flux1-schnell). Placeholders: to be revisited.

usage: python tools/portraits.py [--server http://127.0.0.1:8188] [--n 2] [name ...]
Prompts come from knowledge/sfiii3/regulars.json (bio.portrait_prompt). Output: assets/regulars/<name>-<k>.png
"""
import json, pathlib, sys, time, urllib.request, urllib.parse

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "assets" / "regulars"


def graph(prompt, seed, prefix):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "flux1-schnell-fp8.safetensors"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["1", 1]}},
        "4": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 832, "height": 1024, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
              "latent_image": ["4", 0], "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler",
              "scheduler": "simple", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": prefix}},
    }


def call(server, path, data=None):
    req = urllib.request.Request(server + path, data=json.dumps(data).encode() if data else None,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=60).read()


def main(argv):
    server, n = "http://127.0.0.1:8188", 2
    if "--server" in argv:
        server = argv[argv.index("--server") + 1]
    if "--n" in argv:
        n = int(argv[argv.index("--n") + 1])
    names = [a for a in argv if not a.startswith("--") and a not in (server, str(n))]
    regs = json.loads((REPO / "knowledge/sfiii3/regulars.json").read_text())["regulars"]
    OUT.mkdir(parents=True, exist_ok=True)
    for r in regs:
        if names and r["name"] not in names:
            continue
        for k in range(n):
            seed = r["seed"] * 31 + k
            pid = json.loads(call(server, "/prompt", {"prompt": graph(r["bio"]["portrait_prompt"], seed,
                                                                      f"mystic-{r['name'].lower()}")}))["prompt_id"]
            while True:
                h = json.loads(call(server, f"/history/{pid}"))
                if pid in h:
                    break
                time.sleep(1)
            img = next(iter(h[pid]["outputs"].values()))["images"][0]
            q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
            dst = OUT / f"{r['name'].lower()}-{k + 1}.png"
            dst.write_bytes(call(server, "/view?" + q))
            print(f"{r['name']} {k + 1}: {dst.relative_to(REPO)} (seed {seed})")


if __name__ == "__main__":
    main(sys.argv[1:])
