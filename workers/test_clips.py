"""Run: uv run --no-project --with pytest --with numpy pytest workers/test_clips.py"""
import numpy as np

from voice_clips import GOAL, PEAK, RATE, even, loudness


def test_a_shout_does_not_keep_the_rest_of_the_clip_quiet():
    talk = np.random.default_rng(0).normal(0, 0.02, RATE * 4)
    shout = talk.copy()
    shout[RATE:RATE + 2000] *= 12
    for x in (talk, shout, talk * 9):
        y = even(x)
        assert abs(20 * np.log10(loudness(y) / GOAL)) < 1
        assert np.abs(y).max() <= PEAK + 1e-6
