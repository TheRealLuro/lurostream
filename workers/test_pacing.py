"""Run: uv run --no-project --with pytest --with numpy pytest workers/test_pacing.py"""
import numpy as np

from pacing import Pacer, Tempo, parts

RATE = 24000
talk = lambda s: np.sin(np.arange(int(RATE * s)) * 0.05).astype(np.float32) * 0.3
hush = lambda s: np.zeros(int(RATE * s), np.float32)


def silences(x):
    quiet = np.abs(x.reshape(-1, 240)).max(1) < 0.03
    edges = np.flatnonzero(np.diff(np.r_[0, quiet, 0]))
    return [round((b - a) / 100, 2) for a, b in zip(edges[::2], edges[1::2])]


def run(pieces, step=1000):
    p, out = Pacer(RATE, 0.5), []
    for x in pieces:
        out += [p.feed(x[i:i + step]) for i in range(0, len(x), step)] + [p.part_done()]
    x = np.concatenate(out)
    return x[:len(x) // 240 * 240]


def test_long_silence_is_cut_short_and_short_silence_stays():
    x = run([np.concatenate([talk(1), hush(0.8), talk(1), hush(0.1), talk(1)])])
    assert [s for s in silences(x) if s > 0.03] == [0.2, 0.1]


def test_the_pause_between_parts_is_exact():
    x = run([np.concatenate([hush(0.3), talk(1), hush(0.7)]), np.concatenate([hush(0.4), talk(1), hush(0.2)])])
    inner = [s for s in silences(x) if s > 0.1]
    assert len(inner) == 1 and 0.5 <= inner[0] <= 0.6
    assert 2.5 < len(x) / RATE < 2.75


def test_a_pause_is_nearly_silent():
    x = run([talk(1), talk(1)])
    middle = x[int(RATE * 1.1):int(RATE * 1.4)]
    level = 20 * np.log10(np.sqrt((middle ** 2).mean()) / np.sqrt((talk(1) ** 2).mean()))
    assert -65 < level < -52  # louder than this was heard as hiss


def test_the_size_of_the_pieces_does_not_matter():
    x = np.concatenate([talk(0.5), hush(0.5), talk(0.5)])
    assert np.array_equal(run([x], 333), run([x], 4000))


def test_parts():
    assert parts("Mind the ladder... One second, no... What?") == ["Mind the ladder.", "One second, no, What?"]
    assert parts("Yo... Is that legal?") == ["Yo, Is that legal?"]
    assert parts("Watch out!... There it goes!") == ["Watch out!", "There it goes!"]
    assert parts("No pause here.") == ["No pause here."]
    assert parts("...") == []


def pitch(x):
    f = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.argmax(f) * RATE / len(x)


def test_faster_keeps_the_pitch_and_has_no_clicks():
    x = np.sin(2 * np.pi * 150 * np.arange(RATE * 3) / RATE).astype(np.float32) * 0.3
    t = Tempo(RATE, 1.1)
    y = np.concatenate([t.feed(x[i:i + 777]) for i in range(0, len(x), 777)] + [t.feed(x[:0], last=True)])
    assert abs(len(y) / len(x) - 1 / 1.1) < 0.02
    assert abs(pitch(y) - 150) < 1.5
    assert np.abs(np.diff(y)).max() < 0.02 and 0.28 < np.abs(y[RATE // 2:RATE]).max() < 0.32


def test_short_sound_survives_the_speed_up():
    t = Tempo(RATE, 1.1)
    x = talk(0.02)
    assert np.allclose(np.concatenate([t.feed(x), t.feed(x[:0], last=True)]), x)


def test_a_line_that_babbles_or_stops_or_loses_words_is_noticed():
    import numpy as np
    from pacing import fault, shortened, sounding
    rate = 24000
    talk = lambda seconds: (0.2 * np.sin(2 * np.pi * 180 * np.arange(int(seconds * rate)) / rate)).astype(np.float32)
    rest = lambda seconds: np.zeros(int(seconds * rate), np.float32)
    fine = np.concatenate([talk(1.5), rest(0.3), talk(1.5)])
    assert fault(fine, rate, 8) == 0 and fault(talk(0.9), rate, 1) == 0
    babble = np.concatenate([fine, rest(0.2), talk(5)])
    assert fault(babble, rate, 7) > 1 and fault(np.concatenate([talk(1), rest(1.8), talk(1)]), rate, 6) > 0.3
    assert fault(talk(1), rate, 14) > 1 and fault(rest(2), rate, 3) == 100
    assert len(shortened(babble, rate, 7)) / rate < 3.7 and sounding(shortened(babble, rate, 7), rate).sum() * 0.02 > 2.9


def test_only_a_line_that_drags_or_rushes_is_changed():
    from pacing import haste
    rate = 24000
    talk = lambda seconds: (0.2 * np.sin(2 * np.pi * 180 * np.arange(int(seconds * rate)) / rate)).astype(np.float32)
    assert haste(talk(4.0), rate, 10) == 1 and haste(talk(5.0), rate, 10, breaths=1.0) == 1 and 1.05 < haste(talk(4.55), rate, 10) < 1.1 and haste(talk(9), rate, 10) == 1.1 and haste(talk(3), rate, 1) == 1
    fast = Tempo(rate, haste(talk(4.55), rate, 10)).feed(talk(4.55), last=True)
    assert 4.05 < len(fast) / rate < 4.35
    assert 0.92 < haste(talk(3.4), rate, 10) < 0.97 and haste(talk(2.0), rate, 10) == 0.87
    calm = Tempo(rate, haste(talk(3.3), rate, 10)).feed(talk(3.3), last=True)
    assert 3.45 < len(calm) / rate < 3.7
