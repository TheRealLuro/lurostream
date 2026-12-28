"""Cleans a spoken line: the groans go, and its own pauses and breaths stay.

The voice model groans or mumbles before the first word, after the last one and between two sentences, up to two seconds and as loud as the words. A program that
writes speech down skips that, so no check of the text finds it.
A small speech model on the processor (wav2vec2-base-960h, Apache-2.0) finds where each word is in the sound. What is loud between two words and is none of them is replaced by silence.
Every sentence once got a pause of a third to half a second of pure silence after it. That was heard as a robot: in 57 of 100 cases the owner goes right on
with the next sentence, and stops for longer only where the text has "...". The voice does the same by itself, because it learned from that.
Its 8-bit version is no good here: it heard nothing at all in every sixth line, and then the places of the words are made up.
"""
import json
import re
from pathlib import Path

import numpy as np

from timing import place

MODEL = Path(__file__).resolve().parent.parent / "models/wav2vec2"
END = re.compile(r"[.!?]+[\"']?$")
SHORT, LONG = 0.14, 0.3  # seconds: a breath in a line that has none, and what stays of a groan
REST = {"...": 0.75, "end": 0.42, "": 0.3}  # the longest pause after "...", after a sentence, and anywhere else. Nine in ten of the owner's are shorter
AIR = 4.5  # seconds of talk after which a person has to breathe
GROAN = 0.45  # louder than this part of the words for a tenth of a second, a sound between them is a groan. The voice's own breaths are at 0.1 to 0.4, and a person has them too
SIZE = 0.01
CLEAR = 0.7  # how well the words must be heard, 0 to 1. In 40 lines of the voice only broken ones were under 0.75; the owner's own shouting is at 0.6 to 0.9


class Ear:
    def __init__(self, folder=MODEL, threads=4):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.model = ort.InferenceSession(str(Path(folder) / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self.letters = json.loads((Path(folder) / "vocab.json").read_text(encoding="utf-8"))

    def words(self, sound, rate, text):
        """(first, last second) of every word of the text, or None for a word that has no letters. `self.clear` is then how well each word was heard, 0 to 1."""
        self.clear = []
        at = np.arange(0, len(sound) / rate, 1 / 16000)
        x = np.interp(at, np.arange(len(sound)) / rate, sound).astype(np.float32)
        x = (x - x.mean()) / (x.std() + 1e-7)
        scores = self.model.run(None, {self.model.get_inputs()[0].name: x[None]})[0][0]
        scores = scores - np.log(np.exp(scores - scores.max(-1, keepdims=True)).sum(-1, keepdims=True)) - scores.max(-1, keepdims=True)
        tokens, owner, words = [], [], text.split()
        for i, word in enumerate(words):
            if plain := re.sub(r"[^A-Z']", "", word.upper()):
                if tokens:
                    tokens.append(self.letters["|"]), owner.append(None)
                tokens += [self.letters[c] for c in plain]
                owner += [i] * len(plain)
        if not tokens or 2 * len(tokens) + 1 > 2 * len(scores):
            return None
        found, step, sure = {}, len(x) / 16000 / len(scores), {}
        for i, token, frames in zip(owner, tokens, place(scores, tokens, self.letters["<pad>"])):
            if i is not None:
                sure.setdefault(i, []).append(float(np.exp(scores[frames[0]:frames[1], token].max())) if frames else 0.0)
            if i is not None and frames:
                a, b = found.get(i, frames)
                found[i] = min(a, frames[0]), max(b, frames[1])
        self.clear = [float(np.mean(sure[i])) if i in sure else None for i in range(len(words))]
        return [(found[i][0] * step, found[i][1] * step) if i in found else None for i in range(len(words))]


def breathe(sound, rate, text, times, dice):
    """Gives (the clean line, the seconds at which each sentence but the last is over, all the seconds of breath that are in it)."""
    words, size = text.split(), int(rate * SIZE)
    known = [(i, t) for i, t in enumerate(times or []) if t]
    if len(times or []) != len(words) or not known or len(sound) < 10 * size:
        return sound, [], 0.0
    level = np.sqrt((sound[:len(sound) // size * size].reshape(-1, size) ** 2).mean(1))
    level = np.convolve(level, np.ones(3) / 3, "same")
    usual = float(np.median([level[int(a / SIZE):int(b / SIZE) + 1].max(initial=0) for _, (a, b) in known])) + 1e-9
    frame = lambda t: int(np.clip(t / SIZE, 0, len(level)))

    def over(end, limit):
        """Where the sound of a word is over. The model hears the last letter early, and a word can be drawn out."""
        a, b = frame(end + 0.05), frame(min(limit, end + 0.7))
        if b <= a:
            return a
        soft = level[a:b] < 0.12 * usual
        found = next((k for k in range(len(soft) - 2) if soft[k:k + 3].all()), None)
        return a + (found if found is not None else int(level[a:frame(min(limit, end + 0.4))].argmin()))

    def begins(start, limit):
        a, b = max(frame(start - 0.2), limit), max(frame(start - 0.03), limit + 1)
        return min(a + int(level[a:b].argmin()), len(level)) if len(level[a:b]) else limit

    pieces, pauses, first, talked = [], [], begins(known[0][1][0], 0), known[0][1][0]
    for (i, one), (k, two) in zip(known, known[1:]):
        kind = "..." if any(w.endswith("...") for w in words[i:k]) else "end" if any(END.search(w) for w in words[i:k]) else ""
        a = over(one[1], two[0] - 0.02)
        b = begins(two[0], a)
        gap = (b - a) * SIZE
        if gap >= SHORT:
            talked = two[0]
        breathless = kind and gap < SHORT and one[1] - talked > AIR
        groan = (level[a:b] > GROAN * usual).sum() >= 10
        if not (groan or breathless or gap > REST[kind]) or level[min(a, len(level) - 1)] > 0.35 * usual:  # fine as it is, or said as one word: a cut would be heard
            if kind:
                pieces.append((first, a)), pauses.append((None, True))
                first = a
            continue
        rest = dice.uniform(SHORT, LONG) if kind != "..." else dice.uniform(0.4, 0.6)
        if not groan and not breathless:  # its own quiet stays at both ends, and only the middle goes
            half = int(rest / 2 / SIZE)
            a, b, rest = a + half, b - half, 0.0
        pieces.append((first, a)), pauses.append((rest, bool(kind)))
        first, talked = b, two[0]
    pieces.append((first, over(known[-1][1][1], len(sound) / rate)))
    out, ends, at = [], [], 0.0
    for n, (a, b) in enumerate(pieces):
        piece = sound[a * size:max(b, a + 1) * size].copy()
        cut = lambda k: k < 0 or k >= len(pauses) or pauses[k][0] is not None
        up, down = min(len(piece), int(rate * 0.01)), min(len(piece), int(rate * 0.03))
        if cut(n - 1):
            piece[:up] *= np.linspace(0, 1, up, dtype=np.float32)
        if cut(n):
            piece[-down:] *= np.linspace(1, 0, down, dtype=np.float32)
        out.append(piece)
        at += len(piece) / rate
        if n < len(pauses):
            if pauses[n][1]:
                ends.append(round(at + 0.05, 3))
            out.append(np.zeros(int((pauses[n][0] or 0) * rate), np.float32))
            at += pauses[n][0] or 0
    return np.concatenate(out), ends, sum(p or 0 for p, _ in pauses)
