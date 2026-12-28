"""Finds the owner's own sayings in everything they recorded, so Luro learns new ones without anybody typing them in.

A phrase counts when the owner says it in several answers and the language model agrees that it is a way of talking and not just grammar.
What was found, and what was asked before, is kept in <data>/lingo.json. That file belongs to the owner and stays on this PC.
"""
import json
import re
from collections import Counter
from pathlib import Path

from limits import allowed
from style import CALLS, SAYINGS, said_in, words

LEAST = {1: 4, 2: 4, 3: 3, 4: 3, 5: 3}  # in so many different answers a phrase of this length has to be
SURE = 1.0  # how sure the model has to be, see Brain.odds
MOST = 60  # new phrases to ask about at once
EDGE = set("a an the and or but so to of in on at for with is are was were be been am i i'm it's it he she they we you your my me that this there".split())  # hardly any saying is only made of these

PLAIN = set("oh no yes yeah nah um uh hmm ah haha ha ho hey hi like well okay ok really very just right now thing things good great nice big people guys game stream chat video thank thanks please actually totally".split())  # everybody says these
OPEN = set("a an the and or but so to of in on at for with from by is are was were be been am i i'm i've i'd i'll it's he he's she she's they they're we we're my your his her their don't doesn't didn't can't not if when because than as would could should will have has had get got gonna".split())  # a phrase that stops here is cut in half
LOOSE = set("a an and or but so of to than because if when is are was were be".split())  # and one that starts here began earlier

CHECK = [("oh my gosh", "yes"), ("in the game", "no"), ("you know what", "yes"), ("i was like", "yes"), ("a lot of", "no"), ("on god", "yes"), ("i want", "no"), ("no way", "yes"), ("all that", "no"), ("finna", "yes"),
         ("going there", "no"), ("say less", "yes"), ("the video", "no"), ("then i went", "no"), ("i'm dead", "yes"), ("deadass", "yes"), ("pineapple", "no"), ("that's what i'm saying", "yes"), ("my friend", "no"), ("bruh", "yes"),
         ("off the stream", "no"), ("like i said", "yes"), ("really good", "no"), ("straight up", "yes"), ("for the roses", "no"), ("you feel me", "yes"), ("some people", "no"), ("bet", "yes"), ("played", "no"), ("hold up", "yes"),
         ("i don't get", "no"), ("it is what it is", "yes"), ("that right there", "no"), ("goated", "yes"), ("know it's", "no"), ("my guy", "yes"), ("this one", "no"), ("trippin", "yes")]
RULES = ("You get a word or phrase that somebody says a lot. Answer yes if it is part of their personal way of talking: slang, a catchphrase, an exclamation, a filler or a figure of speech. "
         "Answer no if it is only ordinary words that everybody needs, or a piece of a sentence.")
ASK = [{"role": "system", "content": RULES}] + [m for q, a in CHECK for m in ({"role": "user", "content": q}, {"role": "assistant", "content": a})]


def covered(phrase, texts):
    """Mostly said as a part of something that is known already, like "know what i" in "you know what, I"."""
    find, hits, inside = re.compile(rf"\b{re.escape(phrase)}\b"), 0, 0
    known = [re.compile(p) for p in {**CALLS, **SAYINGS}.values()]
    for t in texts:
        plain = t.lower().replace("\u2019", "'").replace(",", "")
        spans = [m.span() for k in known for m in k.finditer(plain)] if find.search(plain) else []
        for m in find.finditer(plain):
            hits += 1
            inside += any(a < m.end() and m.start() < b for a, b in spans)
    return hits > 0 and inside >= 0.5 * hits


def candidates(texts):
    """{phrase: in how many answers} for everything that comes up often, longest first."""
    seen = Counter()
    for t in texts:
        ws = [w for part in re.split(r"[.!?]+", t) for w in [*words(part), "|"]]  # a phrase does not go on in the next sentence
        seen.update({" ".join(ws[i:i + n]) for n in LEAST for i in range(len(ws) - n + 1) if "|" not in ws[i:i + n]})
    fine = lambda ws: not set(ws) <= EDGE | PLAIN and len(set(ws)) == len(ws) and ws[-1] not in OPEN and ws[0] not in LOOSE
    often = {p: k for p, k in seen.items() if k >= LEAST[len(p.split())] and fine(p.split()) and allowed(p) and not covered(p, texts)}
    return dict(sorted(often.items(), key=lambda x: (-len(x[0].split()), -x[1])))


def trimmed(found):
    """Without pieces of a longer saying, like "my gosh" when it is nearly always "oh my gosh"."""
    out = {}
    for p, k in sorted(found.items(), key=lambda x: -len(x[0].split())):
        if not any(f" {p} " in f" {long} " and n >= 0.6 * k for long, n in out.items()):
            out[p] = k
    return out


def load(data):
    file = Path(data) / "lingo.json"
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sayings": {}, "asked": {}}


def update(data, texts, ask, most=MOST):
    """Looks through all answers and asks about phrases that were never asked before. `ask(before, question)` says how sure the model is that the answer is yes.
    Gives {saying: in how many answers}, the most used first."""
    kept, often = load(data), candidates(texts)
    asked = kept["asked"]
    new = [p for p in sorted(often, key=lambda p: -often[p] * len(p.split())) if p not in asked]
    for p in new[:most]:
        asked[p] = round(float(ask(ASK, p)), 1)
    sayings = trimmed({p: often[p] for p in often if asked.get(p, -9) >= SURE})
    out = {"sayings": dict(sorted(sayings.items(), key=lambda x: -x[1])), "asked": asked}
    if out != kept or new:
        file = Path(data) / "lingo.json"
        part = file.with_suffix(".part")
        part.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        part.replace(file)
    return out["sayings"]


def learn(sayings):
    """From now on these count as sayings, next to the ones style.py knows already."""
    for p in sayings:
        SAYINGS.setdefault(p, rf"\b{re.escape(p)}\b")


def counted(texts, found):
    """{saying: in how many answers} for everything Luro knows of how the owner talks."""
    known = {**SAYINGS, **{p: rf"\b{re.escape(p)}\b" for p in found}}
    return dict(Counter(k for t in texts for k in said_in(t, known)))
