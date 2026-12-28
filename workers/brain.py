# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22"]
# ///
"""Writes what the twin says. Luro sees how the owner really reacted to the most similar situations, and answers the new one.

Starts Luro itself, unless it is given the address of a llama-server that runs already. Reads one JSON request per line: {"id", "kind", "user", "message"} with kind chat, gift,
good moment or bad moment, and answers {"id", "mood", "speed", "text", "like"}, or {"id", "error"}. "like" names the answers it
was shown. Usage: uv run --script workers/brain.py <data folder> [Luro's address]
"""
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from corpus import build, situation
from limits import CLAIMS, MACHINE, allowed, asks_if_real
from situations import EVENTS, hail, named
from spoken import spoken
from style import Style, flat, once, punch, repeats, words
from wording_score import copied

ROOT = Path(__file__).resolve().parent.parent
MOODS = ["chill", "hype", "laughing", "annoyed", "sarcastic", "shocked", "serious"]
SHAPE = {"type": "object", "additionalProperties": False, "required": ["mood", "speed", "text"], "properties": {
    "mood": {"enum": MOODS}, "speed": {"enum": ["slow", "normal", "fast"]}, "text": {"type": "string", "minLength": 2, "maxLength": 420}}}
RULES = """You are a live streamer talking out loud to your chat. Every answer in this conversation is something you really said.
React to the new situation the way you would: the same kind of words, energy, jokes and length as in your own answers.
Say something about what just happened. Do not reuse a whole old answer and do not sound like an assistant.
"..." is where you really pause, so put it only where you would stop. Never take a side in politics: dodge it like you do.
No emoji and no stage directions."""
LIVE = """You are the voice of one streamer. You are told what just happens on the stream, and you write what they say out loud, word for word, with how they say it in front: (mood, speed).
Real talk, not a caption, and about this exact thing. When something happens in the game you are loud and dramatic: bad things make you furious or shocked, good things make you scream for joy. In between you are relaxed.
Whole spoken sentences that hang together, and every line is built differently from the ones before. Slang only where it falls by itself, never two slang words in a row. Most lines do not end with a question.
What stands in brackets is for you alone, never read it out. Never take a side in politics. No emoji."""
REFLEX = """You are the voice of one streamer in the middle of a game. You are told what just hits them, and you write what they shout out loud, word for word, with how they say it in front: (mood, speed).
It is a reflex, not a comment. The first sound comes before the first thought. When it gets to them they say a word again and again. They talk to chat, to the mods and straight to whoever did it. They beg, brag, threaten for fun and take nothing calmly.
Never announce an event like a caption: say what it does to them. Every line goes another way than the ones before, with other words.
What stands in brackets is for you alone, never read it out. Never take a side in politics. No emoji."""
GENERIC = "You are a funny live streamer talking out loud to your chat. Answer in one to four short spoken sentences. No emoji, no stage directions."
ALWAYS = 40  # answers that are in every prompt. Luro reads them only once, so they cost no time
SHOWN = 8  # answers to the most similar situations
COPIED = 8  # more words in a row than this from one old answer is repeating, not reacting
THANKS = re.compile(r"\bthank|\bappreciate|\bthanks\b", re.I)
SHRUG = re.compile(r"(doesn.t|does not|didn.t|did not|don.t) (even )?(matter|affect|bother|care|do anything)|\bno big deal|\bit.s fine\b", re.I)
CHAT = ROOT / "hub/assets/chat.txt"
LIKE_ME = ROOT / "data/luro/like-me.gguf"  # what luro_train.py learned from the owner, if it was ever run
LIKE = 0.5  # how much of it counts. At full strength it talks like the owner, but loses sight of what is going on in the game


