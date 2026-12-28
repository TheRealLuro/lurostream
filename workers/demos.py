"""What good lines look like, for Luro to learn from: whole thoughts that somebody who only hears them can follow.

They are written by hand in the way the owner talks (lines_events.txt has every event, lines_talk.txt the rest). The owner's own recorded reactions carry
their style, but they were made without a game on the screen, so many of them never say what happened.
"""
from pathlib import Path

from situations import BIG, DID

NAMES = "Kody Rosa Jules Theo Wes Pia Nico Sam Ash Kev Dana Milo Bo Remy Gus Ivy Lou Finn Hana Ravi Skye Tara Ezra Noor".split()


def own(data):
    """The owner's own answers that somebody else can follow, picked by hand: <data>/own_lines.txt, "comment | mood | what they said". What they said in a game
    has "good moment" or "bad moment" in front, and {n} where the name of the viewer goes."""
    file = Path(data).resolve() / "own_lines.txt"
    if not file.exists():
        return []
    out = [dict(kind="chat", about=message, user="", message=message, mood=mood, said=said) for message, mood, said in rows(file, 3)]
    for i, (kind, message, mood, said) in enumerate(rows(file, 4)):
        who = NAMES[(5 * i + 3) % len(NAMES)] if "{n}" in said else ""
        out.append(dict(kind=kind, about=message, user=who, message=message + ".", mood=mood, said=said.replace("{n}", who)))
    return out


def rows(name, width):
    text = (Path(__file__).resolve().parent / name).read_text(encoding="utf-8")
    return [[x.strip() for x in r.split("|")] for r in text.splitlines() if r.count("|") == width - 1 and not r.startswith("#")]


def every(pick=None):
    """All of them as {kind, about, user, message, mood, said}. `about` is the same for lines that react to the same thing. `pick` chooses who did it."""
    out = []
    for i, (sign, event, mood, said) in enumerate(rows("lines_events.txt", 4)):
        who = pick() if pick else NAMES[(7 * i) % len(NAMES)]
        out.append(dict(kind="good moment" if sign == "+" else "bad moment", about=event, big=sign == "!", user=who, message=DID[event] + "." + (f"\n[{BIG}]" if sign == "!" else ""), mood=mood, said=said.replace("{n}", who)))
    return out + [dict(kind=kind, about=message, user=who, message=message, mood=mood, said=said) for kind, who, message, mood, said in rows("lines_talk.txt", 5)]


LINES = every()
