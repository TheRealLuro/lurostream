"""Run: uv run --no-project --with pytest pytest games/tests/test_nonstop.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nonstop as n


def test_only_a_clear_gain_takes_over():
    assert n.better(*n.verdict([([10, 20, 30, 40], [12, 23, 33, 46])]))
    assert not n.better(*n.verdict([([10, 20, 30, 40], [10, 20, 30, 40])]))
    assert not n.better(*n.verdict([([10, 20, 30, 40], [30, 5, 45, 22])]))  # luck, both ways
    assert n.much_worse(*n.verdict([([10, 20, 30, 40], [5, 11, 14, 22])]))


def test_every_crowd_counts_the_same_however_large_its_scores():
    gain, _ = n.verdict([([100, 100], [110, 110]), ([10000, 10000], [9000, 9000])])
    assert abs(gain) < 1e-9


def test_a_better_player_takes_over_and_the_old_one_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "HOME", tmp_path / "home"); monkeypatch.setattr(n, "PLAYERS", tmp_path / "players"); monkeypatch.setattr(n, "STATE", tmp_path / "home/training.json"); monkeypatch.setattr(n, "LOG", tmp_path / "home/training.log")
    x = n.Nonstop()
    best, last = n.PLAYERS / "g.json", n.HOME / "work/g-last.json"
    for f, t in ((best, "old"), (best.with_suffix(".pt"), "old"), (last, "new"), (last.with_suffix(".pt"), "new")): f.write_text(t)
    x.promote("g", last, best)
    assert best.read_text() == best.with_suffix(".pt").read_text() == "new" and last.exists()
    assert [f.read_text() for f in (n.HOME / "old").glob("*.json")] == ["old"]
    x.tell("dropper", doing="Practising")
    assert json.loads(n.STATE.read_text())["games"]["dropper"]["doing"] == "Practising"


def test_it_goes_up_a_step_when_it_copes_or_is_stuck_and_stays_at_the_top():
    assert n.climb(3, 0, 0.9, False) == (4, 0)  # copes
    assert n.climb(3, 1, 0.5, True) == (3, 0)  # still getting better here
    assert n.climb(3, 1, 0.5, False) == (3, 2)
    assert n.climb(3, 2, 0.5, False) == (4, 0)  # stuck for three rounds
    assert n.climb(n.STEPS, 9, 0.99, False) == (n.STEPS, 10)
    assert n.kept(50, 100) == 0.5 and n.kept(-5, 100) == 0 and n.kept(5, -1) == 0


def test_a_score_below_nothing_does_not_turn_the_verdict_around():
    assert n.better(*n.verdict([([-10, -20, -30], [-5, -12, -20])]))


def test_what_is_set_in_the_hub_is_used_and_starts_the_scores_again(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "HOME", tmp_path / "home"); monkeypatch.setattr(n, "PLAYERS", tmp_path / "players"); monkeypatch.setattr(n, "STATE", tmp_path / "home/training.json"); monkeypatch.setattr(n, "LOG", tmp_path / "home/training.log")
    x = n.Nonstop()
    assert x.settle("dropper") == n.GOAL and x.events("dropper", "4") == ":10:" and x.events("dropper", "none") == ""
    about = x.state["games"]["dropper"]
    about.update(placed=True, step=8, kept={"8": 0.7})
    x.settle("dropper")
    assert about["placed"] and about["kept"]  # nothing changed
    (n.HOME / "events.json").write_text(json.dumps({"goal": 6, "most": 4, "coins": {"dropper": {"Push": 0, "Blur": 99}}}))
    assert x.settle("dropper") == 6 and x.events("dropper", "4") == ":4:Blur=99,Push=0" and x.events("strimmer", "4") == ""
    assert not about["placed"] and not about["kept"] and about["step"] == 6
    x.settle("strimmer")
    assert x.events("strimmer", "4") == ":4:"
    (n.HOME / "events.json").write_text("not json")
    assert n.chosen("dropper") == (n.GOAL, ":10:")
    assert n.climb(6, 0, 0.9, False, 6) == (6, 1)


def test_starting_again_never_goes_back_to_the_old_habits(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "HOME", tmp_path / "home"); monkeypatch.setattr(n, "PLAYERS", tmp_path / "players"); monkeypatch.setattr(n, "STATE", tmp_path / "home/training.json"); monkeypatch.setattr(n, "LOG", tmp_path / "home/training.log")
    x = n.Nonstop()
    best, last = n.PLAYERS / "strimmer.json", n.HOME / "work/strimmer-last.json"
    for f in (best, best.with_suffix(".pt")): f.write_text("old")
    assert n.goes_on_from(last, best, False) == best and n.goes_on_from(last, best, True) is None
    for f in (last, last.with_suffix(".pt")): f.write_text("new")
    about = x.state["games"]["strimmer"]
    about.update(fresh=True, step=2, goal=8)
    monkeypatch.setattr(x, "how_far", lambda *a: None)
    scores = [[100, 110, 90, 100], [40, 50, 45, 42]]
    monkeypatch.setattr(x, "judge", lambda game, old, new, crowds, seed: {c: tuple(scores) for c in crowds})
    x.compare("strimmer", best, last, about)
    assert last.exists() and about["fresh"] and best.read_text() == "old"  # far behind, and still going on
    assert about["scores"]["none"] < 50 and about["step"] == 3 and not about["history"][-1]["won"]
    scores[1] = [150, 160, 140, 155]
    x.compare("strimmer", best, last, about)
    assert best.read_text() == "new" and not about["fresh"]


def test_a_player_that_just_copied_the_owner_may_score_a_little_less():
    assert n.takes_over(-0.15, 0.05, True) and not n.takes_over(-0.15, 0.05, False)
    assert not n.takes_over(-0.3, 0.05, True) and n.takes_over(0.1, 0.05, False)