def start_luro():
    """Luro on the graphics card, about 3.5 GB. Gives the address and the running program."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([str(ROOT / "tools/llama.cpp/llama-server.exe"), "-m", str(ROOT / "models/luro/luro-nemotron-bolt-e4b-Q4_K_M.gguf"),
                               "-ngl", "99", "-c", "18432", "-np", "3", "--swa-full",  # keeps the examples in memory, one set for talking and two for events
                               *(["--lora-scaled", f"{LIKE_ME.relative_to(ROOT).as_posix()}:{LIKE}"] if LIKE_ME.exists() else []),
                                "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT,  # the add-on has to be a path without a colon
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sys.stderr)
    address = f"http://127.0.0.1:{port}"
    for _ in range(240):
        if server.poll() is not None:
            raise RuntimeError("Luro did not start. It needs about 3.5 GB of free graphics memory")
        try:
            with urllib.request.urlopen(address + "/health", timeout=1):
                return address, server
        except OSError:
            time.sleep(0.5)
    server.kill()
    raise RuntimeError("Luro took too long to start")


def opening(text):
    """The first two words, to notice two lines that start the same."""
    return re.findall(r"[a-z']+", text.lower())[:2]


HANGING = re.compile(r"(?:(?:(?<=[.!?])|,)\s*(?:and |but |so |like,? )*you know what[.!?]+)+$", re.I)  # announces something that never comes


def ended(text):
    """Without a last sentence that never came to its end."""
    return whole[0] if (whole := re.match(r".*[.!?]", text, re.S)) and len(whole[0].split()) > 2 else text


COUNTS = "two three four five six seven eight nine ten twenty hundred".split()


def miscounts(text, scene):
    """Says a number that nobody told it, like "six events" when there were four."""
    words_of = lambda t: re.findall(r"[a-z]+", spoken(t).lower())
    said, known, told = words_of(text), set(words_of(scene)), set(words_of(scene.split("\n")[0]))  # the level and the streak come later. They do not count events
    return sum(w in COUNTS and w not in (told if after in ("events", "things", "at", "gifts", "of") else known) for w, after in zip(said, said[1:] + [""]))


def steady(text, most):
    """At most so many written pauses. The owner stops once in 17 words, Luro after every shout, and the voice really waits at every one."""
    parts = re.split(r"\.\.\.+", text)
    out = parts[0]
    for i, p in enumerate(parts[1:], 1):
        rest = p.strip()
        out += ("..." if i <= most and rest else "." if not rest or rest[0].isupper() else ",") + p
    return out


def deaf(way, text):
    """Was told to call out to chat or the mods, and does not. Or to say something more than once, and says it once."""
    if not way:
        return 0
    calls = re.search(r"\b(chat|mods)\b", way, re.I) and not re.search(r"\b(chat|mods?|guys|everyone|everybody|y'all|you all)\b", text, re.I)
    return 2 * bool(calls) + 2 * bool(re.search(r"\b(again and again|over and over|more than once|twice)\b", way) and not repeats(words(text)))


def fresh(text, before):
    """Without whole sentences that were just said."""
    said = {re.sub(r"\W+", " ", part).strip().lower() for line in before[-4:] for part in re.split(r"(?<=[.!?])\s+", line)}
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(p for p in parts if len(p.split()) < 4 or re.sub(r"\W+", " ", p).strip().lower() not in said)


def chat_messages(text):
    """The hub's fake chat as (everything else, politics)."""
    calm, political, now = [], [], ""
    for line in map(str.strip, text.splitlines()):
        if line.startswith("["):
            now = line.strip("[]")
        elif line and not line.startswith("#") and now in ("normal", "opinion", "troll", "suggestion", "politics"):
            (political if now == "politics" else calm).append(line)
    return calm, political


def forgot(s, text):
    """The names a line should say and does not. When three or more people did something at once, one of them is enough, unless everybody asked something."""
    names = list(dict.fromkeys(s.get("names") or ()))
    missing = [n for n in names if not named(text, n)]
    return missing if s.get("every") or len(names) < 3 else names[:1] if len(missing) == len(names) else []


