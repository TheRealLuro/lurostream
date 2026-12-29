"""What the twin remembers about viewers and about this stream. Kept in <data>/viewers.json on this PC."""
import json
import time
from pathlib import Path

from situations import called

KEEP = 5  # messages from each viewer
AWAY = 3 * 3600  # seconds. Whoever was here less than that ago was here on this stream, even when the voice was started again in between


class Memory:
    def __init__(self, file=None):
        self.file, self.topics, self.today, self.lines = Path(file) if file else None, [], {}, []
        self.people = json.loads(self.file.read_text(encoding="utf-8")) if self.file and self.file.exists() else {}
        self.began = time.time()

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

    def chat(self, name, text, answer=None):
        p = self.person(name)
        p["said"] = (p["said"] + [{"them": text, "you": answer}])[-KEEP:]

    def about(self, name, gift=False):
        """What is worth knowing before talking to somebody, or nothing. A reaction to a gift is about what just happened, so only an old score counts there.
        How often somebody was here stays out: it was read out like a file ("You have been here six times")."""
        p, t = self.people.get(name), self.today.get(name)
        if not p or not t:
            return ""
        out = []
        if p["ended"]:
            out.append(f"once ended a streak of {p['ended']}")
        if p["hurt"] + p["helped"] > 1 and not gift:
            out.append("mostly tries to make you lose" if p["hurt"] > p["helped"] * 1.5 else "mostly helps you" if p["helped"] > p["hurt"] * 1.5 else "sometimes helps and sometimes hurts you")
        if p["said"] and not gift:
            out.append("said earlier: " + "; ".join(f'"{s["them"]}"' for s in p["said"][-2:]))
        return f"What you remember about {called(name)}: {', '.join(out)}." if out else ""

    def here(self, within=300):
        """Who wrote or sent something in the last minutes, so they are most likely still watching."""
        return [name for name, t in self.today.items() if time.time() - t["at"] < within]

    def somebody(self, dice):
        """A viewer to bring up, with the reason. Only people who did something on this stream."""
        found = []
        for name, t in self.today.items():
            p, ago = self.people[name], time.time() - t["at"]
            if p["ended"] and t["gifts"]:
                found.append((name, f"they ended a streak of {p['ended']} and you did not forget."))
            elif t["gifts"] >= 2:
                found.append((name, f"they sent {t['gifts']} gifts today and {'you are still alive' if p['hurt'] >= p['helped'] else 'you owe them one'}."))
            elif t["gifts"] and ago > 60:
                found.append((name, "they went quiet after one gift. Maybe they gave up."))
        return dice.choice(found) if found else None

    def save(self):
        if self.file:
            part = self.file.with_suffix(".part")
            part.write_text(json.dumps(self.people, indent=1, ensure_ascii=False), encoding="utf-8")
            part.replace(self.file)
