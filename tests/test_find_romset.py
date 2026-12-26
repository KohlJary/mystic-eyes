"""The romset finder locates sets in each Fightcade layout, never needs a real romset, and reports nothing when absent."""
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("fr", pathlib.Path(__file__).parent.parent / "tools" / "find_romset.py")
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)


def touch(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")          # an empty placeholder: the finder checks names only


def test_flatpak_layout(tmp_path):
    touch(tmp_path / ".var/app/com.fightcade.Fightcade/data/ROMs/fbneo/sfiii3nr1.zip")
    d, sets = fr.find(home=tmp_path, env={})
    assert d.name == "fbneo" and "sfiii3nr1" in sets


def test_windows_layout(tmp_path):
    appdata = tmp_path / "AppData"
    touch(appdata / "Fightcade/emulator/fbneo/ROMs/sfiii3nr1.zip")
    d, sets = fr.find(home=tmp_path / "nohome", env={"APPDATA": str(appdata)})
    assert "sfiii3nr1" in sets


def test_fbneo_ini_path(tmp_path):
    root = tmp_path / ".var/app/com.fightcade.Fightcade/data"
    touch(root / "config/fcadefbneo/fcadefbneo.ini")
    (root / "config/fcadefbneo/fcadefbneo.ini").write_text("szAppRomPaths[0] /elsewhere/\nszAppRomPaths[1] myroms/\n")
    touch(root / "config/myroms/sfiii3nr1.zip")
    d, sets = fr.find(home=tmp_path, env={})
    assert d == root / "config/myroms"


def test_env_override_and_absent(tmp_path):
    assert fr.find(home=tmp_path, env={}) == (None, {})
    touch(tmp_path / "x/sfiii3.zip")
    d, sets = fr.find(home=tmp_path, env={"MYSTIC_ROMS": str(tmp_path / "x")})
    assert "sfiii3" in sets
