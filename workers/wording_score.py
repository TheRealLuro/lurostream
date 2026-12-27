# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22"]
# ///
"""Scores how much Luro's words are like the owner's, from 0 (Luro without the owner's answers) to 1 (the owner).

Luro answers situations the owner has answered too, without being shown any of the owner's answers to them.
words:   the everyday words used, and how often.
phrases: how many of its word pairs the owner has used in other answers.
flow:    how long answers and sentences are, and how much is repeated.
opening: the word an answer starts with.
"copied" is the longest run of words taken from one of the owner's other answers. A long run means it repeats, not reacts.
Usage: uv run --script workers/wording_score.py <data folder> <Luro's address> [how many situations]
Writes <data>/wording.json with every answer next to the owner's.
"""
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

PARTS = ("words", "phrases", "flow", "opening")


def split(text):
    return re.findall(r"[a-z']+", text.lower())


def shared(a, b):
    a, b = np.array(a, float), np.array(b, float)
    return float(np.minimum(a / max(a.sum(), 1e-9), b / max(b.sum(), 1e-9)).sum())


def alike(some, rest):
    """How alike two sets of answers are, each part from 0 to 1."""
    a, b = [split(t) for t in some], [split(t) for t in rest]
    usual = [w for w, _ in Counter(w for t in b for w in t).most_common(120)]
    count = lambda sets, keys: (lambda c: [c[k] for k in keys] + [sum(c.values()) - sum(c[k] for k in keys)])(Counter(w for t in sets for w in t))
    pairs = {p for t in b for p in zip(t, t[1:])}
    mine = [p for t in a for p in zip(t, t[1:])]
    size = lambda texts: np.histogram([min(len(split(t)), 79) for t in texts], 8, (0, 80))[0]
    line = lambda texts: np.histogram([min(len(split(s)), 23) for t in texts for s in re.split(r"[.!?]+", t) if split(s)], 8, (0, 24))[0]
    again = lambda sets: np.histogram([1 - len(set(t)) / len(t) for t in sets if t], 6, (0, 0.75))[0]
    firsts = [w for w, _ in Counter(t[0] for t in b if t).most_common(15)]
    start = lambda sets: (lambda c: [c[w] for w in firsts] + [sum(c.values()) - sum(c[w] for w in firsts)])(Counter(t[0] for t in sets if t))
    return {"words": shared(count(a, usual), count(b, usual)), "phrases": float(np.mean([p in pairs for p in mine])) if mine else 0.0,
            "flow": float(np.mean([shared(size(some), size(rest)), shared(line(some), line(rest)), shared(again(a), again(b))])),
            "opening": shared(start(a), start(b))}


def copied(text, shown):
    """The longest run of words that is also in one of the shown answers."""
    words, best = split(text), 0
    for other in shown:
        inside = " " + " ".join(split(other)) + " "
        for i in range(len(words)):
            while i + best < len(words) and " " + " ".join(words[i:i + best + 1]) + " " in inside:
                best += 1
    return best


def scores(answers, plain, owner, left_out, rounds=200):
    """`owner` are all of the owner's answers, `left_out` those that belong to the same situations as `answers`."""
    rest, dice = [t for t in owner if t not in set(left_out)], np.random.default_rng(0)
    own = []
    for _ in range(rounds):
        order = dice.permutation(len(owner))
        n = len(answers)
        own.append(list(alike([owner[i] for i in order[:n]], [owner[i] for i in order[n:]]).values()))
    middle, varies, floor, got = np.median(own, 0), np.std(own, 0), alike(plain, rest), alike(answers, rest)
    out, give = {}, {}
    for p, m, v in zip(PARTS, middle, varies):
        gap = max(m - floor[p], 0.02)
        out[p], give[p] = round(float(np.clip((got[p] - floor[p]) / gap, 0, 1)), 3), round(float(v / gap), 3)
    return {"all": round(float(np.mean(list(out.values()))), 3), **out}, give


def main(data, address, many=48):
    from brain import Brain
    from corpus import situation

    sys.stdout.reconfigure(encoding="utf-8")
    brain = Brain(data, address)
    order = np.random.default_rng(1).permutation(len(brain.answers))[:int(many)]
    picked = [brain.answers[i] for i in order]
    tested, by = {a["id"] for a in picked}, {a["id"]: a["said"] for a in brain.answers}

    def answer(job):
        n, a, generic = job
        return brain.reply(a["kind"], a["user"], a["message"], without=tested, generic=generic, seed=n)

    with ThreadPoolExecutor(4) as pool:
        like = list(pool.map(answer, [(n, a, False) for n, a in enumerate(picked)]))
        plain = list(pool.map(answer, [(n, a, True) for n, a in enumerate(picked)]))
    got, give = scores([r["text"] for r in like], [r["text"] for r in plain], list(by.values()), [a["said"] for a in picked])
    runs = [copied(r["text"], [t for i, t in by.items() if i not in tested]) for r in like]
    rows = [{"situation": situation(a["kind"], a["user"], a["message"]), "you": a["said"], "twin": r["text"], "mood": r["mood"], "speed": r["speed"],
             "your_mood": a["mood"], "generic": p["text"], "copied": c} for a, r, p, c in zip(picked, like, plain, runs)]
    (Path(data) / "wording.json").write_text(json.dumps({"scores": got, "give": give, "answers": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("scores", got, "\ngive or take", give)
    print(f"copied words in a row: usual {np.median(runs):.0f}, longest {max(runs)}; over 10 in {sum(r > 10 for r in runs)} of {len(runs)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
