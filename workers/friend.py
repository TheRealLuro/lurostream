# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["faster-whisper==1.2.1", "av<18", "numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22"]
# ///
"""Somebody to talk to while the owner records: starts a topic, listens to the answer and follows up on what was really said.

People use their own words when they tell somebody a story, and hardly ever when they answer a list of questions.
Reads one JSON request per line:
  {"id": 1, "open": true}               a new topic
  {"id": 2, "path": "answer.wav"}        an answer, recorded just now
  {"id": 3, "again": true}               the last answer does not count
Writes {"ready": true, "thinks": bool, "sayings": {...}}, {"id", "heard"} for every answer, and {"id", "user", "say", "mood"} for what the friend says next. The mood is what the topic usually brings out:
guessed from the words of an answer it was right in only 66 of 177.
Everything stays on this PC. Usage: uv run --script workers/friend.py <data folder> [address of a language model]
"""
import json
import random
import re
import socket
import sys
import threading
from pathlib import Path

import lingo
from brain import Brain, start_luro
from corpus import build
from limits import allowed
from spoken import spoken

HERE = Path(__file__).resolve().parent
LENGTH = (4, 7)  # so many answers belong to one topic
SHORT = 7  # an answer with fewer words than this is no story yet
RULES = """You are {name}, an old friend of a live streamer. The two of you are just hanging out and talking. You write one short message at a time.
You love to hear them talk: their stories, their opinions, how they complain, brag, joke and exaggerate. So say little and get them going.
Pick the one most interesting or strangest thing in what they just said, and react to that like a friend: doubt it, laugh about it, disagree, or ask what happened. It has to make sense as a reply.
You like them, and you talk about what they said, never about how they said it: nothing about rambling, long or short answers, changing their mind, or how they sound.
One or two short sentences, fifteen words or less, plain everyday English in small letters. Do not use slang or catchphrases, because you want to hear theirs. Never sound like an interviewer or an assistant, and do not repeat their words back to them. No emoji.
Never ask about anything private: full names, where they live, school, workplace, family names, passwords, money they have, health or love life. No politics, religion or sex."""
# How a good friend follows up. The answers are made up.
SHOWN = [("what's something you're weirdly bad at", "Bro, I cannot whistle. I've been trying since I was like six, and it just sounds like a tire losing air.", "a tire losing air? okay now you have to do it, let me hear"),
         ("which game made you the angriest and what happened", "Oh my gosh, the one with the hammer. I was all the way at the top, and then I sneezed, and I fell down to the start.", "you lost it all because of a sneeze. what did you do in that second"),
         ("I put ketchup on everything, even pasta", "No. No, no, no. Get out. That's disgusting, who raised you?", "it's just tomato, pasta already has tomato. explain the difference to me"),
         ("what did you do last weekend", "Nothing really, I slept.", "nobody sleeps for two days. what's the part you're not telling me"),
         ("what's the best meal you ever had, make me hungry", "There was this taco truck, right, and the guy grilled the cheese first, like the cheese was the plate.", "wait, the cheese was the plate? how do you even hold that"),
         ("who is the worst kind of person to play with", "The ones that go in alone, die, and then they scream at everybody else in the call.", "I feel like you were that person once, be honest"),
         ("do you sing in the shower", "Every day, bro. The whole building gets a concert, front row seats, no refunds.", "and what did the neighbors say about the last show"),
         ("are you scared of spiders", "Nope. I look at the spider, I say good morning, and then I leave the house for a week.", "a week? who is paying the rent, you or the spider"),
         ("is a hot dog a sandwich", "Yes. No, wait. It's bread, there's meat in it, okay, yes, matter of fact it is.", "then a taco is a sandwich too, are you ready to live with that")]
MOVES = ["Do not believe it, so they have to prove it.", "Take the other side, so they have to defend it.", "Tease them a little about it.", "Ask what they did or said right then."]
MORE = "There is more to it. Get the whole story out of them."
# When there is no room for the language model, the talk goes on with these.
PLAIN = ["wait, what happened after that", "no way, how did that even start", "okay but what did you say to that", "I don't believe you, explain that", "so what would you do if it happened again", "what was going through your head",
         "who was wrong there, be honest", "tell me that part again but slower", "I would have done the exact opposite, change my mind", "and how did everybody else react"]
# The owner has had enough of this. The friend once went on asking about the same thing five times.
ENOUGH = re.compile(r"\b(?:next (?:topic|question|one)|(?:ask|tell) me (?:something|anything) else|(?:something|anything) else|another (?:question|topic)|move on|new topic|change the (?:topic|subject)|not listening|already (?:told|said|answered)|i (?:have|got) no (?:clue|idea)|that'?s (?:pretty much )?(?:it|all)(?! that))\b", re.I)
PRIVATE = re.compile(r"\b(your (?:real |full |last )?name|(?:where|what (?:city|town|street|state)) do you (?:live|stay)|your (?:address|school|job|boss|salary|password|phone|girlfriend|boyfriend|wife|husband|partner|fianc\w*)|\bfianc\w*|\byou two\b|how much (?:money )?do you (?:make|have|earn)|which school|where (?:exactly )?(?:do|did) you (?:live|work|go to school))\b", re.I)


