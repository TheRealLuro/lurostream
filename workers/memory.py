"""What the twin remembers about viewers and about this stream. Kept in <data>/viewers.json on this PC."""
import json
import re
import time
from pathlib import Path

from situations import WISH, called

DARES = re.compile(r"\b(?:lose|losing|lost|fail\w*|die|dying|dead|crash\w*|mess(?:ing)? (?:up|you)|end (?:you|your|this|it)|your streak|cooked|trash|garbage|suck\w*|too easy)\b", re.I)
ABOUT_ME = re.compile(r"\b(?:i|i'm|im|i've|ive|my|mine)\b", re.I)
KEEP = 5  # messages from each viewer
AGAIN = 20 * 60  # seconds until the same thing about the same person may come up again
AWAY = 3 * 3600  # seconds. Whoever was here less than that ago was here on this stream, even when the voice was started again in between


class Memory:
    def __init__(self, file=None):
        self.file, self.topics, self.today, self.lines = Path(file) if file else None, [], {}, []
        self.people = json.loads(self.file.read_text(encoding="utf-8")) if self.file and self.file.exists() else {}
        self.used, self.talk = {}, None  # ideas for small talk and when they came up, and the last thing that somebody wrote with the answer to it
        self.lately = self.file and self.file.with_name(self.file.name.replace("viewers", "lately"))
        self.began, self.told = time.time(), {}  # `told`: what was brought up about whom, and when

    def person(self, name):
        new = name not in self.people
        p = self.people.setdefault(name, {"visits": 0, "gifts": 0, "coins": 0, "hurt": 0, "helped": 0, "ended": 0, "said": []})
        if name not in self.today:
            self.today[name] = {"new": new, "gifts": 0, "at": 0}
            p["visits"] += 1
        self.today[name]["at"] = p["seen"] = time.time()
        return p

    def old_friends(self):
        """Who wrote or sent something on an earlier stream. When it is not known when somebody was here, they are new: a wrong "welcome back" is worse than none."""
        return {name for name, p in self.people.items() if 0 < p.get("seen", 0) < time.time() - AWAY}

    def gift(self, m):
        p = self.person(m["user"])
        p["gifts"] += 1
        p["coins"] += m["coins"] * m["count"]
        p["helped" if m["kind"] == "help" else "hurt"] += 1
        self.today[m["user"]]["gifts"] += 1

    def ended(self, name, levels):
        p = self.person(name)
        p["ended"] = max(p["ended"], levels)

    def chat(self, name, text, answer=None, open=True):
        p = self.person(name)
        self.talk = {"user": name, "them": text, "you": answer, "at": time.time()} if answer and open else None
        p["said"] = (p["said"] + [{"them": text, "you": answer}])[-KEEP:]

    def about(self, name, gift=False, text=""):
        """What is worth knowing before talking to somebody, or nothing. A reaction to a gift is about what just happened, so only an old score counts there.
        How often somebody was here stays out: it was read out like a file ("You have been here six times"). So were three things at once and their old
        comments ("you always try to make me lose and you said this and that"), so it is one thing, once in a while. Of the comments only what they told about themselves counts.
        And only when the comment calls for it: asked where he is from, he talked about the streak that they once ended, because that stood there."""
        p, t = self.people.get(name), self.today.get(name)
        if not p or not t:
            return ""
        out = [f'told you: "{s["them"]}"' for s in p["said"][::-1] if ABOUT_ME.search(s["them"]) and len(s["them"].split()) > 3][:1] if not gift and len(text.split()) < 4 and not (DARES.search(text) or WISH.search(text)) else []
        game = gift or bool(DARES.search(text) or WISH.search(text))  # they want him to lose, so what they did to him belongs here
        if p["ended"] and game:
            out.append(f"once ended a streak of {p['ended']}")
        if p["hurt"] + p["helped"] > 1 and game and not gift:
            out.append("mostly tries to make you lose" if p["hurt"] > p["helped"] * 1.5 else "mostly helps you" if p["helped"] > p["hurt"] * 1.5 else "sometimes helps and sometimes hurts you")
        now = time.time()
        for fact in out:
            key = (name, fact.split(" a streak")[0])
            if now - self.told.get(key, -AGAIN) >= AGAIN:
                self.told[key] = now
                return f"What you remember about {called(name)}: {fact}."
        return ""

    def here(self, within=300):
        """Who wrote or sent something in the last minutes, so they are most likely still watching."""
        return [name for name, t in self.today.items() if time.time() - t["at"] < within]

    def somebody(self, dice):
        """A viewer to bring up, with the reason. Only people who did something on this stream."""
        found = []
        for name, t in self.today.items():
            p, ago = self.people[name], time.time() - t["at"]
            if p["ended"] and t["gifts"] and time.time() - self.told.get((name, "once ended"), -AGAIN) >= AGAIN:
                found.append((name, f"they ended a streak of {p['ended']} and you did not forget."))
            elif t["gifts"] >= 2:
                found.append((name, f"they sent {t['gifts']} gifts today and {'you are still alive' if p['hurt'] >= p['helped'] else 'you owe them one'}."))
            elif t["gifts"] and ago > 60:
                found.append((name, "they went quiet after one gift. Maybe they gave up."))
        found = [f for f in found if time.time() - self.told.get(f, -AGAIN) >= AGAIN]
        one = dice.choice(found) if found else None
        return one

    def brought_up(self, person):
        """`somebody` was only an idea among others. This one is really said."""
        self.told[person] = time.time()
        if "ended a streak" in person[1]:
            self.told[(person[0], "once ended")] = time.time()

    def keep(self, recent, greeted, fans):
        """What he said and whom he greeted lately. When the voice was started again in the middle of a stream, he went through the same ideas once more and said hello to the same people."""
        if self.file:
            lately = {"at": time.time(), "recent": [{k: r[k] for k in ("now", "mood", "speed", "text", "at")} for r in recent if "at" in r][-40:], "greeted": sorted(greeted), "fans": sorted(fans),
                      "used": [[*k, t] for k, t in self.used.items()], "told": [[*k, t] for k, t in self.told.items()], "topics": self.topics[-30:]}
            part = self.lately.with_suffix(".part")
            part.write_text(json.dumps(lately, ensure_ascii=False), encoding="utf-8")
            part.replace(self.lately)

    def back(self, within=1200):
        """That again, if it is from this stream, or nothing."""
        try:
            d = json.loads(self.lately.read_text(encoding="utf-8")) if self.file else {}
        except (OSError, ValueError):
            d = {}
        if not 0 <= time.time() - d.get("at", 0) < within:
            return {}
        self.used, self.told, self.topics = {tuple(k): t for *k, t in d["used"]}, {tuple(k): t for *k, t in d["told"]}, d["topics"]
        return d

    def save(self):
        if self.file:
            part = self.file.with_suffix(".part")
            part.write_text(json.dumps(self.people, indent=1, ensure_ascii=False), encoding="utf-8")
            part.replace(self.file)
