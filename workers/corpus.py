"""The owner's own answers with the situation each one was a reaction to. Luro learns from these how the owner reacts.

Usage: python workers/corpus.py <data folder>
Writes <data>/corpus.json: a list of {"id", "kind", "user", "message", "mood", "speed", "said"}. "said" is the text with "..."
where the owner paused, taken from the newest voice training (see timing.py), or the plain text for newer answers.
"""
import json
import re
import sys
from pathlib import Path

from spoken import spoken

# Never shown to Luro as an example, because on a stream they could be taken for real threats. The filter blocks them too.
UNSAFE = re.compile(r"\b(?:where (?:he|she|they|you) lives?|find (?:his|her|their|your) (?:house|address)|take care of (?:him|her|them)|"
                    r"(?:kill|hurt) (?:him|her|them|you|your\s?sel(?:f|ves)|my\s?self)|kys)\b", re.I)
KINDS = {"just-talking": "chat", "normal-chat": "chat", "game-suggestions": "chat", "trolls": "chat", "opinions": "chat", "dodging-politics": "chat",
         "gifts-and-follows": "gift", "good-game-moments": "good moment", "bad-game-moments": "bad moment", "teasing-chat": "quiet"}


def situation(kind, user, message):
    """What happened, as Luro reads it."""
    if kind == "quiet":
        return f"Nothing is going on, so you keep the stream alive: {message}"
    if kind == "join":
        return message
    who = {"chat": "{user} says", "gift": "{user}"}.get(kind, "Something good happens in the game" if kind == "good moment" else
                                                          "Something bad happens in the game")
    if kind in ("good moment", "bad moment"):
        return f"{who}, and {user} did it: {message}" if user else f"{who}: {message}"
    return f"{who.format(user=user or 'Somebody')}: {message}" if kind == "chat" else f"{who.format(user=user or 'Somebody')} {message}"


PRIVATE = "just-talking"  # what the owner tells a friend. It shows how they talk, but the stories are not for the stream


def build(data):
    data, timed = Path(data), {}
    for file in sorted((data / "voices/made").glob("*/clips.json"), key=lambda f: f.stat().st_mtime):
        for c in json.loads(file.read_text(encoding="utf-8")):
            if c.get("said"):
                timed[c["id"]] = c
    rows = []
    for file in sorted((data / "lines").glob("*.json")):
        item = json.loads(file.read_text(encoding="utf-8"))
        line, text = item["line"], spoken(item["line"]["text"])
        if item["status"] != "kept" or not text or UNSAFE.search(text):
            continue
        groups = [g.split("-", 1) for g in item["groups"]]
        mood = next((name for what, name in groups if what == "voice"), "chill")
        about = next((name for what, name in groups if what == "reaction"), "normal-chat")
        same = timed.get(item["id"], {})
        same = same if same.get("text") == text else {}  # the owner may have corrected the text since
        rows.append({"id": item["id"], "kind": KINDS.get(about, "chat"), "about": about, "user": line["chat_user"],
                     "message": line["chat_message"], "mood": "chill" if mood == "whisper" else mood,
                     "speed": same.get("speed") or "normal", "said": same.get("said") or text})
    return rows


def main(data):
    rows = build(data)
    (Path(data) / "corpus.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "answers")


if __name__ == "__main__":
    main(sys.argv[1])
