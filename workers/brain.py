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
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

from corpus import UNSAFE, build, situation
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
# Any chat model that llama.cpp can run may take Luro's place.
MODEL = os.environ.get("BRAIN_MODEL", str(ROOT / "models/luro/luro-nemotron-bolt-e4b-Q4_K_M.gguf"))


def start_luro():
    """Luro on the graphics card, about 3.5 GB. Gives the address and the running program."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([str(ROOT / "tools/llama.cpp/llama-server.exe"), "-m", MODEL,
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

    def always(self, without=()):
        """The same mix of answers every time, spread over everything the owner recorded."""
        left = [a for a in self.answers if a["id"] not in without]
        return [left[int(i)] for i in np.linspace(0, len(left) - 1, min(ALWAYS, len(left)))]

    def similar(self, kind, message, without=(), shown=SHOWN, about=None):
        """The owner's answers to the most similar situations, the closest one last, where Luro pays most attention."""
        near = self.known @ self.embed([message])[0]
        near = near + 0.25 * np.array([a["kind"] == kind for a in self.answers])
        order = [i for i in np.argsort(-near) if self.answers[i]["id"] not in without and about in (None, self.answers[i]["about"])]
        return [self.answers[i] for i in order[:shown]][::-1]

    def ask(self, messages, seed=None):
        body = {"messages": messages, "temperature": 0.9, "top_p": 0.95, "max_tokens": 260, "cache_prompt": True,
                # Without the budget it still writes a hidden note to itself when the answer has a fixed shape.
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0,
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": SHAPE}}}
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
            if not out["text"].strip() or UNSAFE.search(out["text"]):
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

    @staticmethod
    def prompt(shown, now, generic):
        messages = [{"role": "system", "content": GENERIC if generic else RULES}]
        for a in shown:
            said = {"mood": a["mood"], "speed": a["speed"], "text": a["said"]}
            messages += [{"role": "user", "content": situation(a["kind"], a["user"], a["message"])},
                         {"role": "assistant", "content": json.dumps(said, ensure_ascii=False)}]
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