# About how they talk, or something that only a machine asks. It makes people careful, and careful people do not sound like themselves.
STIFF = re.compile(r"\b(rambl\w*|speech|lectur\w*|you(?:'re| are)? (?:sound\w*|talking|repeat\w*|listed|just gave|just said)|robot|your (?:voice|train of thought|words?|answers?|sentences?)|one breath|pick one|(?:two|three|four|five) (?:things|answers|reasons|times)|tell me (?:three|two|more about)|changed? your mind|make up your mind|what happened next|elaborate|share|stop (?:list|say|talk|repeat)\w*|you (?:just )?(?:begged|called|got nervous|lectured|told me)|out loud|what you(?:'re| are)? (?:actually |really )?think\w*|what did you just say)\b", re.I)


def topics():
    rows = [r.split("|", 1) for r in (HERE / "friend_topics.txt").read_text(encoding="utf-8").splitlines() if "|" in r and not r.startswith("#")]
    return [(mood.strip(), text.strip()) for mood, text in rows]


class Friend:
    """`write(messages, most)` gives the text of the language model, or is None when there is none. `check(asked, answer, back)` says how good a reply is."""

    def __init__(self, names, had=(), write=None, seed=None, check=None):
        self.dice, self.write, self.names, self.check = random.Random(seed), write, list(names), check
        self.left = [t for t in topics() if t[1] not in set(had)] or topics()
        self.dice.shuffle(self.left)
        self.name, self.talk, self.mood, self.until, self.moves = "", [], "chill", 0, MOVES

    def open(self):
        """Somebody comes in with a new topic. Not twice in a row the same mood, so every part of the voice gets its turn."""
        if not self.left:
            self.left = topics()
            self.dice.shuffle(self.left)
        at = next((i for i, (mood, _) in enumerate(self.left) if mood != self.mood), 0)
        self.mood, text = self.left.pop(at)
        self.name = self.dice.choice([n for n in self.names if n != self.name] or self.names or ["friend"])
        self.talk, self.until, self.moves = [("friend", text)], self.dice.randint(*LENGTH), self.dice.sample(MOVES, len(MOVES))
        return self.said(text)

    def said(self, text):
        return {"user": self.name, "say": text, "mood": self.mood}

    def answers(self):
        return sum(who == "me" for who, _ in self.talk)

    def answer(self, text):
        """What the owner said. Gives what the friend says next."""
        self.before = dict(name=self.name, talk=list(self.talk), mood=self.mood, until=self.until, moves=self.moves)
        self.talk.append(("me", text))
        if ENOUGH.search(text) or self.answers() >= self.until and len(text.split()) >= SHORT:
            return self.open()
        say = self.follow(text) or self.plain()
        self.talk.append(("friend", say))
        return self.said(say)

    def again(self):
        """Takes the last answer back, with what was said to it."""
        for what, was in getattr(self, "before", {}).items():
            setattr(self, what, was)
        return self.said(self.talk[-1][1]) if self.talk else self.open()

    def plain(self):
        had = {t for _, t in self.talk}
        return self.dice.choice([p for p in PLAIN if p not in had] or PLAIN)

    def follow(self, text):
        if self.write is None:
            return None
        messages = [{"role": "system", "content": RULES.format(name=self.name)}]
        for opener, told, back in SHOWN:
            messages += [{"role": "user", "content": f"You wrote: {opener}\nThey said: {told}"}, {"role": "assistant", "content": back}]
        lately = [f"{'You wrote' if who == 'friend' else 'They said'}: {t}" for who, t in self.talk[-7:]]
        move = MORE if len(text.split()) < SHORT else self.moves[self.answers() % len(self.moves)] if self.answers() % 2 == 0 else ""  # told what to do every time, it asked for a story where there was none
        messages.append({"role": "user", "content": "\n".join(lately) + (f"\n[{move}]" if move else "")})
        had, best = [t for who, t in self.talk if who == "friend"], None
        for _ in range(4):
            try:
                say = tidy(self.write(messages, 45))
            except OSError:
                return best
            if fine(say, had) and not STIFF.search(say):
                if self.check is None or (sure := self.check(self.talk[-2][1] if len(self.talk) > 1 else "", text, say)) > GOOD:
                    return say
                best = max(best or (sure, say), (sure, say))
        return best[1] if isinstance(best, tuple) else best


GOOD = 1.5
CHECK_RULES = "Two friends talk. You get what one asked, what the other answered, and what the first one says back. Answer yes if that is a natural thing to say back, which makes sense and makes the other want to go on talking. Answer no if it misunderstands the answer, makes no sense, is mean, or sounds like an interview."
CHECKED = [("can you swim", "Bro, why would you ask me that? Next.", "so that's a no. who had to pull you out", "yes"), ("can you swim", "Bro, why would you ask me that? Next.", "what did you just say about swimming", "no"),
           ("do you like mondays", "Nope. Mondays got cancelled in my house.", "okay but you still show up on tuesday tired", "yes"), ("do you like mondays", "Nope. Mondays got cancelled in my house.", "tell me why that makes your house cancelled", "no"),
           ("what chair do you have", "It's basically a throne.", "and the king still eats cereal for dinner", "yes"), ("what chair do you have", "It's basically a throne.", "please describe the throne in detail", "no"),
           ("your hat is ugly", "Good, then stop looking at it. It's my lucky hat.", "lucky? you lost four times in a row in that hat", "yes"), ("your hat is ugly", "Good, then stop looking at it. It's my lucky hat.", "which hat is the most hat to you", "no")]


