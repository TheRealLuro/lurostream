"""Run: uv run --no-project --with pytest --with numpy pytest games/tests/test_mine.py"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mine

HANDS = ["walk", "side", "run", "turn", "blow"]


def written(folder, name, senses, rows):
    (folder / f"{name}.json").write_text(json.dumps({"game": name.rsplit("-", 1)[0], "every": 0.1, "senses": senses, "hands": HANDS}))
    np.asarray(rows, np.float32).tofile(folder / f"{name}.bin")


def test_senses_are_matched_by_name_and_other_games_are_left_out(tmp_path):
    written(tmp_path, "strimmer-20261227180000", ["old", "b", "a"], [[9, 2, 1, 1, 0, -1, 0, 1]] * 30)
    written(tmp_path, "leaf-blower-20261227180000", ["a"], [[7, 1, 0, -1, 0, 1]] * 30)
    x, y, which = mine.load(tmp_path, "strimmer", ["a", "b", "new"], ["walk", "side", "run", "turn"])
    assert x.shape == (30, 3) and x[0].tolist() == [1, 2, 0] and which == [0, 1, 2, 3]
    assert mine.minutes(tmp_path, "strimmer") == 0.05
    assert mine.load(tmp_path, "dropper", ["a"], ["walk"]) is None


def test_a_game_that_was_closed_at_once_or_cut_off_does_no_harm(tmp_path):
    (tmp_path / "strimmer-20261227180000.json").write_text("{}")
    written(tmp_path, "strimmer-20261227180100", ["a"], [[1, 0, 0, -1, 0, -1]] * 40)
    with (tmp_path / "strimmer-20261227180100.bin").open("ab") as f: f.write(b"\0" * 10)
    assert len(mine.load(tmp_path, "strimmer", ["a"], ["walk"])[0]) == 40


def test_keys_are_let_go_and_turns_are_wanted_ahead_of_time():
    h = np.zeros((40, 5), np.float32); h[:, 2] = h[:, 4] = -1
    h[5:15, 0] = 1; h[15:20, 0] = -1; h[22:28, 1] = 1; h[20:, 3] = 1.7
    w = mine.wants(h, HANDS, ["walk", "side", "run", "turn", "blow"])
    # The same sums as in Walker.frame: W goes down above .35 and comes up below -.35, and so on.
    w_down, w_up, s_down, s_up = w["walk"] + 0.25 > 0.35, w["walk"] + 0.25 < -0.35, -w["walk"] - 0.5 > 0.35, -w["walk"] - 0.5 < -0.35
    assert w_down[4:14].all() and not w_down[14:].any() and w_up[14:].all()
    assert s_down[14:19].all() and not s_down[19:].any()
    assert w["side"][21] == 1 and w["side"][27] - 0.25 < -0.35 and -w["side"][27] - 0.25 < 0.35  # D is let go, A is not pressed
    assert w["turn"][10] == 0 and w["turn"][20] == 1 and 0 < w["turn"][16] <= 1
