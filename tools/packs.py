"""Game packs, versioned: build one into a zip, list what's installed and what the index offers, download and install.

A pack is a game's folder (games/<id>/: pack.json, its scripts, its fast-lab profile) and its knowledge
(knowledge/<id>/: frame data, combos, profiles of the cast). No ROM, no art, no savestates, no player data: the
local folders (mystic-watch/) and anything git ignores stay out. The version is pack.json's "version".

    python tools/packs.py build <id>                 dist/<id>-pack-<version>.zip, and dist/packs-index.json
    python tools/packs.py list [--index URL]         installed vs available
    python tools/packs.py install <id|zip|url> [--index URL]

The index is a small JSON (id, title, version, file, sha256, size per pack) published next to the zips. The default
is the project's GitHub releases; MYSTIC_PACK_INDEX or --index points elsewhere (a file path or URL), which is how
it's tested before anything is published. Installing checks the zip's sha256 against the index and every file's
against the zip's manifest, refuses any path outside games/<id>/ and knowledge/<id>/, and moves what it replaces to
local/pack-backup/ first. A pack holds Lua the emulator runs, so only install from an index you trust.
"""
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

REPO = pathlib.Path(__file__).resolve().parents[1]
DIST = REPO / "dist"
BACKUP = REPO / "local" / "pack-backup"
DEFAULT_INDEX = "https://github.com/KohlJary/mystic-eyes/releases/latest/download/packs-index.json"
MANIFEST = "pack-manifest.json"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def vkey(v):
    return tuple(int(x) if x.isdigit() else 0 for x in str(v).split("."))


# ---- installed
def installed():
    out = {}
    for p in sorted((REPO / "games").glob("*/pack.json")):
        d = json.loads(p.read_text())
        out[d.get("id", p.parent.name)] = {"title": d.get("title", p.parent.name), "version": d.get("version", "0")}
    return out


# ---- build
def pack_files(gid):
    """the tracked files of games/<id>/ and knowledge/<id>/ (git decides: ignored and local files never ship)"""
    roots = [f"games/{gid}", f"knowledge/{gid}"]
    r = subprocess.run(["git", "ls-files", "-z", *roots], cwd=REPO, capture_output=True, check=True)
    files = [f for f in r.stdout.decode().split("\0") if f]
    bad = [f for f in files if "/mystic-watch/" in f or f.endswith((".zip", ".fs", ".state", ".nv"))]
    if bad:
        raise SystemExit(f"refusing to pack local files: {bad[:5]}")
    return sorted(files)


def build(gid):
    pj = REPO / "games" / gid / "pack.json"
    if not pj.exists():
        raise SystemExit(f"no games/{gid}/pack.json")
    meta = json.loads(pj.read_text())
    ver = meta.get("version")
    if not ver:
        raise SystemExit(f"games/{gid}/pack.json has no version")
    files = pack_files(gid)
    manifest = {"id": gid, "title": meta.get("title", gid), "version": ver, "built": time.strftime("%Y-%m-%d"),
                "files": {f: sha((REPO / f).read_bytes()) for f in files}}
    DIST.mkdir(exist_ok=True)
    name = f"{gid}-pack-{ver}.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            info = zipfile.ZipInfo(f, (2026, 1, 1, 0, 0, 0))         # fixed times: same files, same zip
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, (REPO / f).read_bytes())
        z.writestr(zipfile.ZipInfo(MANIFEST, (2026, 1, 1, 0, 0, 0)), json.dumps(manifest, indent=1))
    data = buf.getvalue()
    (DIST / name).write_bytes(data)
    idx_path = DIST / "packs-index.json"
    idx = json.loads(idx_path.read_text()) if idx_path.exists() else {"packs": []}
    idx["packs"] = [p for p in idx["packs"] if p["id"] != gid] + [
        {"id": gid, "title": manifest["title"], "version": ver, "file": name, "sha256": sha(data), "size": len(data)}]
    idx["packs"].sort(key=lambda p: p["id"])
    idx_path.write_text(json.dumps(idx, indent=1) + "\n")
    print(f"{name}: {len(files)} files, {len(data) // 1024} KiB -> {DIST / name}")
    return DIST / name


