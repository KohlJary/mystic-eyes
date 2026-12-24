from sensei.sfiii3 import first_response, relative_dir, situations, DOWN, PARRY


def p(**kw):
    base = {"posture": 0, "block": 0, "hits": 0, "atk": 0, "atkx": 0, "thrown": 0, "freeze": 0, "busy": 0,
            "conn": 0, "btn": 0, "dir": 5, "flip": 1, "y": 0}
    base.update(kw)
    return base


def fr(**kw):
    return {"t": 0, "p1": p(**kw)}


def test_relative_dir_mirrors_when_facing_left():
    assert relative_dir(p(dir=4, flip=1)) == 4
    assert relative_dir(p(dir=4, flip=0)) == 6


def test_wakeup_then_fast_attack():
    frames = [fr(posture=DOWN), fr(posture=DOWN), fr(), fr(btn=4)]
    assert list(situations(frames, "p1")) == [("wakeup", 2)]
    assert first_response(frames, 2, "p1", 30) == ("attack_fast", 3)


def test_after_block_and_hold_back():
    frames = [fr(block=2), fr(block=2), fr(), fr(dir=4)]
    assert list(situations(frames, "p1")) == [("after_block", 2)]
    assert first_response(frames, 2, "p1", 20)[0] == "hold_back"


def test_hit_waits_for_free_frame_and_parry_counts():
    frames = [fr(), fr(hits=1, freeze=5), fr(hits=1, freeze=1), fr(hits=1), fr(hits=1, conn=PARRY)]
    assert list(situations(frames, "p1")) == [("after_hit", 3)]
    assert first_response(frames, 3, "p1", 20)[0] == "parry"


def test_knockdown_after_hit_becomes_wakeup():
    frames = [fr(), fr(hits=1, posture=DOWN), fr(hits=1, posture=DOWN), fr(hits=1)]
    assert list(situations(frames, "p1")) == [("wakeup", 3)]