def question(asked, answer, back):
    return f"Asked: {asked}\nAnswer: {answer}\nSays back: {back}"


CHECK = [{"role": "system", "content": CHECK_RULES}] + [m for a, b, c, v in CHECKED for m in ({"role": "user", "content": question(a, b, c)}, {"role": "assistant", "content": v})]


def tidy(text):
    text = re.sub(r"\[[^\]]*\]|\*[^*]*\*", "", text.strip().splitlines()[0] if text.strip() else "")
    text = re.sub(r"[^\w\s.,!?'\u2019\"$%&:;()/-]", "", text).replace("\u2019", "'").strip(' "')
    parts = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text))
    return " ".join(parts[:3])


def fine(say, had):
    """A message that somebody would want to answer."""
    return 2 < len(say.split()) <= 40 and allowed(say) and not PRIVATE.search(say) and say.lower() not in {h.lower() for h in had}


def names(data):
    """The viewers of the fake chat, so the talk looks like the rest."""
    for file in (Path(data) / "chat.txt", HERE.parent / "hub/assets/chat.txt"):
        if file.exists() and (m := re.search(r"^\[names\]\n(.*?)(?=^\[|\Z)", file.read_text(encoding="utf-8").replace("\r\n", "\n"), re.S | re.M)):
            return [n.strip() for n in m[1].splitlines() if n.strip() and not n.startswith("#")]
    return ["friend"]


DOOR = 7411  # games/nonstop.py looks here


def main(data, address=None):
    import urllib.request
    from types import SimpleNamespace

    from faster_whisper import WhisperModel

    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    send = lambda m: print(json.dumps(m, ensure_ascii=False), flush=True)
    door = socket.socket()  # open as long as the talk goes on, so that training in the background waits
    try:
        door.bind(("127.0.0.1", DOOR)); door.listen()
        threading.Thread(target=lambda: [door.accept()[0].close() for _ in iter(int, 1)], daemon=True).start()
    except OSError:
        pass
    server = None
    if not address:
        try:
            address, server = start_luro()
        except Exception as e:  # no room on the graphics card, or not installed: the talk goes on without it
            print(e, file=sys.stderr, flush=True)

    def call(messages, most, slot=0, **more):
        body = {"messages": messages, "temperature": 0.7, "top_p": 0.95, "min_p": 0.06, "max_tokens": most, "id_slot": slot, "cache_prompt": True,
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0, **more}
        request = urllib.request.Request(address + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            return json.load(reply)["choices"][0]["message"]["content"]

    try:
        try:
            ears = WhisperModel("small.en", device="cpu", compute_type="int8", local_files_only=True)
        except Exception:
            ears = WhisperModel("small.en", device="cpu", compute_type="int8")
        answers = build(data)
        texts = [a["said"] for a in answers]
        ask = lambda before, q: Brain.odds(SimpleNamespace(address=address), before, q, "yes", "no", 2)
        learned = lambda: lingo.counted(texts, lingo.update(data, texts, ask) if address else lingo.load(data)["sayings"])
        friend = Friend(names(data), [a["message"] for a in answers], call if address else None,
                        check=(lambda asked, answer, back: Brain.odds(SimpleNamespace(address=address), CHECK, question(asked, answer, back), "yes", "no", 1)) if address else None)
        send({"ready": True, "thinks": bool(address), "sayings": learned()})
        for line in filter(str.strip, sys.stdin):
            request = json.loads(line)
            id = request["id"]
            try:
                if request.get("open"):
                    send({"id": id, **friend.open()})
                elif request.get("again"):
                    texts = texts[:-1] if len(texts) > len(answers) else texts
                    send({"id": id, **friend.again()})
                else:
                    parts, _ = ears.transcribe(request["path"], language="en", beam_size=2, condition_on_previous_text=False, vad_filter=True, initial_prompt="Um, uh, yo, like, bro, I mean... haha, no way!")
                    heard = spoken(" ".join(p.text.strip() for p in parts))
                    send({"id": id, "heard": heard})
                    if not heard:
                        send({"id": id, **friend.said(friend.talk[-1][1] if friend.talk else "say that again, I didn't hear you")})
                        continue
                    texts.append(heard)
                    send({"id": id, **friend.answer(heard)})
                    if address and len(texts) % 3 == 0:
                        send({"sayings": learned()})
            except Exception as e:
                send({"id": id, "error": f"{type(e).__name__}: {e}"})
    finally:
        if server:
            server.kill()


if __name__ == "__main__":
    main(*sys.argv[1:3])
