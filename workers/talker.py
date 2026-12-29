# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22", "sounddevice>=0.5"]
# ///
"""Talks over the game the way a streamer does. It hears every gift, level and crash from the real game, lets Luro write a new line in
the owner's style, and speaks it so that one line runs into the next.

What keeps it from sounding cut up:
- Lines are spoken whole and one at a time. Only a crash or a lost streak breaks into one, at its next pause or between two words, and the
  shout follows at once, the way people interrupt themselves.
- The next line is written and spoken in advance while the last one still plays, so the gap between two lines is a breath long.
- A gift waits in the game until its reaction is ready. Then the event and the voice come together.
- Things that happen together get one reaction. Without anything to react to it keeps chatting, teases chat and answers comments.

Usage: uv run --script workers/talker.py <data folder> <voice .gguf> [--port 7412] [--out "CABLE Input"] [--hear] [--wav file] [--chat chat.txt]
Reads {"chat": {"user", "text"}} and {"hush": true} on its input. Writes {"ready"}, {"said": {...}}, {"doing": "..."} and {"error"}.
"""
import argparse
import base64
import json
import queue
import random
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

import situations
from limits import allowed, asks_for_song, asks_if_real, asks_if_recorded
from memory import Memory
from situations import WEIGHT, called
from tied import tied

ROOT = Path(__file__).resolve().parent.parent
RATE = 24000
AHEAD = 2.2  # seconds before a line ends, the next one is chosen. Late enough to know the latest, early enough to be ready
EARLY = 4.5  # the same when a gift is waiting, so that its reaction is ready the moment the line ends
BREATH = (0.8, 1.4)  # seconds between two lines. With half of that one ran into the next, and nothing had time to land
REST = (3.5, 9.0)  # seconds of silence before it starts talking by itself. Nobody talks all the time
ALONE = (22, 40)  # the same in a small live where nobody writes. With one viewer, talking all the time was heard as talking to himself
COMPANY = (10, 20)  # and in a small live where somebody wrote in the last minute
READING = (0.8, 1.8)  # seconds it takes to look at chat before answering
GLANCE = (0.8, 1.4)  # the same while something else is waiting
TALKING = 0.1  # how loud normal talk is, before the page makes it louder
IN_HAND = 1.0  # seconds of a line that must be there before it starts
CAUGHT_AGAIN = 60  # seconds until somebody who calls this an AI gets an answer again
TOGETHER = 1  # one comment at a time. The others were not worth an answer, or somebody asked the same
GAP = (4, 16)  # seconds between two comments that it picks, in a quiet and in a busy chat. In between it plays, talks about the game or says nothing
HEARD = 4.0  # seconds after which a comment gets the next turn, once two gifts in a row had theirs
PATIENT = 2.5  # unless a gift has waited longer than this: a late reaction to an event is worse than a comment without an answer
BIG = 99  # coins. Whoever sends that much always gets an answer
PASS = (9, 18)  # seconds after a reaction in which small gifts just happen. A streamer who comments on every single one never plays
MANY, WITHIN = 3, 9.0  # so many bad ones in so many seconds are too much at once, and get one short outburst together
CALMER = (14, 26)  # seconds until the next outburst
ACCUSED = 65  # how much it matters when somebody says that this is a recording: more than a gift, less than a mess or a lost streak
FEW = 15  # viewers. Up to here everybody who comes in is welcomed by name. In a bigger live nobody could keep up, and nobody would listen
CROWD = 6  # and not when so many come in within a minute, for example when TikTok does not say how many are watching
THANKED = (10, 18)  # seconds between two thank yous for follows. Whoever follows meanwhile is thanked together
HELLO = (20, 35)  # seconds between two welcomes. Whoever comes in meanwhile is welcomed together
SWITCH = 30  # so much more important must something be to push a line aside that has not started yet


OFF_AIR = 600  # seconds without a LIVE. After that the next one is a new stream. A lost connection is back much sooner


