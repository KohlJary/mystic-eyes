from sensei.inputs import InputTracker, notation, relative_dir


def _f(t, d=5, btn=0, face=0, rnd=1):
    p = {"dir": d, "btn": btn, "face": face}
    return {"t": t, "round": rnd, "wins": [0, 0], "p1": p}


def test_relative_dir_mirrors_when_facing_left():
    assert relative_dir({"dir": 4, "face": 0}) == 4
    assert relative_dir({"dir": 4, "face": 1}) == 6
    assert relative_dir({"dir": 0, "face": 1}) == 5


def test_notation():
    assert notation({"dir": 2, "btn": 0x20, "face": 0}) == "2B"
    assert notation({"dir": 0, "btn": 0x10 | 0x04, "face": 0}) == "AD"
    assert notation({"dir": 0, "btn": 0, "face": 0}) == "5"


def test_tracker_history_rate_and_shields():
    tr = InputTracker(rate_window=60)
    tr.feed(_f(0))
    tr.feed(_f(1, btn=0x20))
    tr.feed(_f(2, btn=0x20))   # held, not a new press
    tr.feed(_f(3, btn=0x04))   # shield
    assert [h for h in tr.history] == [["B", 2], ["D", 1]]  # neutral not shown
    assert tr.shields_round == 1
    assert tr.presses_per_sec() == 2.0  # 2 presses in a 1 s window
    tr.feed(_f(4, rnd=2))
    assert tr.shields_round == 0


def test_neutral_separates_repeated_presses():
    tr = InputTracker()
    for t, b in enumerate([0x20, 0x20, 0, 0x20]):
        tr.feed(_f(t, d=2, btn=b))
    tr.feed(_f(9, d=5))
    assert [h for h in tr.history] == [["2B", 2], ["2", 1], ["2B", 1]]
