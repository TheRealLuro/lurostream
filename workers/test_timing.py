"""Run: uv run --no-project --with pytest --with numpy pytest workers/test_timing.py"""
import numpy as np

from timing import halves, mark, pauses, place, silences, speed, talking


def test_pauses_become_dots_and_nothing_else_changes():
    assert mark("Turn right. One moment, there is a door.", [0.7, 0, 0, 0.2, 0, 0, 0, 0]) == "Turn... right. One moment, there is a door."
    assert mark("Turn right. One moment, is it? Yes.", [0, 0.6, 0, 0.5, 0, 0.9, 0]) == "Turn right... One moment... is it?... Yes."
    assert mark("Wait... what is this...", [0, 0, 0, 3]) == "Wait, what is this."


def test_marking_twice_with_the_same_pauses_changes_nothing():
    gaps = [0, 0.6, 0, 0.5, 0, 0.9, 0]
    once = mark("Turn right. One moment, is it? Yes.", gaps)
    assert mark(once, gaps) == once


def test_silence_is_found_between_sounds():
    noise = np.random.default_rng(0).normal(0, 0.1, 16000 * 3)
    noise[16000:24000] *= 0.001
    first, last, gaps = silences(noise)
    assert first < 0.05 and last > 2.95 and len(gaps) == 1
    assert abs(gaps[0][0] - 1) < 0.05 and abs(gaps[0][1] - 1.5) < 0.05


def test_tokens_are_laid_over_the_frames_they_are_said_in():
    said = [0, 1, 1, 0, 0, 2, 0, 2, 0, 0]  # 0 is the blank; the two 2s are two tokens
    scores = np.log(np.full((10, 3), 0.05) + 0.85 * np.eye(3)[said])
    assert place(scores, [1, 2, 2], 0) == [(1, 3), (5, 6), (7, 8)]


def test_a_pause_is_given_to_the_word_before_it():
    x = np.random.default_rng(0).normal(0, 0.1, 16000 * 2)
    x[8000:16000] *= 0.001
    scores = np.log(np.full((20, 3), 0.05) + 0.85 * np.eye(3)[[0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 0, 0]])
    after, seconds = pauses(x, "Yo, chat!", scores, lambda w: [1 if w == "yo" else 2], 0)
    assert abs(after[0] - 0.5) < 0.05 and after[1] == 0 and abs(seconds - 2) < 0.05


def test_speed_ignores_the_pauses():
    assert abs(talking("one two three four", [0, 1.0, 0, 5], 2.0) - 4) < 1.1
    assert [speed(r) for r in (3, 4, 5)] == ["slow", "", "fast"]


def test_a_long_clip_is_cut_at_its_longest_good_pause():
    noise = np.random.default_rng(0).normal(0, 0.1, 16000 * 30)
    noise[2 * 16000:3 * 16000] = 0  # the longest pause, but it would leave 27 seconds
    noise[14 * 16000:int(14.6 * 16000)] = 0
    a, b = [g[1] - g[0] for g in silences(noise)[2]]
    at, first, second = halves(noise, "one two three four", [a, b, 0, 0], 20)
    assert abs(at - 14.3) < 0.1 and (first, second) == ("one two", "three four")
    assert halves(noise, "one two three four", [a, b, 0, 0], 12) is None
