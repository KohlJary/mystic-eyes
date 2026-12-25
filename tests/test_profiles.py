"""The profile rules recover Ken's hand-picked choices from his lab run, and handle a character with no specials."""
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("profiles", pathlib.Path(__file__).parent.parent / "tools" / "profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


def mv(name, fa, total, reach, top, anim, active=3):
    return {"move": name, "first_active": fa, "total": total, "reach": reach, "top": top, "anim": anim, "active": active}


KEN = {"chara": 11, "moves": [
    mv("st.LP", 6, 12, 68, 80, 1), mv("st.MP", 7, 19, 80, 80, 2), mv("st.HP", 10, 27, 76, 100, 3),
    mv("st.LK", 5, 15, 72, 24, 4), mv("st.MK", 9, 31, 80, 92, 5), mv("st.HK", 12, 36, 88, 62, 6),
    mv("cr.LP", 5, 12, 70, 52, 7), mv("cr.MP", 6, 16, 76, 52, 8), mv("cr.HP", 8, 29, 60, 112, 9),
    mv("cr.LK", 6, 15, 80, 8, 10), mv("cr.MK", 7, 28, 84, 14, 11), mv("cr.HK", 7, 37, 84, 12, 12),
    dict(mv("hadoken.LP", None, 49, None, None, 100), contact=13), mv("shoryu.LP", 3, 36, 64, 134, 101)]}


def test_ken_rules_match_hand_picks():
    p = profiles.build(KEN)
    assert p["poke"]["name"] == "cr.MK"
    assert p["aa"]["name"] == "cr.HP"
    assert p["sweep"]["name"] == "cr.HK"
    assert p["fireball"] == "qcf+LP"
    assert p["dp"] == "dp+LP"
    assert p["scale"] == 1.0


def test_inputs_that_read_as_normals_are_not_specials():
    run = {"chara": 1, "moves": [m for m in KEN["moves"] if m["move"][:3] in ("st.", "cr.")]
           + [mv("qcf+LP", 6, 12, 68, 80, 1), mv("dp+LP", 5, 12, 70, 52, 7)]}   # same anims as st.LP / cr.LP
    p = profiles.build(run)
    assert p["fireball"] is None and p["dp"] is None


def test_lua_output_is_a_table():
    assert profiles.lua({"a": 1, "b": None, "c": "x"}) == '{ a = 1, c = "x" }'


def test_a_special_that_never_touches_p2_is_not_a_fireball():
    run = {"chara": 7, "moves": [m for m in KEN["moves"] if m["move"][:3] in ("st.", "cr.")]
           + [dict(mv("qcf+LP", None, 20, None, None, 200), contact=None)]}   # a run or feint: no box, no contact
    assert profiles.build(run)["fireball"] is None
