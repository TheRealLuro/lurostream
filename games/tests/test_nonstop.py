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
    monkeypatch.setattr(n, "HOME", tmp_path / "home"); monkeypatch.setattr(n, "PLAYERS", tmp_path / "players"); monkeypatch.setattr(n, "STATE", tmp_path / "home/training.json")
    x = n.Nonstop()
    best, last = n.PLAYERS / "g.json", n.HOME / "work/g-last.json"
    for f, t in ((best, "old"), (best.with_suffix(".pt"), "old"), (last, "new"), (last.with_suffix(".pt"), "new")): f.write_text(t)
    x.promote("g", last, best)
    assert best.read_text() == best.with_suffix(".pt").read_text() == "new" and last.exists()
    assert [f.read_text() for f in (n.HOME / "old").glob("*.json")] == ["old"]
    x.tell("Practising", game="g")
    assert json.loads(n.STATE.read_text())["doing"] == "Practising"
