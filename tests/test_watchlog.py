import json

from eyes.watchlog import check_report, load


def _player(hp=11400, x=0, d=5, btn=0, seq=0):
    return {"seq": seq, "st": 0, "hp": hp, "red": hp, "guard": 0.0, "gq": 1.0, "meter": 0, "heat": 0,
            "x": x, "y": 0, "vx": 0, "vy": 0, "face": 1, "noin": 0, "dir": d, "btn": btn}


def test_load_and_report(tmp_path):
    p = tmp_path / "w.jsonl"
    lines = [{"type": "header", "schema": 1, "build": "1.4.0",
              "p1": {"chara": 1, "moon": 0, "color": 0}, "p2": {"chara": 2, "moon": 1, "color": 0}, "stage": 3}]
    # P1 presses A for two frames (one press), then C; P2 holds down-back
    btns = [0x10, 0x10, 0, 0x08]
    for i, b in enumerate(btns):
        lines.append({"t": 100 + i, "intro": 0, "round": 1, "rt": 4752, "real": i, "tpause": 0,
                      "cam": [0, 0], "wins": [0, 0],
                      "p1": _player(x=-100 + i, btn=b, seq=i), "p2": _player(hp=11000, d=1)})
    p.write_text("\n".join(json.dumps(l) for l in lines) + "\n{\"t\": 10")  # torn last line
    rep = check_report(load(p))
    assert rep["frames"] == 4 and rep["bad_lines"] == 1
    assert rep["t_step_counts"] == {1: 3}
    assert rep["p1_stats"]["button_presses"] == {"A": 1, "C": 1}
    assert rep["p2_stats"]["dir_counts"] == {1: 4}
    assert rep["p1_stats"]["distinct_seq"] == 4