# ---- fetch
def fetch(src):
    """bytes from a URL or a local path"""
    if "://" in src and not src.startswith("file://"):
        req = urllib.request.Request(src, headers={"User-Agent": "mystic-eyes-launcher"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    return pathlib.Path(src.removeprefix("file://")).read_bytes()


def index_url(arg=None):
    return arg or os.environ.get("MYSTIC_PACK_INDEX") or DEFAULT_INDEX


def available(url=None):
    """(the index's packs, None) or ([], why it couldn't be read)"""
    url = index_url(url)
    try:
        idx = json.loads(fetch(url))
    except Exception as e:
        return [], f"couldn't read the pack index ({type(e).__name__})"
    base = url.rsplit("/", 1)[0]
    for p in idx.get("packs", []):
        p["url"] = p["file"] if "://" in p["file"] else f"{base}/{p['file']}"
    return idx.get("packs", []), None


def status(url=None):
    """one row per game, installed or offered: id, title, installed version, available version, what to do"""
    have, (offer, err) = installed(), available(url)
    rows = {}
    for gid, h in have.items():
        rows[gid] = {"id": gid, "title": h["title"], "have": h["version"], "offer": None, "pack": None}
    for p in offer:
        r = rows.setdefault(p["id"], {"id": p["id"], "title": p["title"], "have": None, "offer": None, "pack": None})
        r["offer"], r["pack"] = p["version"], p
    for r in rows.values():
        r["action"] = ("install" if r["offer"] and not r["have"] else
                       "update" if r["offer"] and vkey(r["offer"]) > vkey(r["have"]) else "")
    return sorted(rows.values(), key=lambda r: r["title"]), err


# ---- install
def install_bytes(data, want_sha=None, want_id=None):
    if want_sha and sha(data) != want_sha:
        raise ValueError("the download doesn't match the index's checksum")
    z = zipfile.ZipFile(io.BytesIO(data))
    man = json.loads(z.read(MANIFEST))
    gid = man["id"]
    if want_id and gid != want_id:
        raise ValueError(f"the zip is pack {gid}, not {want_id}")
    if not gid.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"bad pack id {gid!r}")
    roots = (f"games/{gid}/", f"knowledge/{gid}/")
    names = [n for n in z.namelist() if n != MANIFEST]
    for n in names:
        p = pathlib.PurePosixPath(n)
        if p.is_absolute() or ".." in p.parts or not n.startswith(roots) or "/mystic-watch/" in n:
            raise ValueError(f"the pack has a file outside its folders: {n}")
        if n not in man["files"] or sha(z.read(n)) != man["files"][n]:
            raise ValueError(f"{n} doesn't match the pack's manifest")
    if set(man["files"]) != set(names):
        raise ValueError("the pack's manifest and its files disagree")
    old = installed().get(gid, {}).get("version")
    if old:                                   # keep what it replaces (local/ is git-ignored)
        dest = BACKUP / f"{gid}-{old}-{time.strftime('%Y%m%d-%H%M%S')}"
        for root in roots:
            src = REPO / root
            if src.exists():
                shutil.copytree(src, dest / root, ignore=shutil.ignore_patterns("mystic-watch"))
    for n in names:
        out = REPO / n
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(z.read(n))
    return man, old


def install(what, url=None):
    if what.endswith(".zip"):
        return install_bytes(fetch(what))
    offer, err = available(url)
    if err:
        raise ValueError(err)
    p = next((p for p in offer if p["id"] == what), None)
    if not p:
        raise ValueError(f"the index has no pack {what}")
    return install_bytes(fetch(p["url"]), p["sha256"], what)


def main(a):
    url = a[a.index("--index") + 1] if "--index" in a else None
    if a and a[0] == "build":
        for gid in a[1:]:
            if not gid.startswith("--"):
                build(gid)
    elif a and a[0] == "list":
        rows, err = status(url)
        if err:
            print(err)
        for r in rows:
            print(f"{r['title']:<40} installed {r['have'] or '-':<8} available {r['offer'] or '-':<8} {r['action']}")
    elif a and a[0] == "install":
        man, old = install(a[1], url)
        print(f"installed {man['title']} {man['version']}" + (f" (was {old}; kept in {BACKUP})" if old else ""))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
