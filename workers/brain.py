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
from pathlib import Path

import numpy as np

from corpus import build, situation
from limits import CLAIMS, allowed, asks_if_real
from style import Style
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
GENERIC = "You are a funny live streamer talking out loud to your chat. Answer in one to four short spoken sentences. No emoji, no stage directions."
ALWAYS = 40  # answers that are in every prompt. Luro reads them only once, so they cost no time
SHOWN = 8  # answers to the most similar situations
COPIED = 8  # more words in a row than this from one old answer is repeating, not reacting
THANKS = re.compile(r"\bthank|\bappreciate|\bthanks\b", re.I)
CHAT = ROOT / "hub/assets/chat.txt"


def start_luro():
    """Luro on the graphics card, about 3.5 GB. Gives the address and the running program."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([str(ROOT / "tools/llama.cpp/llama-server.exe"), "-m", str(ROOT / "models/luro/luro-nemotron-bolt-e4b-Q4_K_M.gguf"),
                               "-ngl", "99", "-c", "6144", "-np", "1", "--swa-full",  # keeps the examples in memory
                                "--host", "127.0.0.1", "--port", str(port)],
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


class Brain:
    def __init__(self, data, address):
        from picker import MiniLM

        self.address, self.answers = address, build(data)
        self.style = Style(self.answers)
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
        out of here before, oldest first, and `about` what is remembered. It must be new: not one of the owner's old answers, and not what was just said."""
        politics, real = (s["kind"] == "chat" and f(s["message"]) for f in (self.is_politics, asks_if_real))
        now = situation(s["kind"], s.get("user", ""), s["message"])
        most = 10 if s.get("short") else 20 if s.get("busy") else 42
        size = {10: "Four to nine words.", 20: "One or two short sentences, 8 to 18 words.", 42: "Two to four short sentences, 15 to 35 words, the way you really talk."}[most]
        notes = ["You are the one playing, so you say I and me." if s["kind"] != "chat" else "", s.get("note", ""), about, "This is politics. Dodge it like you always do and give no opinion." if politics else "",
                 "They ask if you are real. Turn it into a joke, and do not claim to be human." if real else "",
                 "You are in the middle of talking, so do not say hello and do not repeat what you just said." if recent else "",
                 size + " Make up something new, about exactly this.", self.style.note([r["text"] for r in recent])]
        now += "\n(" + " ".join(n for n in notes if n) + ")"
        before = [r["text"] for r in recent]
        best, parroted = None, set()
        for _ in range(tries):
            usual = self.always(without, game=True)
            near = self.similar(s["kind"], s["message"], without, about="dodging-politics" if politics else None)
            shown = [a for a in usual + [a for a in near if a not in usual] if a["id"] not in parroted]
            try:
                out = self.ask(self.prompt(shown, now, False, recent[-4:]), moods=s.get("moods"))
            except json.JSONDecodeError:  # cut off in the middle
                continue
            text = fresh(out["text"].strip(), before)
            if not text or not allowed(text) or (real and CLAIMS.search(text)):
                continue
            runs = {a["id"]: copied(text, [a["said"]]) for a in self.answers}
            old = {id for id, run in runs.items() if run > COPIED - 2}
            again = copied(text, before) if before else 0
            names = s.get("names", ())
            wrong = (10 * len(old) + (8 if again > 4 else 0) + (5 if opening(text) in [opening(b) for b in before[-3:]] else 0) + 4 * len(self.style.foreign(text)) + 2 * len(self.style.worn(text, before)) + (2 if s["kind"] not in ("chat", "quiet") and self.style.vague(text, s["message"]) else 0) + 3 * sum(n.split()[0].lower() not in text.lower() for n in names)
                     + (6 if copied(text, [now]) > 4 else 0) + (3 if s.get("thanks") and not THANKS.search(text) else 0) + max(0, len(text.split()) - (most + 4)) + (3 if most == 42 and len(text.split()) < 11 else 0))
            if best is None or wrong < best[0]:
                best = wrong, {**out, "text": text, "copied": max(runs.values(), default=0), "again": again, "now": situation(s["kind"], s.get("user", ""), s["message"])}
            if not wrong:
                break
            parroted |= old
        # A line that mostly says the same again is worse than a short silence.
        return best[1] if best and best[1]["again"] < 7 else None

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
