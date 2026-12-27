"""Film the fast lab's combos straight off the core, for the crusty video: no Fightcade, no display, no game audio.

    python tools/fastlab/reel.py record <game> <chara> [--p2 <id>] [--top 3]

Takes the character's fast-lab results (games/<game>/mystic-watch/combos-<chara>-fast-generic.json), picks the
nastiest few (distinct openers and enders where it can), replays each from the close state at the middle of its
window, and pipes the frames to ffmpeg. Clips and a list of what each one shows go to
~/Videos/mystic-eyes/crusty-<game>/takes/; footage never goes in the repo. tools/crusty_video.py cut-fast <game>
cuts them. One core per process: one character per run.
"""
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lab as L  # noqa: E402

OUT = pathlib.Path.home() / "Videos" / "mystic-eyes"


def pick(res, top):
    """the hardest-hitting combos, preferring a new opener or ender each time (a reel of one string is boring)"""
    rows = [r for r in res if r["frames"]]
    rows.sort(key=lambda r: -max(r["dmg"]))
    out, used = [], set()
    for r in rows:
        if r["prefix"] in used or r["b"] in used:
            continue
        out.append(r)
        used |= {r["prefix"], r["b"]}
        if len(out) == top:
            break
    for r in rows:                                   # not enough variety: fill with the next best
        if len(out) == top:
            break
        if r not in out:
            out.append(r)
    return out


def film(lab, row, path):
    ks = row["frames"]
    k = ks[len(ks) // 2]                              # the middle of the window: the safest timing to show
    names = [n[0] for n in L.parse(row["prefix"] + ">" + row["b"])]
    starts = [n[1] for n in L.parse(row["prefix"])]
    frames = []
    step = lab.step

    def filmed(c1=None, c2=None):
        step(c1, c2)
        frames.append(lab.core.frame)
    lab.core.keep_frame = True
    lab.load()
    for _ in range(20):                               # a breath of neutral before the first button
        filmed()
    lab.step = filmed
    try:
        good, dmg = lab.chain_test(names, starts + [k], "hit", False)
    finally:
        lab.step = step
    for _ in range(40):                               # and after, so the last hit lands on screen
        filmed()
    raw, w, h, pitch = frames[0]
    fmt = "rgb565le" if lab.core.pixfmt == 2 else "bgra" if lab.core.pixfmt == 1 else "rgb555le"
    bpp = 4 if lab.core.pixfmt == 1 else 2
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", fmt,
                          "-s", f"{pitch // bpp}x{h}", "-r", "60", "-i", "-", "-vf", f"crop={w}:{h}:0:0,format=yuv420p",
                          "-c:v", "libx264", "-crf", "16", str(path)], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f[0])
    p.stdin.close()
    p.wait()
    return good, dmg, k


def main(a):
    if len(a) < 3 or a[0] != "record":
        print(__doc__); return
    game, chara = a[1], int(a[2])
    p2 = int(a[a.index("--p2") + 1]) if "--p2" in a else None
    top = int(a[a.index("--top") + 1]) if "--top" in a else 3
    W = L.REPO / "games" / game / "mystic-watch"
    res = json.load(open(W / f"combos-{chara}-fast-generic.json"))
    pairs_found = sum(1 for r in res["combos"] if r["frames"])
    if (W / f"combos-{chara}-fast-chain3.json").exists():       # three-hit strings first in line when they hit harder
        res["combos"] += json.load(open(W / f"combos-{chara}-fast-chain3.json"))["combos"]
    p2 = res.get("p2_chara") if p2 is None else p2
    lab = L.ReplayLab(L.load_profile(game), chara, p2)
    takes = OUT / f"crusty-{game}" / "takes"
    takes.mkdir(parents=True, exist_ok=True)
    shown = []
    for i, row in enumerate(pick(res["combos"], top)):
        path = takes / f"clip-{chara}-{i}.mp4"
        good, dmg, k = film(lab, row, path)
        if not good:
            print(f"{chara}: {row['prefix']} > {row['b']} @{k} didn't combo on replay; dropped")
            path.unlink(missing_ok=True)
            continue
        shown.append({"clip": path.name, "a": row["prefix"], "b": row["b"], "k": k, "dmg": dmg,
                      "window": len(row["frames"])})
    found = sum(1 for r in res["combos"] if r["frames"])          # pairs and chains
    json.dump({"game": game, "chara": chara, "p2": p2, "found": found, "shown": shown},
              open(takes / f"shown-{chara}.json", "w"), indent=1)
    print(f"{game} {chara}: filmed {len(shown)} ({', '.join(str(s['dmg']) for s in shown)} dmg) -> {takes}")


if __name__ == "__main__":
    main(sys.argv[1:])