class Brain:
    def __init__(self, data, address):
        from picker import MiniLM

        self.address, self.answers = address, build(data)
        self.style = Style(self.answers)
        self.both = ThreadPoolExecutor(2)
        self.reflexes = [{**a, "said": punch(a["said"])} for a in self.answers if a["kind"] != "chat"]  # how the owner reacts in the first seconds
        self.embed = MiniLM(ROOT / "models/all-MiniLM-L6-v2")
        self.known = self.embed([a["message"] for a in self.answers])
        self.calm, self.political = (self.embed(m) for m in chat_messages(CHAT.read_text(encoding="utf-8")))

    def is_politics(self, message, without=None):
        """Closer to a political message than to any other chat message that the hub knows."""
        v = self.embed([message])[0]
        political, calm = self.political @ v, self.calm @ v
        if without is not None:
            political = np.delete(political, without)
        return bool(political.max() > calm.max())

    def always(self, without=(), game=False):
        """The same mix of answers every time, spread over everything the owner recorded. For a `game` three out of four are
        reactions to games, gifts and quiet moments, because that is where the owner gets loud."""
        left = [a for a in self.answers if a["id"] not in without]
        spread = lambda some, n: [some[int(i)] for i in np.linspace(0, len(some) - 1, min(n, len(some)))]
        if not game:
            return spread(left, ALWAYS)
        loud = spread([a for a in left if a["kind"] != "chat"], ALWAYS * 3 // 4)
        return spread([a for a in left if a["kind"] == "chat"], ALWAYS - len(loud)) + loud

    def similar(self, kind, message, without=(), shown=SHOWN, about=None):
        """The owner's answers to the most similar situations, the closest one last, where Luro pays most attention."""
        near = self.known @ self.embed([message])[0]
        near = near + 0.25 * np.array([a["kind"] == kind for a in self.answers])
        order = [i for i in np.argsort(-near) if self.answers[i]["id"] not in without and about in (None, self.answers[i]["about"])]
        return [self.answers[i] for i in order[:shown]][::-1]

    def ask(self, messages, seed=None, moods=None):
        body = {"messages": messages, "temperature": 0.9, "top_p": 0.95, "max_tokens": 260, "cache_prompt": True,
                # Without the budget it still writes a hidden note to itself when the answer has a fixed shape.
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0,
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": SHAPE if moods is None else {**SHAPE, "properties": {**SHAPE["properties"], "mood": {"enum": moods}}}}}}
        if seed is not None:
            body["seed"] = seed
        request = urllib.request.Request(self.address + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as reply:
            return json.loads(json.load(reply)["choices"][0]["message"]["content"])

    def reply(self, kind, user, message, without=(), generic=False, seed=None):
        politics = kind == "chat" and not generic and self.is_politics(message)
        now = situation(kind, user, message)
        if kind == "gift" and not generic:
            now += f"\n(Thank {user or 'them'} by name in your own way. You can joke about it, but never turn it down.)"
        if politics:
            now += "\n(This is politics. Dodge it like you always do and give no opinion.)"
        best, parroted = None, set()
        for again in range(3):
            shown = [] if generic else self.always(without) + self.similar(kind, message, without, about="dodging-politics" if politics else None)
            shown = [a for a in shown if a["id"] not in parroted]
            try:
                out = self.ask(self.prompt(shown, now, generic), None if seed is None else seed + 1000 * again)
            except json.JSONDecodeError:  # cut off in the middle
                continue
            if not out["text"].strip() or not allowed(out["text"]):
                continue
            # A good way to dodge is worth repeating. Everything else has to be about what just happened.
            runs = {a["id"]: copied(out["text"], [a["said"]]) for a in self.answers if not politics}
            again_said = {id for id, run in runs.items() if run > COPIED}
            wrong = len(again_said) * 10 + (1 if kind == "gift" and not THANKS.search(out["text"]) else 0)
            if best is None or wrong < best[0]:
                best = wrong, {**out, "like": [a["id"] for a in shown]}
            if not wrong or generic:
                break
            parroted |= again_said
        return best[1] if best and best[0] < 10 else {"mood": "chill", "speed": "normal", "text": "Alright... Moving on.", "like": []}

    def line(self, s, recent=(), about="", without=(), tries=3):
        """The next line of somebody who is already talking. `s` is a situation (see situations.py), `recent` what came
        out of here before, oldest first, and `about` what is remembered. It must be new: not one of the owner's old answers, and not what was just said.
        Luro goes on with a conversation that is made of the owner's real answers. Lists of slang and orders about the shape made it sound like a robot with a word list."""
        politics, real = (s["kind"] == "chat" and f(s["message"]) for f in (self.is_politics, asks_if_real))
        scene = situation(s["kind"], s.get("user", ""), s["message"])
        shape = dict(short=s.get("short", False), busy=s.get("busy", False))
        way = s.get("way")  # how this one is built, see FORMS in situations.py
        size = way[1:] if way else self.style.size(**shape)[1:]
        calm = s.get("quiet") or (s["kind"] == "chat" and not s.get("every"))
        notes = [s.get("note", ""), about, "This is politics. Dodge it like you always do and give no opinion." if politics else "",
                 "They ask if you are real. Turn it into a joke, and do not claim to be human." if real else "",
                 f"Two things in one breath. What just happened to you, in three or four words. And: {way[0]}" if way and s.get("topic") else way[0] if way else "Only a few shouted words." if shape["short"] else "Quick, one or two sentences." if shape["busy"] else ""]
        now = scene + "".join(f"\n[{n}]" for n in [" ".join(n for n in notes if n)] if n)
        before = [r["text"] for r in recent]
        loud = s.get("form") in EVENTS or shape["short"]
        if loud:
            usual, near = [a for a in self.reflexes if a["id"] not in without], []
        else:
            usual = self.always(without)
            near = self.similar(s["kind"], s["message"], without, about="dodging-politics" if politics else None)[-4:]
        best, parroted = None, set()
        # A shout misses the point more easily than an answer does, and nobody can wait for it. So two are written at the same time, and the better one counts.
        ask = lambda slot: self.go_on([a for a in usual + [a for a in near if a not in usual] if a["id"] not in parroted], recent[-2:], now, s.get("moods") or MOODS,
                                      ("normal", "slow", "fast") if calm else ("fast", "normal"), size[1], loud, slot)
        for out in (out for _ in range(tries) for out in (list(self.both.map(ask, (1, 2))) if loud else [ask(0)])):
            text = steady(HANGING.sub("", ended(fresh(out["text"], before))), 1 if loud and len(out["text"].split()) > 9 else 0 if loud else 2) if out else ""
            if not text or not allowed(text) or CLAIMS.search(text) or MACHINE.search(text):
                continue
            runs = {a["id"]: copied(once(text), [once(a["said"])]) for a in self.answers}
            old = {id for id, run in runs.items() if run > COPIED - 2}
            again = copied(once(text), [once(b) for b in before]) if before else 0
            wrong = (10 * len(old) + (8 if again > 4 else 0) + (5 if opening(text) in [opening(b) for b in before[-3:]] else 0) + 4 * len(self.style.foreign(text)) + len(self.style.worn(text, before))
                     + len(forgot(s, text)) + (6 if copied(text, [s["message"]]) > (3 if loud else 5) else 0) + (2 if loud and flat(text) else 0) + (3 * miscounts(text, now) + deaf(way and way[0], text) if loud else 0)
                     + (4 if way and copied(text, [way[0]]) > 3 else 0)  # reads its own instructions out
                     + (3 if s.get("thanks") and not THANKS.search(text) else 0) + (4 if out["cut"] else 0) + self.style.far(text, size, shape["short"], loud) + self.style.alike(text, before)
                     + self.beside(s, text))
            if best is None or wrong < best[0]:
                best = wrong, {**out, "text": text, "copied": max(runs.values(), default=0), "again": again, "now": scene}
            if wrong < 1.6:  # as good as it gets. Trying again would only cost time
                break
            parroted |= old
        # A line that mostly says the same again is worse than a short silence.
        if not best or best[1]["again"] >= 7:
            return None
        if missing := forgot(s, best[1]["text"]):  # whoever sent something always hears their name, even when Luro forgot it
            best[1]["text"] = hail(best[1]["text"], missing)
        return best[1]

    @staticmethod
    def beside(s, text):
        """How far a reaction misses what happened: it names neither the event nor what it does, says thanks for something bad, or shrugs it off."""
        said, bad = re.findall(r"[a-z]+", text.lower()), s.get("form") in ("hurt", "crowd", "lost")
        off = 3 if s.get("topic") and not any(w.startswith(t) for w in said for t in s["topic"]) else 0
        if bad and not s.get("thanks") and THANKS.search(text):
            off += 3
        return off + (3 if bad and SHRUG.search(text) and "nothing" not in (s.get("way") or [""])[0] else 0)

    def go_on(self, shown, recent, now, moods, speeds, most, loud=False, slot=0):
        """One line from Luro as {mood, speed, text, cut}, or None."""
        messages = [{"role": "system", "content": REFLEX if loud else LIVE}]
        for scene, a in [(situation(a["kind"], a["user"], a["message"]), {**a, "text": a["said"]}) for a in shown] + [(r["now"], r) for r in recent]:
            messages += [{"role": "user", "content": scene}, {"role": "assistant", "content": f"({a['mood']}, {a['speed']}) {a['text']}"}]
        body = {"messages": messages + [{"role": "user", "content": now}], "temperature": 1.0, "top_p": 0.95, "min_p": 0.06, "cache_prompt": True, "id_slot": slot,
                "max_tokens": 14 + round(1.5 * most),
                # Luro likes to say a sentence over and over. This makes every further round less likely.
                # An event may be shouted twice, because the owner does that half of the time.
                "dry_multiplier": 0.5 if loud else 0.8, "dry_base": 1.75, "dry_allowed_length": 9 if loud else 2, "dry_penalty_last_n": 120,
                # After so many sentences the line is over. It then ends by itself, where a limit on the words would cut it off in the middle.
                "grammar": 'root ::= "(" (%s) ", " (%s) ") " part (" " part){0,%d}\npart ::= [^\\n()\\[\\].!? ] [^\\n()\\[\\].!?]+ ("..." | "?!" | "." | "!" | "?")' % (*(" | ".join(f'"{x}"' for x in some) for some in (moods, speeds)), max(1, round(most / 7))),
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0}
        request = urllib.request.Request(self.address + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            choice = json.load(reply)["choices"][0]
        m = re.match(r"\((\w+), (\w+)\) (.+)", choice["message"]["content"].strip(), re.S)
        if not m:
            return None
        text, cut = re.sub(r"\s+", " ", m[3]).strip(), choice["finish_reason"] == "length"
        if cut and (whole := re.match(r".*[.!?]", text)):  # up to the last sentence that is complete
            text, cut = whole[0], len(whole[0]) < 0.5 * len(text)
        return {"mood": m[1], "speed": m[2], "text": text, "cut": cut}

    @staticmethod
    def prompt(shown, now, generic, recent=()):
        messages = [{"role": "system", "content": GENERIC if generic else RULES}]
        for a in shown:
            said = {"mood": a["mood"], "speed": a["speed"], "text": a["said"]}
            messages += [{"role": "user", "content": situation(a["kind"], a["user"], a["message"])},
                         {"role": "assistant", "content": json.dumps(said, ensure_ascii=False)}]
        for r in recent:  # what was said on this stream, as the conversation it is
            messages += [{"role": "user", "content": r["now"]}, {"role": "assistant", "content": json.dumps({k: r[k] for k in ("mood", "speed", "text")}, ensure_ascii=False)}]
        return messages + [{"role": "user", "content": now}]


def main(data, address=None):
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    server = None
    if not address:
        address, server = start_luro()
    brain = Brain(data, address)
    brain.reply("chat", "chat", "are we live")  # the first answer is slow, so nobody has to wait for it
    print(json.dumps({"ready": True, "answers": len(brain.answers)}), flush=True)
    for line in sys.stdin:
        if line.strip():
            r = json.loads(line)
            try:
                print(json.dumps({"id": r["id"], **brain.reply(r["kind"], r.get("user", ""), r["message"])}, ensure_ascii=False), flush=True)
            except Exception as e:
                print(json.dumps({"id": r["id"], "error": str(e) or type(e).__name__}), flush=True)
    if server:
        server.kill()


if __name__ == "__main__":
    main(*sys.argv[1:3])
