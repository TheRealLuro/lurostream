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


def test_play_from_before_the_plan_is_read_from_what_came_next(tmp_path):
    """Twenty seconds round a shredder at 7 m, always looking at it, and then it is picked up and put down somewhere else."""
    import math
    senses = ["x", "yaw_sin", "yaw_cos", "key_s", "key_a", "key_d"]
    rows, facts = [], []
    for i in range(240):
        if i < 200:
            t = i * 0.05; x, z = 7 * math.cos(t), 7 * math.sin(t); held = False
        else:
            x, z = 7 - (i - 200) * 0.4, -3.0; held = 205 <= i < 230
        yaw = math.atan2(x, z) if i < 200 else math.pi / 2  # looking at the middle, and then the way it walks
        rows.append([x / 56, math.sin(yaw), math.cos(yaw), 0, 0, 1, 0, 1, -1, 0, 1])
        facts.append({"position": {"x": x, "z": z}, "rotation": {"yaw": math.degrees(yaw)}, "machine": {"carrying_shredder": held},
                      "shredders": [{"x": 0 if not held else x, "z": 0 if not held else z, "metres": 7, "working": not held}]})
    written(tmp_path, "leaf-blower-20261227180000", senses, rows)
    (tmp_path / "leaf-blower-20261227180000.jsonl").write_text("\n".join(map(json.dumps, facts)))
    plan = [f"ring_{k}" for k in mine.LINE] + [f"drive_{a}" for a in HANDS]
    x, y, which = mine.load(tmp_path, "leaf-blower", senses + plan, HANDS)
    col = lambda k: x[:, (senses + plan).index(k)]
    round_ = col("ring_work") > 0.5
    assert 150 < round_.sum() <= 200 and (col("ring_along")[round_] > 0.99).all()  # it knows this was going round, facing the shredder
    assert abs(col("ring_ahead")[round_]).max() < 0.4 and (~round_).sum() >= 20    # the next spot is off to the side, and the carrying is there too
    assert len(set(np.sign(col("drive_side")[round_]))) == 1
    # Without the second file nobody can tell what it was, so it is left out.
    (tmp_path / "leaf-blower-20261227180000.jsonl").unlink()
    assert mine.load(tmp_path, "leaf-blower", senses + plan, HANDS) is None
