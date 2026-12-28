"""Makes a voice pause exactly where it should. A voice model only half follows directions about pauses, so the parts between "..."
are spoken one by one with a real pause in between, and every other silence is kept as short as the owner's.
"""
import re

import numpy as np

SHORT = 0.2  # seconds: the longest silence without a "...". The owner's pauses from 0.35 s are the ones that get a "..."
PAUSE = 0.4  # seconds, plus the soft end and start around it. The owner's usual pause is 0.5 s
ROOM = 0.001  # hardly more than silence. At 0.01 the pauses inside a line were heard as hiss
FRAME = 0.01


def parts(text):
    """The text between pauses. A part of one word would come out garbled, so it stays with the next one."""
    found = [p.strip() for p in re.split(r"\.{3,}|…", text) if re.search(r"\w", p)]
    out = []
    for p in found:
        if out and len(re.findall(r"[\w']+", out[-1])) < 2:
            out[-1] = out[-1].rstrip(",.;:") + ", " + p
        else:
            out.append(p)
    if len(out) > 1 and len(re.findall(r"[\w']+", out[-1])) < 2:
        last = out.pop()
        out[-1] = out[-1].rstrip(",.;:") + ", " + last
    return [p if p[-1] in ".?!" else p.rstrip(",;:") + "." for p in out]


class Pacer:
    """Give it the sound piece by piece and play what comes back. Silence is held back until it is clear how long it gets."""

    def __init__(self, rate, pause=PAUSE, short=SHORT):
        self.size, self.short, self.pause = int(rate * FRAME), int(rate * short), int(rate * pause)
        self.rest = self.held = np.zeros(0, np.float32)
        self.loud, self.talked, self.waiting = 0.05, False, False
        self.dice = np.random.default_rng(0)

    def feed(self, piece):
        x = np.concatenate([self.rest, np.asarray(piece, np.float32)])
        whole = len(x) // self.size * self.size
        self.rest, out = x[whole:], []
        for f in x[:whole].reshape(-1, self.size):
            level = float(np.sqrt(np.mean(f * f)))
            self.loud = max(self.loud, level)
            if level < 0.04 * self.loud:
                self.held = np.concatenate([self.held, f])
                continue
            if self.waiting:
                out.append(self.room(self.pause))
            if self.talked and not self.waiting:
                out.append(self.shorten(self.held))
            elif len(self.held):
                out.append(self.held[-3 * self.size:])  # the soft start of the first sound
            self.held, self.talked, self.waiting = self.held[:0], True, False
            out.append(f)
        return np.concatenate(out) if out else np.zeros(0, np.float32)

    def room(self, size):
        """Soft noise, like a quiet room."""
        noise = np.convolve(self.dice.normal(size=size + 11), np.ones(12) / 12 ** 0.5, "valid")
        return (noise * ROOM * self.loud).astype(np.float32)

    def shorten(self, quiet):
        if len(quiet) <= self.short:
            return quiet
        half = self.short // 2
        return np.concatenate([quiet[:half], quiet[-half:]])

    def part_done(self):
        """The next sound comes after a pause. Returns the soft end of this part."""
        end = np.concatenate([self.held, self.rest])[:5 * self.size] if self.talked else self.held[:0]
        self.rest = self.held = self.held[:0]
        self.waiting = self.talked
        return end