class Director:
    """Decides what the next line is about. It only sees moments and the time, so it can be tested without a game or a voice."""

    def __init__(self, memory, dice=None):
        self.memory, self.dice, self.waiting, self.game, self.now, self.levels, self.forms, self.gifts, self.opinions = memory, dice or random.Random(), [], None, None, 0, [], 0, ()
        self.joins, self.greeted, self.greet_at, self.fans, self.fan_at = [], set(), 0.0, set(), 0.0
        self.live, self.off = False, None  # is a real LIVE on, and since when it is not any more
        self.lately, self.passed, self.pass_until, self.burst_at = [], [], 0.0, 0.0  # bad gifts of the last seconds, and gifts that happen without a word

    def hear(self, m, at):
        what = m["what"]
        if what == "hello":
            self.game = m["game"]
            return
        if what == "now":  # how it stands, all the time. Before, only gifts told that, and without gifts there was nothing to talk about
            self.now = m
            if m.get("viewers") is not None:
                if self.off is not None and at - self.off >= OFF_AIR:  # he went on all night without a LIVE, and in the morning he said hello to nobody he had seen the evening before
                    self.greeted, self.fans, self.joins = set(), set(), []
                    self.memory.today.clear()
                self.live, self.off = True, None
            elif self.live and self.off is None:
                self.off = at
            return
        if "goal" in m:
            self.now = m
        elif self.now:
            self.now = {**self.now, **{k: m[k] for k in ("level", "streak", "best") if k in m}}
        if what == "gift":
            self.memory.gift(m)
            small = m["coins"] * m["count"] < BIG
            if m["kind"] == "hinder":
                self.lately = [x for x in self.lately if at - x[0] < WITHIN] + [(at, m)]
                if len(self.lately) >= MANY and at >= self.burst_at:
                    self.mess(at, len(self.lately), [x["user"] for _, x in self.lately])
                    if small:
                        self.passed.append(m)
                        return
            if small and (at < self.pass_until or self.gifts >= 1 and any(x["what"] == "chat" for x in self.waiting)):
                self.passed.append(m)
                return
        if what == "pile":  # the game counts what is still running
            if at >= self.burst_at:
                self.mess(at, len(m["events"]), m["users"])
            return
        if what == "join":
            self.joins = [t for t in self.joins if at - t < 60] + [at]
            if (m.get("viewers") or 0) > FEW or len(self.joins) > CROWD or m["user"] in self.greeted or m["user"] in self.memory.today or situations.unnamed(m["user"]) or not allowed(m["user"]):
                return
            self.greeted.add(m["user"])
        if what == "follow":
            if m["user"] in self.fans:
                return
            self.fans.add(m["user"])
            self.memory.person(m["user"])  # somebody who is here. The thank you is also the welcome
        if what == "survived" and at < self.pass_until:
            return
        if what == "streak over" and m.get("by"):
            self.memory.ended(m["by"]["user"], m["levels"])
        if what == "level" or what == "record" and m.get("streak", 0) % 10:  # nobody celebrates every level. Every tenth of a record run is news
            return
        weight = WEIGHT[what][0] + (12 * min(3, np.log10(max(1, m["coins"] * m["count"]))) if what == "gift" else 0) + (60 if what == "gift" and situations.worth(m) >= situations.HUGE else 0) + (min(20, m["levels"]) if what == "streak over" else 0)
        self.waiting.append({**m, "at": at, "weight": weight})

    def mess(self, at, count, users):
        """Too much at once: one outburst for all of it. The small gifts that waited happen now."""
        small = [g for g in self.waiting if g["what"] == "gift" and g["coins"] * g["count"] < BIG]
        self.passed += small
        self.waiting = [g for g in self.waiting if g not in small and g["what"] != "mess"] + [{"what": "mess", "count": count, "users": users, "at": at, "weight": WEIGHT["mess"][0]}]
        self.burst_at = at + self.dice.uniform(*CALMER)
        self.pass_until = max(self.pass_until, at + self.dice.uniform(*PASS))

    @staticmethod
    def big(m):
        """What may push a comment aside. A small gift may not: it happens in the game, and the chat keeps its turn."""
        return m["what"] in ("crash", "streak over", "record", "mess") or m["what"] == "gift" and situations.worth(m) >= BIG

    def top(self, at):
        # Nobody reacts to old news. Only somebody who sent something big always hears a thank you.
        self.waiting = [m for m in self.waiting if at - m["at"] < WEIGHT[m["what"]][1] * (2 if m.get("coins", 0) >= 99 else 1)]
        self.waiting = [m for m in self.waiting if m["what"] != "join" or m["user"] not in self.memory.today]  # they wrote something and have their answer already
        waiting = [m for m in self.waiting if at >= {"join": self.greet_at, "follow": self.fan_at}.get(m["what"], 0)]
        # After one reaction to a gift it is the chat's turn, or a stream full of gifts would never answer anybody. Only something big still goes first,
        # and after two big ones in a row even the next one waits, unless it has waited long already.
        asked = [m for m in self.waiting if m["what"] == "chat"]
        if self.gifts >= 1 and asked and not any(self.big(m) for m in self.waiting):
            return asked[0]
        if self.gifts >= 2 and (late := [m for m in asked if at - m["at"] > HEARD]) and not any(m["what"] in ("crash", "streak over") or m["what"] == "gift" and at - m["at"] > PATIENT for m in self.waiting):
            return late[0]
        # Comments grow more important while they wait, so that a stream full of gifts still answers its chat.
        return max(waiting, key=lambda m: m["weight"] + (min(30, 0.4 * (at - m["at"])) if m["what"] == "chat" else 0), default=None)

    def form(self, family):
        """How the next line is built: one of the ways that were not used lately."""
        ways = situations.FORMS[family]
        left = [w for w in ways if w[0] not in self.forms[-len(ways) + 2:]] or ways
        way = self.dice.choice(left)
        self.forms = [f for f in self.forms if f != way[0]] + [way[0]]
        return way

    def choose(self, at, calm):
        """The next thing to talk about with everything that Luro should know about the stream, or None."""
        topic, n = self.pick(at, calm), self.now
        return topic and {**topic, "game": self.game, **({"stands": f"Right now you are on level {n['level']} with {n['streak'] or 'no'} levels in a row. Your best is {n['best']}."} if n else {})}

    def small(self):
        return ((self.now or {}).get("viewers") if (self.now or {}).get("viewers") is not None else FEW + 1) <= FEW

    def rest(self):
        """How long it is quiet before he says something that nobody caused."""
        return self.dice.uniform(*(REST if not self.small() else COMPANY if self.memory.here(60) else ALONE))

    def pick(self, at, calm):
        """The next thing to talk about, or None. `calm` allows it to talk about nothing in particular."""
        m = self.top(at)
        if m is None:
            if not calm or not self.now or not self.game:
                return None
            return {**situations.quiet(self.now, self.game, self.memory, self.dice, self.opinions, self.small()), "way": self.form("quiet"), "loud": situations.LOUD["quiet"], "weight": 0, "moments": []}
        if m["what"] == "gift":
            these = sorted((g for g in self.waiting if g["what"] == "gift"), key=lambda g: -g["weight"])
            bad = [g for g in these if g["kind"] == "hinder"]
            # Nobody lists what two people did. The biggest one gets the reaction, and the others just happen with it.
            s = situations.gifts(these if len(these) > 1 and not bad else [m])
            self.pass_until = at + self.dice.uniform(*PASS)
        elif m["what"] == "chat":
            these = [m, *(g for g in self.waiting if g["what"] == "chat" and g is not m)][:TOGETHER]
            s = situations.comments(these)
            small = [g for g in self.waiting if g["what"] == "gift" and not self.big(g)]  # they happen now, while the chat gets its answer
            self.passed += small
            self.waiting = [g for g in self.waiting if g not in small]
        elif m["what"] == "follow":
            these = [g for g in self.waiting if g["what"] == "follow"]
            s = situations.follows(these)
            self.fan_at = at + self.dice.uniform(*THANKED)
        elif m["what"] == "join":
            these = [g for g in self.waiting if g["what"] == "join"][:3]
            s = situations.welcome(these, self.memory.old_friends())
            self.greet_at = at + self.dice.uniform(*HELLO)
        else:
            # A crash and the streak that ended with it are one story.
            these, s = [g for g in self.waiting if g["what"] == m["what"] or {g["what"], m["what"]} <= {"crash", "streak over", "mess", "close"}], situations.moment(m)
        self.waiting = [g for g in self.waiting if g not in these]
        turn = m["what"] == "chat" and self.gifts >= 1  # its turn after a gift, and only something big takes that away
        self.gifts = self.gifts + 1 if m["what"] == "gift" else 0 if m["what"] == "chat" else self.gifts
        extra = {"way": self.form(s["form"]), "loud": situations.LOUD[s["form"]]} if s.get("form") else {}
        if extra and len(these) == 1 and any(g["what"] in ("gift", "chat") for g in self.waiting):  # somebody else is waiting: a few words are enough
            told, least, most = extra["way"]
            extra["way"] = told, min(least, 3), min(most, situations.RUSH)
        return {**s, **extra, "weight": m["weight"], "moments": these, "turn": turn, "busy": len(self.waiting) > 0 or len(these) > 2 or m["what"] in ("close", "crash")}

    def back(self, topic):
        """Something bigger came first. Gifts and comments are never forgotten."""
        self.waiting += [m for m in topic["moments"] if m["what"] in ("gift", "chat", "join", "follow")]
        if any(m["what"] == "join" for m in topic["moments"]):
            self.greet_at = 0.0  # nobody was greeted
        if any(m["what"] == "follow" for m in topic["moments"]):
            self.fan_at = 0.0


