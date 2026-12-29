"""What good lines look like, for Luro to learn from: whole thoughts that somebody who only hears them can follow.

They are written by hand in the way the owner talks (lines_events.txt has every event, lines_talk.txt the rest). The owner's own recorded reactions carry
their style, but they were made without a game on the screen, so many of them never say what happened.
"""
import json
from pathlib import Path

from situations import BIG, DID

NAMES = "Kody Rosa Jules Theo Wes Pia Nico Sam Ash Kev Dana Milo Bo Remy Gus Ivy Lou Finn Hana Ravi Skye Tara Ezra Noor".split()


def own(data):
    """The owner's own answers that somebody else can follow: `<data>/own_lines.txt`, plus live comment->response
    (`live_comment_pairs.jsonl`) and gift->response (`live_gift_pairs.jsonl`) pairs captured during live streams."""
    data = Path(data).resolve()
    out = []
    file = data / "own_lines.txt"
    if file.exists():
        text = file.read_text(encoding="utf-8")
        split_rows = lambda w: [[x.strip() for x in r.split("|")] for r in text.splitlines() if r.count("|") == w - 1 and not r.startswith("#")]
        out.extend(dict(kind="chat", about=message, user="", message=message, mood=mood, said=said) for message, mood, said in split_rows(3))
        for i, (kind, message, mood, said) in enumerate(split_rows(4)):
            who = NAMES[(5 * i + 3) % len(NAMES)] if "{n}" in said else ""
            out.append(dict(kind=kind, about=message, user=who, message=message + ".", mood=mood, said=said.replace("{n}", who)))
    seen_ids = set()
    for fname, default_kind in (("live_comment_pairs.jsonl", "chat"), ("live_gift_pairs.jsonl", "gift")):
        p = data / fname
        if p.exists():
            for raw in p.read_text(encoding="utf-8").splitlines():
                if not raw.strip():
                    continue
                rec = json.loads(raw)
                cid = rec.get("clip_id")
                if cid and cid in seen_ids:
                    continue
                if cid:
                    seen_ids.add(cid)
                msg = rec.get("comment_text") or rec.get("gift_name") or ""
                said = rec.get("response_text") or ""
                if not said or not msg:
                    continue
                if default_kind == "gift":
                    coins = rec.get("coins") or 0
                    msg_fmt = f"sent {msg} ({coins} coins)" if coins else f"sent {msg}"
                    who = rec.get("gift_user") or "somebody"
                else:
                    msg_fmt = msg
                    who = rec.get("comment_user") or "somebody"
                out.append(dict(
                    kind=default_kind,
                    about=msg,
                    user=who,
                    message=msg_fmt,
                    mood=rec.get("mood") or "chill",
                    said=said,
                ))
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
