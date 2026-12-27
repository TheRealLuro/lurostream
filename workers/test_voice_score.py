"""Run: uv run --no-project --with pytest --with numpy pytest workers/test_voice_score.py"""
import numpy as np

from voice_score import PARTS, alike, beside, owner, same_stops, scores, shape


def clip(seed, high=120.0, glide=0.4, speaker=0, seconds=6, push=6):
    """A made-up measured clip: a pitch that wanders around `high` Hz, and loudness that comes and goes."""
    dice, n = np.random.default_rng(seed), seconds * 100
    tone = np.convolve(np.cumsum(dice.normal(0, glide, n + 40)), np.ones(5) / 5, "same")[:n]
    pitch = high * 2 ** ((tone - tone.mean()).clip(-10, 10) / 12)
    pitch[np.sin(np.arange(n) / 9) < -0.5] = 0
    who = np.eye(8)[speaker] + dice.normal(0, 0.05, 8)
    return {"text": "yo what is going on chat", "heard": "yo what is going on chat", "pauses": [0.4, 0, 0, 0, 0, 0], "who": who / np.linalg.norm(who),
            **shape(pitch, -20 + push * np.sin(np.arange(n) / 15) + dice.normal(0, 1, n))}


ME = [clip(i) for i in range(40)]
OTHER = [clip(100 + i, high=230, glide=0.9, speaker=1, push=1) for i in range(12)]


def test_the_owner_gets_one_and_somebody_else_nothing():
    own, varies = owner(ME, 8, rounds=40)
    stranger = alike(OTHER, ME)
    assert all(0 <= v < 0.1 for v in varies.values())
    me = scores(alike([clip(200 + i) for i in range(8)], ME), own, stranger, 1.0, 1.0, 1.0)
    assert all(me[p] > 0.8 for p in PARTS), me
    them = scores(alike([clip(300 + i, high=230, glide=0.9, speaker=1, push=1) for i in range(8)], ME), own, stranger, 1.0, 1.0, 1.0)
    assert max(them[p] for p in ("voice", "range", "melody", "energy")) < 0.3, them


def test_only_the_changed_part_drops():
    own, _ = owner(ME, 8, rounds=40)
    higher = scores(alike([clip(200 + i, high=200) for i in range(8)], ME), own, alike(OTHER, ME), 1.0, 1.0, 1.0)
    assert higher["range"] < 0.4 and higher["voice"] > 0.8 and higher["melody"] > 0.8, higher


def test_a_line_next_to_the_recording_of_it():
    slow = beside(clip(1, seconds=8), clip(1, seconds=6))
    assert -0.3 < slow["speed"] < -0.2 and slow["words"] == 1
    assert 6 < beside(clip(1, high=180), clip(1))["pitch"] < 8


def test_stopping_in_the_same_places():
    assert same_stops([0.5, 0, 0.4, 0, 0], [0.3, 0.1, 0.9, 0, 0]) == 1
    assert same_stops([0.5, 0, 0, 0, 0], [0.3, 0, 0.9, 0, 0]) == 2 / 3
    assert same_stops([0, 0.6, 0, 0, 2], [0.3, 0, 0, 0, 0]) == 0 and same_stops([0, 0, 0], [0, 0, 0]) == 1
