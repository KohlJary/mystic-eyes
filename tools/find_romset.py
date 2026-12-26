"""Find the player's own Fightcade FBNeo romset and report which supported games are present.

usage: python tools/find_romset.py            (prints the folder and the supported sets found)
Looks, in order: $MYSTIC_ROMS; Fightcade's Flatpak data folder; a plain Linux or Windows Fightcade install; the
ROM paths FBNeo itself is configured with. It only reports paths. It never copies, moves or downloads anything:
the romset is always the player's own.
"""
import os
import pathlib
import sys

SUPPORTED = {"sfiii3nr1": "Street Fighter III: 3rd Strike (Fightcade's set)", "sfiii3": "Street Fighter III: 3rd Strike"}


def fightcade_roots(home: pathlib.Path, env: dict) -> list[pathlib.Path]:
    roots = [home / ".var/app/com.fightcade.Fightcade/data",          # Flathub build
             home / "Fightcade", home / ".local/share/Fightcade", pathlib.Path("/opt/fightcade")]
    for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "ProgramFiles", "ProgramFiles(x86)"):
        if env.get(k):
            roots.append(pathlib.Path(env[k]) / "Fightcade")
    return roots


def candidates(home: pathlib.Path, env: dict) -> list[pathlib.Path]:
    out = []
    if env.get("MYSTIC_ROMS"):
        out.append(pathlib.Path(env["MYSTIC_ROMS"]))
    for r in fightcade_roots(home, env):
        out += [r / "ROMs/fbneo", r / "ROMs/FBNeo ROMs", r / "emulator/fbneo/ROMs", r / "emulator/fbneo/roms"]
        for ini in (r / "config/fcadefbneo/fcadefbneo.ini", r / "emulator/fbneo/config/fcadefbneo.ini"):
            out += ini_paths(ini)
    return out


def ini_paths(ini: pathlib.Path) -> list[pathlib.Path]:
    """FBNeo's own szAppRomPaths entries, resolved relative to the ini's emulator folder."""
    if not ini.is_file():
        return []
    base = ini.parent.parent
    found = []
    for line in ini.read_text(errors="replace").splitlines():
        if line.startswith("szAppRomPaths["):
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[1].strip():
                p = pathlib.Path(parts[1].strip().replace("\\", "/"))
                found.append(p if p.is_absolute() else base / p)
    return found


def find(home=None, env=None):
    home = pathlib.Path(home or pathlib.Path.home())
    env = dict(os.environ if env is None else env)
    for d in candidates(home, env):
        if d.is_dir():
            sets = {s: n for s, n in SUPPORTED.items() if (d / f"{s}.zip").is_file() or (d / s).is_dir()}
            if sets:
                return d, sets
    return None, {}


if __name__ == "__main__":
    d, sets = find()
    if not d:
        print("No supported romset found in the usual Fightcade places. Set MYSTIC_ROMS to your FBNeo ROM folder.")
        sys.exit(1)
    print(f"romset folder: {d}")
    for s, n in sets.items():
        print(f"  {s}: {n}")
