from sensei.habits import first_response, situations


def fr(seq=0, d=5, btn=0, y=0, hp=11400, face=0):
    p = {"seq": seq, "dir": d, "btn": btn, "y": y, "hp": hp, "face": face}
    return {"t": 0, "intro": 0, "p1": p}


def test_wakeup_detected_and_fast_attack():
    frames = [fr(32), fr(32), fr(0), fr(0, btn=0x20)]
    assert list(situations(frames, "p1")) == [("wakeup", 2)]
    assert first_response(frames, 2, "p1", 30) == ("attack_fast", 3)


def test_late_attack_and_hold_back():
    frames = [fr(32)] + [fr(0)] * 12 + [fr(0, btn=0x10)]
    assert first_response(frames, 1, "p1", 30)[0] == "attack_late"
    frames = [fr(32), fr(0), fr(11, d=4)]
    assert first_response(frames, 1, "p1", 30) == ("hold_back", 2)


def test_back_is_relative_to_facing():
    frames = [fr(32), fr(0), fr(0, d=6, face=1)]  # facing left: stick right = back
    assert first_response(frames, 1, "p1", 30)[0] == "hold_back"


def test_shield_wins_over_held_attack_button():
    frames = [fr(17, btn=0x20), fr(0, btn=0x20), fr(0, btn=0x20 | 0x04)]
    assert list(situations(frames, "p1")) == [("after_block", 1)]
    assert first_response(frames, 1, "p1", 20) == ("shield", 2)


def test_chip_damage_on_block_is_not_a_hit():
    from sensei.habits import got_hit_after
    frames = [fr(11), fr(17, hp=11300), fr(17, hp=11200), fr(0)]
    assert not got_hit_after(frames, 0, "p1")
    frames = [fr(11), fr(901, hp=11000)]
    assert got_hit_after(frames, 0, "p1")


def test_report_keeps_characters_separate(tmp_path):
    import json
    from sensei.habits import report, character
    for name, chara, moon in [("a", 7, 1), ("b", 19, 0)]:
        frame = {"t": 1, "intro": 0, "p1": {"seq": 0, "hp": 11400, "in": 0, "face": 0},
                 "p2": {"seq": 0, "hp": 11400, "in": 0, "face": 1}}
        (tmp_path / f"{name}.jsonl").write_text(
            json.dumps({"schema": 1, "p1": {"chara": chara, "moon": moon}, "p2": {"chara": 11, "moon": 0}}) + "\n"
            + json.dumps(frame) + "\n")
    assert character(str(tmp_path / "a.jsonl"), "p1") == "F-Tohno"
    r = report([str(tmp_path / "a.jsonl"), str(tmp_path / "b.jsonl")])
    assert set(r) == {"F-Tohno", "C-P.Ciel"}
    assert r["F-Tohno"]["logs"] == 1