class Mixer:
    """All the voice there is: one line at a time, and silence between them. A made-up room noise ran here once, and it was heard as a drone under the whole stream."""

    def __init__(self):
        self.lock, self.line, self.at, self.done, self.gain = threading.Lock(), np.zeros(0, np.float32), 0, True, 1.0
        self.ends, self.played = [], 0  # samples of the current line that were heard

    def start(self, sound, done, ends=()):
        """`ends` are the seconds at which a sentence of this line is over."""
        with self.lock:
            self.line, self.at, self.done, self.played, self.ends = sound, 0, done, 0, list(ends)

    def more(self, sound, done):
        with self.lock:
            self.line, self.done = np.concatenate([self.line, sound]), done

    def left(self):
        with self.lock:
            return (len(self.line) - self.at) / RATE if self.at < len(self.line) or self.done else 0.3

    def busy(self):
        with self.lock:
            return self.at < len(self.line) or not self.done

    def wrap_up(self, least=0.5, most=1.1, polite=False):
        """Ends the line early: at its next pause, or else at the softest spot between two words. Returns the seconds until then.
        `polite` only stops after a whole sentence, and leaves the line alone and returns None if none ends soon: half a sentence and then something else sounds broken."""
        with self.lock:
            rest, size = self.line[self.at:], RATE // 100
            k = min(len(rest) // size, int(most * 100))
            if len(rest) / RATE < least:
                return len(rest) / RATE
            level = np.sqrt((rest[:k * size].reshape(k, size) ** 2).mean(1))
            quiet = level < 0.06 * max(level.max(), 1e-3)
            if polite:
                end = next((round((e - self.at / RATE) * 100) for e in self.ends if 0.12 < e - self.at / RATE < k / 100), None)
            else:
                end = next((i + 4 for i in range(12, k - 8) if quiet[i:i + 8].all()), None)
            if end is None and polite:
                return None
            if end is None:
                soft = np.convolve(level, np.ones(5) / 5, "same")
                end = 12 + int(np.argmin(soft[12:max(13, k - 2)]))
            cut = rest[:end * size].copy()
            fade = min(len(cut), 3 * size)
            cut[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
            self.line, self.done = np.concatenate([self.line[:self.at], cut]), True
            return end * 0.01

    def hush(self):
        with self.lock:
            self.line, self.at, self.done = self.line[:0], 0, True

    def pull(self, n):
        with self.lock:
            out = np.zeros(n, np.float32)
            piece = self.line[self.at:self.at + n]
            out[:len(piece)] += piece
            self.at += len(piece)
            return out


def speakers(names, mixer):
    """Opens every output. The first one sets the pace, the others hear the same."""
    import sounddevice as sd

    streams = []
    for name in names:
        device = None
        if name:
            device = next((i for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] and name.lower() in d["name"].lower()), None)
            if device is None:
                raise RuntimeError(f"Windows has no output called {name}")
        feed = queue.Queue()
        first = not streams

        def fill(out, frames, _time, _status, feed=feed, first=first):
            if first:
                sound = mixer.pull(frames)
                for _, other in streams[1:]:
                    other.put(sound)
            else:
                have = getattr(fill, "rest", np.zeros(0, np.float32))
                while len(have) < frames and not feed.empty():
                    have = np.concatenate([have, feed.get_nowait()])
                sound, fill.rest = np.pad(have[:frames], (0, max(0, frames - len(have)))), have[frames:]
            out[:] = np.clip(sound, -1, 1)[:, None]

        stream = sd.OutputStream(samplerate=RATE, channels=2, device=device, blocksize=480, dtype="float32", callback=fill)
        streams.append((stream, feed))
    for stream, _ in streams:
        stream.start()
    return streams


def film(file, mixer, stop):
    """Without a speaker: writes down exactly what would be heard, at the pace of the clock."""
    import wave

    w = wave.open(str(file), "wb")
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
    began, written, mixer.began = time.perf_counter(), 0, time.time()
    while not stop.is_set():
        due = int((time.perf_counter() - began) * RATE) - written
        if due >= 480:
            w.writeframes((np.clip(mixer.pull(due), -1, 1) * 32767).astype("<i2").tobytes())
            written += due
        time.sleep(0.01)
    w.close()


def into_page(port, mixer, stop, copy=None):
    """Sends everything that is heard to the page of the game, at the pace of the clock. The page is then all that a stream program needs.
    `copy` is a file that gets the same sound, to compare it with what the stream program recorded."""
    import http.client
    import wave

    if copy:
        w = wave.open(str(copy), "wb")
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        mixer.began = time.time()

    while not stop.is_set():
        try:
            to = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            to.putrequest("POST", "/_voice"), to.putheader("Transfer-Encoding", "chunked"), to.endheaders()
            began, sent = time.perf_counter(), 0
            while not stop.is_set():
                due = int((time.perf_counter() - began) * RATE) - sent
                if due >= 480:
                    sound = (np.clip(mixer.pull(due), -1, 1) * 32767).astype("<i2").tobytes()
                    if copy:
                        w.writeframes(sound)
                    to.send(b"%x\r\n%s\r\n" % (len(sound), sound))
                    sent += due
                time.sleep(0.01)
            to.send(b"0\r\n\r\n"), to.close()
            if copy:
                w.close()
        except OSError:
            time.sleep(0.5)


class Speech:
    """The voice worker. Turns a line into sound, much faster than it is spoken."""

    def __init__(self, voice, log):
        folder = ROOT / "models/qwen3-tts-gguf"
        self.child = tied(subprocess.Popen(["uv", "run", "--no-project", "--quiet", "--script", str(ROOT / "workers/voice.py"), str(voice), str(folder / "qwen-tokenizer-12hz-Q8_0.gguf"), "me"],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8"))
        self.lines, self.ready = {}, threading.Event()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for row in self.child.stdout:
            a = json.loads(row)
            if a.get("ready"):
                self.ready.set()
            elif (line := self.lines.get(a.get("id"))) is not None:
                if "pcm" in a:
                    line.ends += a.get("ends", [])
                    line.pieces.put(np.frombuffer(base64.b64decode(a["pcm"]), "<i2").astype(np.float32) / 32768)
                else:
                    line.whole = True
                    self.lines.pop(a["id"], None)
        self.ready.set()

    def say(self, line):
        self.lines[line.id] = line
        # "fast" is how Luro writes a line, not how it should sound: that was heard as rushed.
        self.child.stdin.write(json.dumps({"id": line.id, "text": line.text, "mood": line.mood, "speed": "normal", "whole": True}) + "\n")
        self.child.stdin.flush()


class Line:
    count = 0

    def __init__(self, topic, out, gain):
        Line.count += 1
        self.id, self.topic, self.out, self.text, self.mood, self.speed, self.gain = Line.count, topic, out, out["text"], out["mood"], out["speed"], gain
        self.ends = []  # the seconds at which a sentence is over
        self.pieces, self.whole, self.sound, self.made, self.even = queue.Queue(), False, np.zeros(0, np.float32), time.perf_counter(), None

    def take(self):
        """The sound that came in since the last time."""
        done, got = self.whole, []
        while not self.pieces.empty():
            got.append(self.pieces.get_nowait())
        new = np.concatenate(got) if got else self.sound[:0]
        if self.even:
            new = new * self.even
        self.sound = np.concatenate([self.sound, new])
        return new, done

    def level(self):
        """Once, before it starts: makes the line as loud as it should be. The voice speaks some shouted lines softer than calm ones."""
        k = len(self.sound) // 480
        parts = np.sqrt((self.sound[:k * 480].reshape(k, 480) ** 2).mean(1)) if k else np.zeros(1)
        now = float(np.sqrt((parts[parts > parts.max() * 0.15] ** 2).mean())) if parts.max() > 1e-3 else 0.0
        self.even = float(np.clip(TALKING / now, 0.4, 3.0)) * self.gain if now else self.gain
        self.sound = self.sound * self.even

    def seconds(self):
        return len(self.sound) / RATE if self.whole else max(len(self.sound) / RATE, len(self.text.split()) / 2.7)


def loudness(data):
    """How much louder or softer than usual the owner is in each mood, in the recordings as they were made."""
    import wave

    found = {}
    for file in sorted((data / "lines").glob("*.json")):
        item = json.loads(file.read_text(encoding="utf-8"))
        sound = file.with_suffix(".wav")
        mood = next((g[6:] for g in item["groups"] if g.startswith("voice-")), None)
        if item["status"] != "kept" or not mood or not sound.exists():
            continue
        with wave.open(str(sound), "rb") as w:
            wide, step, x = w.getsampwidth(), w.getframerate() * w.getnchannels() // 40, w.readframes(w.getnframes())
        # The two highest bytes of every sample say enough, whether it has 16, 24 or 32 bits. The hub records 24, and read as 16 that was only noise.
        x = np.frombuffer(x[:len(x) // wide * wide], np.uint8).reshape(-1, wide)[:, -2:].copy().view("<i2")[:, 0].astype(np.float32) / 32768
        k = len(x) // step
        if not k:
            continue
        level = np.sqrt((x[:k * step].reshape(k, step) ** 2).mean(1))
        found.setdefault(mood, []).append(20 * np.log10(level[level > level.max() * 0.1].mean() + 1e-6))
    if not found:
        return {}
    usual = np.median([v for vs in found.values() for v in vs])
    return {mood: float(10 ** (np.clip(np.median(v) - usual, -4, 4) / 20)) for mood, v in found.items() if len(v) > 4}


class Talker:
    def __init__(self, brain, speech, mixer, director, port, tell, gains=None):
        self.brain, self.speech, self.mixer, self.director, self.port, self.tell, self.gains = brain, speech, mixer, director, port, tell, gains or {}
        self.jobs, self.recent, self.next, self.later, self.current, self.spare = queue.Queue(), [], None, None, None, None
        self.freed = set()  # gifts whose event has happened
        self.thinking, self.start_at, self.calm_at, self.released, self.stats = None, 0.0, time.perf_counter() + 1.5, 0.0, []
        self.results, self.takes = queue.Queue(), 1.2  # seconds that Luro needs for a line, lately
        threading.Thread(target=self.think, daemon=True).start()

    def post(self, **body):
        def go():
            try:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.port}/_talk", json.dumps(body).encode()), timeout=2).read()
            except OSError:
                pass
        threading.Thread(target=go, daemon=True).start()

    def think(self):
        while (topic := self.jobs.get()) is not None:
            try:
                began = time.perf_counter()
                self.results.put((topic, self.brain.lines(topic, self.recent[-40:], self.director.memory.about)))
                self.takes += 0.3 * (time.perf_counter() - began - self.takes)
            except Exception as e:
                self.tell(error=str(e) or type(e).__name__)
                self.results.put((topic, None))

    def ask(self, topic):
        self.thinking = topic
        self.jobs.put(topic)

    def step(self, now):
        """Called a hundred times a second. Everything that is said is decided here."""
        d, mixer = self.director, self.mixer
        # The event of a gift happens at once. It used to wait for the reaction, up to eight seconds on top of the delay of the stream, and nobody saw any more that it came from their gift.
        if fresh := [m["id"] for m in d.waiting if m["what"] == "gift" and m["id"] not in self.freed]:
            self.freed.update(fresh)
            self.post(release=fresh)
        if d.passed:
            self.post(release=[m["id"] for m in d.passed])
            d.passed = []
        while not self.results.empty():
            topic, out = self.results.get()
            if topic is not self.thinking:
                continue  # it was pushed aside while Luro was writing
            self.thinking = None
            if out:
                line = Line(topic, out, self.gains.get(out["mood"], 1.0) * topic.get("loud", 1.3))
                self.speech.say(line)
                if topic.get("short"):
                    self.spare = line
                elif self.next:
                    self.later = line  # a shout goes first
                else:
                    self.next = line
            elif left := [m for m in topic["moments"] if m["what"] in ("chat", "join", "follow") and m.get("tries", 0) < 2]:  # none of the lines was good enough. Somebody still waits for an answer
                d.waiting += [{**m, "tries": m.get("tries", 0) + 1} for m in left]
            if not out and topic["moments"]:
                self.post(release=[m["id"] for m in topic["moments"] if m["what"] == "gift"])
        if self.current:  # the sound of the line that is playing may still be coming in
            new, done = self.current.take()
            if len(new) or done != mixer.done:
                mixer.more(new, done)
        speaking, left = mixer.busy(), mixer.left()
        if self.current and not speaking:
            self.current, self.calm_at = None, now + d.rest()
        top = d.top(now)
        # Something big: the line comes to an end at its next pause, and the first shout, made in advance, comes at once.
        if top and top["what"] in ("crash", "streak over") and top["weight"] >= 55 and not top.get("shouted"):
            top["shouted"] = True
            if speaking and self.current and self.current.topic["weight"] < top["weight"] - SWITCH / 2:
                left = self.cut(mixer.wrap_up(), now)
            self.drop()
            if self.spare and self.spare.whole and left < 1.3:
                self.next, self.spare = self.spare, None
        # Somebody sent something while it was chatting. Once the reaction is ready, the chat ends at its next pause, as if it had just seen it.
        fresh = self.next and self.next.whole and any(d.big(m) or m["what"] in ("gift", "survived", "level", "close") and not (self.current and self.current.topic.get("kind") == "chat") for m in self.next.topic["moments"])
        if fresh and speaking and self.current and left > 1.4 and self.current.topic["weight"] < self.next.topic["weight"]:
            if (ends := mixer.wrap_up(most=1.1, polite=True)) is not None:
                left = self.cut(ends, now)
        # A huge gift: whatever is being said ends at its next pause, and the scream is written meanwhile.
        if top and top["what"] == "gift" and situations.worth(top) >= situations.HUGE and not top.get("shouted"):
            top["shouted"] = True
            if speaking and self.current and left > 1.4:
                left = self.cut(mixer.wrap_up(), now)
            self.drop()
        ahead = max(AHEAD, 1.3 * self.takes + 0.6)
        shout = self.next is not None and self.next.topic.get("short")
        waiting = self.thinking if shout else self.next or self.thinking
        if waiting is not None:
            topic = waiting.topic if isinstance(waiting, Line) else waiting
            # A gift goes before anything smaller that has not been said yet, like a comment or a level that is done.
            first = top and top["what"] == "gift" and d.big(top) and topic["weight"] < top["weight"] and not topic.get("turn") and not any(m["what"] == "gift" for m in topic["moments"])
            chatting = topic.get("kind") == "chat" and top and not d.big(top)  # an answer that is being written gets said
            # Even a small gift or a comment goes before a hello, and everything goes before talk about nothing. That is written early and then waits for
            # a silence, and a gift had to wait for the silence, then for the talk, and got its reaction ten seconds later.
            idle = topic.get("quiet") or topic["moments"] and all(m["what"] == "join" for m in topic["moments"]) and top and top["what"] in ("gift", "chat")
            if top and idle or top and not topic.get("short") and not chatting and (first or top["weight"] > topic["weight"] + SWITCH) and not self.start_at:
                self.drop()
        if not self.spare and not self.thinking and not self.next and d.game and d.now and left > ahead + 0.9 and not top:
            self.ask(situations.spare(d.now, d.game) | {"weight": 0, "moments": []})  # Luro has nothing else to do now
        if (not self.next or shout) and not self.thinking and not self.later and (left < ahead or (top and self.current and (self.current.topic["weight"] < top["weight"] or top["what"] == "gift" and left < EARLY))):
            if topic := d.choose(now, calm=now > self.calm_at - 1.4 and not (self.current and self.current.topic.get("quiet") and speaking)):
                self.ask(topic)
            elif not self.spare and d.now and d.game:
                self.ask(situations.spare(d.now, d.game) | {"weight": 0, "moments": []})
        if self.next and not speaking:
            self.begin(now)

    def cut(self, left, now):
        """The line that is playing ends early, `left` seconds from now. Without noting that, the next one waited until the whole line would have been over."""
        self.current, self.calm_at = None, now
        if self.stats:
            self.stats[-1]["end"] = now + left
        return left

    def drop(self):
        """Puts aside what was going to be said next."""
        for waiting in (self.next, self.later, self.thinking):
            topic = waiting.topic if isinstance(waiting, Line) else waiting
            if topic and not topic.get("short"):
                self.director.back(topic)
        self.next = self.later = self.thinking = None
        self.start_at = 0.0

    def begin(self, now):
        line = self.next
        if not self.start_at:
            line.take()
            if len(line.sound) < RATE * IN_HAND and not line.whole:
                return  # enough in hand, so it does not run dry when the graphics card is busy
            line.level()
            ended = self.stats[-1]["end"] if self.stats else 0
            calm, chatting = line.topic.get("quiet"), line.topic["kind"] == "chat"
            self.start_at = max(now, self.calm_at if calm else 0, 0 if line.topic.get("short") else ended + self.director.dice.uniform(*(BREATH if not chatting else GLANCE if self.director.waiting else READING)))
        if now < self.start_at:
            return
        new, done = line.take()
        self.mixer.start(line.sound, done, line.ends)
        self.current, self.next, self.later, self.start_at = line, self.later, None, 0.0
        first = min((m["at"] for m in line.topic["moments"]), default=None)
        self.stats.append({"start": now, "end": now + line.seconds(), "after": None if first is None else round(now - first, 2), "about": line.topic["moments"][0]["what"] if line.topic["moments"] else "quiet", "text": line.text, "mood": line.mood})
        self.recent.append({**line.out, "at": time.time()})
        who = next((m for m in line.topic["moments"] if m["what"] == "chat"), None)
        for who in (m for m in line.topic["moments"] if m["what"] == "chat"):
            self.director.memory.chat(who["user"], who["text"], line.text, open=not line.out.get("closed"))
        self.post(caption={"text": line.text, "seconds": round(line.seconds(), 2), **({"to": {"user": who["user"], "text": who["text"]}} if who else {})})
        self.tell(said={"id": line.id, "mood": line.mood, "speed": line.speed, "text": line.text, "about": line.topic["moments"][0]["what"] if line.topic["moments"] else "a shout" if line.topic.get("short") else "just talking",
                        "to": line.topic["message"], "waited": self.stats[-1]["after"], "wrote": round(self.takes, 1)})

    def finished(self, now):
        """The real end of a line, once all of its sound is known."""
        if self.stats and self.current:
            self.stats[-1]["end"] = now + self.mixer.left()


def watch(port, moments, stop, note):
    """Asks the game every two seconds how it stands. `note` is where games/tiktok.mjs writes down how the real LIVE is doing."""
    while not stop.wait(2.0):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/_facts", timeout=2) as reply:
                if now := situations.standing(json.load(reply) or {}):
                    try:
                        live = json.loads(note.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        live = {}  # no real LIVE, or it is being written right now
                    moments.put({"what": "now", **now, "viewers": live.get("viewers", 0) if live.get("state") == "live" else None})
        except (OSError, ValueError, KeyError, TypeError):
            pass  # the page is loading, or the game is on its menu


def listen(port, moments, stop):
    """Everything that happens in the game, as it happens. Tries again whenever the game is opened anew."""
    while not stop.is_set():
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/_moments", timeout=3600) as feed:
                for row in feed:
                    if row.startswith(b"data: "):
                        moments.put(json.loads(row[6:]))
        except (OSError, ValueError):
            pass
        time.sleep(0.7)


def accused(waiting):
    """The latest comment that says this is a recording."""
    return max((e for e in waiting if asks_if_recorded(e.text)), key=lambda e: e.at, default=None)


def comments(file, moments, dice, stop, every=(5, 16)):
    """The fake chat: somebody writes something every now and then."""
    lines, names, now = [], [], ""
    for row in map(str.strip, Path(file).read_text(encoding="utf-8").splitlines()):
        if row.startswith("["):
            now = row.strip("[]")
        elif row and not row.startswith("#"):
            if now == "names":
                names.append(row)
            elif now in ("normal", "opinion", "suggestion", "troll", "politics"):
                lines += [({"normal": "chat", "opinion": "chat"}.get(now, now), row)] * (3 if now in ("normal", "opinion") else 1)
    while not stop.wait(dice.uniform(*every)):
        kind, text = dice.choice(lines)
        moments.put({"what": "comment", "user": dice.choice(names), "text": text, "kind": kind})


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("data", type=Path), p.add_argument("voice", type=Path)
    p.add_argument("--port", type=int, default=7412), p.add_argument("--out", action="append", default=[]), p.add_argument("--hear", action="store_true"), p.add_argument("--page", action="store_true")
    p.add_argument("--wav"), p.add_argument("--chat"), p.add_argument("--luro"), p.add_argument("--seed", type=int), p.add_argument("--seconds", type=float)
    a = p.parse_args()
    lock = threading.Lock()

    def tell(**m):
        with lock:
            print(json.dumps(m, ensure_ascii=False), flush=True)

    from brain import Brain, start_luro
    from picker import QUIET, Event, Picker, Settings, bar

    stop, moments, dice, server = threading.Event(), queue.Queue(), random.Random(a.seed), None
    speech = Speech(a.voice, sys.stderr)
    address = a.luro
    if not address:
        address, server = start_luro()
    brain = Brain(a.data, address)
    memory = Memory(a.data / ("viewers.pretend.json" if a.chat else "viewers.json"))  # made-up viewers must not end up between the real ones
    director, mixer = Director(memory, dice), Mixer()
    director.opinions = situations.topics(a.data / "topics.txt")
    talker = Talker(brain, speech, mixer, director, a.port, tell, loudness(a.data))
    if lately := memory.back():  # the voice was started again during a stream
        talker.recent, director.greeted, director.fans = lately["recent"], set(lately["greeted"]), set(lately["fans"])
    picker = Picker(brain.embed, Settings(max_age=20, same_person=(5, 8), risky=(5, 10), patient=True), log=a.data / "picked.jsonl")
    brain.line(dict(kind="chat", message="are we live", user="chat"))  # the first answer is slow, so nobody has to wait for it
    brain.matters("hello")
    brain.line(dict(kind="good moment", message="You are live.", user="", form="help"))  # and so is the first shout
    if not speech.ready.wait(300) or speech.child.poll() is not None:
        raise RuntimeError("The voice did not start. It needs about 3.4 GB of free graphics memory")
    if a.wav and not a.page:
        threading.Thread(target=film, args=(a.wav, mixer, stop), daemon=True).start()
    if a.page:
        threading.Thread(target=into_page, args=(a.port, mixer, stop, a.wav), daemon=True).start()
    held = [] if a.wav or (a.page and not a.out and not a.hear) else speakers([*a.out, *([None] if a.hear or not a.out else [])], mixer)
    threading.Thread(target=listen, args=(a.port, moments, stop), daemon=True).start()
    threading.Thread(target=watch, args=(a.port, moments, stop, a.data / "games/tiktok.json"), daemon=True).start()
    if a.chat:
        threading.Thread(target=comments, args=(a.chat, moments, dice, stop), daemon=True).start()

    def judge():
        """How much a comment is worth takes a moment, so it is asked on the side."""
        known = {}
        while not stop.is_set():
            try:
                at, m = judging.get(timeout=0.5)
            except queue.Empty:
                continue
            key = " ".join(m["text"].lower().split())
            try:
                known[key] = known[key] if key in known else brain.matters(m["text"])
            except (OSError, ValueError, KeyError):
                continue
            moments.put({**m, "what": "judged", "at": at, "worth": known[key]})

    judging = queue.Queue()
    threading.Thread(target=judge, daemon=True).start()

    def commands():
        for row in sys.stdin:
            if row.strip():
                r = json.loads(row)
                moments.put({"what": "hush"} if r.get("hush") else {"what": "comment", "kind": "chat", **r["chat"]})
        if not a.seconds:
            stop.set()

    threading.Thread(target=commands, daemon=True).start()
    tell(ready=True, answers=len(brain.answers), louder={k: round(v, 2) for k, v in talker.gains.items()})
    began, look, saved, number, caught, refused = time.perf_counter(), 0.0, time.time(), 0, float("-inf"), float("-inf")
    try:
        while not stop.is_set() and speech.child.poll() is None:
            now = time.perf_counter()
            if a.seconds and now - began > a.seconds:
                break
            while not moments.empty():
                m = moments.get()
                if m["what"] == "hush":
                    mixer.hush()
                    talker.drop()
                elif m["what"] == "comment":
                    if not allowed(m["text"]) or situations.says_nothing(m["text"]) and picker.a_minute(time.time()) > QUIET:  # "yes it is", "there u go": they mean something to their writer only
                        continue
                    if judging.qsize() < 24:  # more than a chat of several hundred comments a minute
                        judging.put((time.time(), m))
                elif m["what"] == "judged":
                    number += 1
                    print(f"comment worth {m['worth']:.1f}: {m['text'][:80]}", file=sys.stderr, flush=True)  # only in the log on this PC, to see why one got no answer
                    picker.event(Event(id=str(number), at=m["at"], user=m["user"], text=m["text"], kind=m["kind"], worth=m["worth"]))
                else:
                    director.hear(m, now)
            # Only comments that everybody would react to get an answer, and the best one goes first.
            if now > look and not any(m["what"] == "chat" for m in director.waiting):
                look, busy = now + 0.3, picker.a_minute(time.time())
                choice = picker.pick(time.time(), least=bar(busy))
                e = accused(picker.waiting.values()) if now >= refused + CAUGHT_AGAIN / 3 else None  # nobody gets to call this a recording and hear nothing
                e = e or next((e for e in picker.events if e.id == choice["id"]), None)
                if e and (asks_if_real(e.text) and now < caught + CAUGHT_AGAIN or (asks_for_song(e.text) or asks_if_recorded(e.text)) and now < refused + CAUGHT_AGAIN / 3):  # everybody writes it at once, and one answer is enough
                    picker.events.remove(e)
                elif e:
                    look = now + float(np.interp(busy, (3, 20), GAP))
                    caught = now if asks_if_real(e.text) else caught
                    refused = now if asks_for_song(e.text) or asks_if_recorded(e.text) else refused
                    picker.answered(e.id, time.time())
                    director.waiting.append({"what": "chat", "user": e.user, "text": e.text, "at": now, "weight": ACCUSED if asks_if_recorded(e.text) else WEIGHT["chat"][0], "id": None})  # that goes before a normal gift, too
            talker.finished(now)
            talker.step(now)
            if time.time() - saved > 20:
                saved = time.time()
                memory.save()
                memory.keep(talker.recent, director.greeted, director.fans)
            time.sleep(0.01)
    finally:
        stop.set()
        memory.save()
        for stream, _ in held:
            stream.stop()
        speech.child.stdin.close()
        if server:
            server.kill()
        time.sleep(0.1)
        if a.wav:
            Path(a.wav).with_suffix(".json").write_text(json.dumps({"began": mixer.began, "zero": time.time() - time.perf_counter(), "lines": talker.stats}), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"error": str(e) or type(e).__name__}), flush=True)
        raise
