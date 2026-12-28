"""The breath between two sentences, with a made-up sound and made-up word times."""
import random

import numpy as np

from breath import LONG, SHORT, breathe

RATE = 24000
tone = lambda s: (0.3 * np.sin(2 * np.pi * 200 * np.arange(int(s * RATE)) / RATE)).astype(np.float32)
hush = lambda s: np.zeros(int(s * RATE), np.float32)


def test_a_line_keeps_its_own_pauses():
    sound = np.concatenate([tone(0.5), hush(0.05), tone(0.5), hush(0.25), tone(0.5)])
    out, ends, breaths = breathe(sound, RATE, "Yo, stop. Please.", [(0.05, 0.45), (0.6, 1.0), (1.35, 1.75)], random.Random(1))
    assert breaths == 0 and len(ends) == 1 and 1.0 < ends[0] < 1.25 and abs(len(out) - len(sound)) < 0.05 * RATE
    assert np.abs(out[int((ends[0] + 0.02) * RATE):int((ends[0] + 0.1) * RATE)]).max() < 0.01


def test_a_long_line_without_a_pause_gets_one_breath():
    words, times, sound, at = "one two three four five six. seven eight. nine ten.".split(), [], [], 0.0
    for w in words:
        times.append((at + 0.05, at + 0.75)), sound.extend([tone(0.8), hush(0.05)])
        at += 0.85
    out, ends, breaths = breathe(np.concatenate(sound), RATE, " ".join(words), times, random.Random(1))
    assert len(ends) == 2 and SHORT <= breaths <= LONG  # after "six.", and not again so soon after


def test_groans_before_between_and_after_the_words_are_cut():
    groan = lambda s: (0.25 * np.sin(2 * np.pi * 90 * np.arange(int(s * RATE)) / RATE)).astype(np.float32)
    sound = np.concatenate([groan(0.5), hush(0.05), tone(0.4), hush(0.1), groan(0.9), hush(0.1), tone(0.4), hush(0.1), groan(1.8)])
    out, ends, breaths = breathe(sound, RATE, "Thanks. You.", [(0.6, 0.9), (2.1, 2.4)], random.Random(1))
    assert len(out) / RATE < 0.4 + LONG + 0.4 + 0.35 and len(ends) == 1  # two words and one breath
    spectrum = np.abs(np.fft.rfft(out)); low = int(90 * len(out) / RATE)
    assert spectrum[low - 5:low + 6].max() < 0.1 * spectrum.max()  # nothing of the groans is left


def test_a_long_pause_is_shortened_and_joined_words_are_not_cut():
    sound = np.concatenate([tone(0.5), hush(1.2), tone(0.5)])
    out, ends, _ = breathe(sound, RATE, "Stop. Please.", [(0.05, 0.45), (1.75, 2.15)], random.Random(1))
    assert 0.9 + SHORT < len(out) / RATE < 1.1 + LONG and len(ends) == 1
    out, ends, breaths = breathe(tone(1.0), RATE, "Stop. Please.", [(0.05, 0.45), (0.55, 0.95)], random.Random(1))
    assert len(out) / RATE > 0.9 and breaths == 0


def test_a_line_whose_words_were_not_found_is_left_alone():
    out, ends, breaths = breathe(tone(1.0), RATE, "Stop. Please.", None, random.Random(1))
    assert len(out) == RATE and ends == [] and breaths == 0