class Tempo:
    """Speeds up sound piece by piece without changing its pitch (WSOLA): overlapping windows are moved closer together, each to
    where it fits the one before best."""

    def __init__(self, rate, speed):
        self.hop = int(rate * 0.02)
        self.size, self.reach, self.speed = 2 * self.hop, int(rate * 0.008), speed
        self.window = np.hanning(self.size + 1)[:-1].astype(np.float32)
        self.sound, self.tail, self.at, self.follow = np.zeros(0, np.float32), None, 0.0, 0

    def feed(self, piece, last=False):
        self.sound, out = np.concatenate([self.sound, np.asarray(piece, np.float32)]), []
        while int(self.at) + self.reach + self.size + self.hop <= len(self.sound):
            start = int(self.at)
            if self.tail is None:
                self.tail = self.sound[:self.hop] * self.window[self.hop:]
                out.append(self.sound[:0])
                start = 0
                block = self.sound[:self.size]
                out.append(block[:self.hop] * self.window[:self.hop] + self.tail)
            else:
                low = max(0, start - self.reach)
                wanted = self.sound[self.follow:self.follow + self.hop]
                area = self.sound[low:start + self.reach + self.hop]
                fit = np.correlate(area, wanted, "valid")
                energy = np.convolve(area * area, np.ones(self.hop), "valid")
                start = low + int(np.argmax(fit / np.sqrt(energy + 1e-6)))
                block = self.sound[start:start + self.size]
                out.append(block[:self.hop] * self.window[:self.hop] + self.tail)
            self.tail, self.follow = block[self.hop:] * self.window[self.hop:], start + self.hop
            self.at += self.hop * self.speed
            drop = min(int(self.at) - self.reach, self.follow)
            if drop > self.size:
                self.sound, self.at, self.follow = self.sound[drop:], self.at - drop, self.follow - drop
        if last:
            rest = self.sound[self.follow:]
            if self.tail is not None and len(rest) >= self.hop:
                rest = rest.copy()
                rest[:self.hop] = rest[:self.hop] * self.window[:self.hop] + self.tail
            out.append(rest)
            self.sound, self.tail, self.at, self.follow = self.sound[:0], None, 0.0, 0
        return np.concatenate(out) if out else np.zeros(0, np.float32)


STEP = 0.02  # seconds


def sounding(sound, rate):
    """Which 20 ms steps of a line have a voice in them."""
    size = int(rate * STEP)
    level = np.sqrt((sound[:len(sound) // size * size].reshape(-1, size) ** 2).mean(1)) if len(sound) >= size else np.zeros(1)
    top = level.max()
    return level > 0.06 * np.sqrt((level[level > 0.15 * top] ** 2).mean()) if top > 1e-3 else np.zeros(len(level), bool)


def fault(sound, rate, words):
    """How wrong a spoken line is, 0 if it is fine. The voice now and then babbles on after the last word, stops for a second in the middle, or leaves
    words out. In 66 lines that were written down again, all 4 that babbled took longer than 0.55 seconds a word and 2.2 on top, and 1 of the other 62 did."""
    on = sounding(sound, rate)
    if not on.any():
        return 100.0
    first, last = np.flatnonzero(on)[[0, -1]]
    hole = most = 0
    for v in on[first:last + 1]:
        hole = 0 if v else hole + 1
        most = max(most, hole)
    talked = on.sum() * STEP
    return max(0.0, len(sound) / rate - 0.55 * words - 2.2) + max(0.0, most * STEP - 1.2) + 10 * max(0.0, 0.14 * words - talked)


def shortened(sound, rate, words):
    """A line that babbles on, cut where the voice rests for the first time after it had enough time for all its words."""
    on, size = sounding(sound, rate), int(rate * STEP)
    enough = int((0.42 * words + 0.4) / STEP)
    end = next((i for i in range(enough, len(on) - 6) if not on[i:i + 6].any()), None)
    if end is None:
        return sound
    out = sound[:(end + 3) * size].copy()
    fade = min(len(out), 3 * size)
    out[-fade:] *= np.linspace(1, 0, fade, dtype=out.dtype)
    return out


def haste(sound, rate, words, breaths=0.0, calm=0.33, goal=0.47, most=1.1, least=0.9):
    """How much faster a line that drags has to be, or slower (under 1) if it rushes. The voice takes 0.34 to 0.51 seconds a word, and lines that differ that much
    after each other were heard as jumpy, and lines that are all alike as a robot. Between `calm` and `goal` nothing is touched, and much more than 10 % either way would be heard. The
    owner needs 0.23 to 0.49, half the time 0.28 to 0.38. `breaths` are the seconds of pause between its sentences, which do not count."""
    on = np.flatnonzero(sounding(sound, rate))
    if len(on) < 2 or words < 3:  # one long shout is not slow
        return 1.0
    pace = max(0.0, (on[-1] - on[0]) * STEP - breaths) / words
    return float(np.clip(pace / goal, 1.0, most) if pace > calm else max(pace / calm, least))
