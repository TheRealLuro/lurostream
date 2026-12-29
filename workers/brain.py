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
import math
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path

import numpy as np

from corpus import PRIVATE, build, situation
from demos import LINES, own
import lingo
from judge import COMMENT_CHECK, LINE_CHECK, line_question
from limits import CLAIMS, DENIES, MACHINE, LIVE as SAYS_LIVE, PROMISES, REFUSES, TAPE, allowed, asks_for_song, asks_if_real, asks_if_recorded
from tied import tied
from situations import ABOUT_PLAY, WISH, WISHED, WISHES, BIG, EVENTS, RUSH, called, comments, follows, hail, named, setting, welcome
from spoken import spoken
from streamer import KNOWN, ROWS, SHARE, offer, overdone, used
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
LIVE = """You are a live streamer playing a game and talking to chat. You are told what just happened, and you write what you say out loud, word for word, with how you say it in front: (mood, speed).
Somebody who only hears this one line has to understand it: say what happened to you or what they asked, and then what you think about it. It is one thought from start to end: every sentence grows out of the one before it, never a row of separate remarks, and never a slogan at the end.
The streamer is "I". Whoever did it or wrote it is "you". Never mix up who did what to whom.
Talk like in the earlier lines, with the same words and the same grammar: loud, cocky, funny, a little dramatic, never like an assistant. When it hits you, say it twice. Say the viewer's name once.
When something happens in the game, you do not describe it like a reporter, you make no clever comparisons and no jokes about it. You just react, for real: you cannot believe it, you get mad at them and at chat, you want them banned, you say you are done with this stream, or you swear that it will not stop you. When it helps you, you are the best there is, or they are.
When it is a comment, you are just talking, relaxed, like to a friend next to you. Say it back first, so everybody knows what you are answering. Then answer exactly that and say why, thinking out loud: some bits are only two words, some run on with because, so, but and like, and you say a bit twice when you mean it.
What stands in brackets is only an idea for you, never read it out. Never take a side in politics. No emoji.
""" + KNOWN
BURST = 9  # the most words of a shout when it is all too much
SCREAM = 16  # and of the scream for a huge gift
SHOUT = 18  # the most words of a reaction to something in the game. About six seconds
OWN = 6  # with this many recorded reactions to one kind of moment, Luro learns that kind from the owner alone. The lines written for them by somebody else were heard as weird and not like them
# What the owner goes on with after the first shout. One of the two lines that are written at a time gets one of these as an idea, never the same twice in a row.
MOVES = {True: ["Tell the mods to ban them", "Blame everybody who is watching", "Say you are turning the stream off", "Swear that it will not stop you, because you are too good", "You cannot believe that it happened right now", "All your work was for nothing", "You were so close", "Call them a traitor", "Say that it is fine and that you will just do it again"],
         False: ["Tell everybody to spam W's for them", "Call them the goat", "Brag that nobody can beat you now", "Take back everything bad you ever said about them", "Say that they saved you", "You cannot believe how good that is"]}
CLEVER = re.compile(r"\b(like (a|an|my|some|somebody|when) \w+|(bigger|smaller|taller|faster|slower) than|as (big|tall|small|slow|fast) as|grandma|grandpa|my mom)\b", re.I)  # the owner never does that when something happens
# When somebody says that this is an AI. It gets a joke that plays along, never a denial.
SCREAMS = ["OH MY GOSH, DUDE! YOU ARE INSANE!", "HOLY CRAP, DUDE! WHAT THE HELL!"]
# Somebody wants to pick the music.
REQUESTS = [("can I request a song", "laughing", "Can you request a song? No! My stream, my music, dude."), ("can you play some drake", "sarcastic", "Play some Drake? Nah, bro, nobody touches the music but me."),
            ("song request please", "annoyed", "No song requests, chat! Last time I'm saying it. You get what you get."), ("can you change the song", "sarcastic", "Change the song? Absolutely not, this one's a banger."),
            ("pass me the aux", "laughing", "The aux? You? No way, bro, I don't trust you with that."), ("do you take requests", "chill", "Requests? Nope, sorry, dude. You can mess up my game, but not my playlist.")]
# Somebody says that the stream is a recording. What is said against it has to be true: it answers them right now, by name.
TAPED = [("this is a recording", "laughing", "A recording? {who}, I just said your name, dude! How would a recording know that?"), ("is this live", "hype", "Is this live? {who}, I'm talking to you right now! Yes, it's live, bro."),
         ("bro this is prerecorded", "sarcastic", "Prerecorded? You're crazy, {who}! Send a gift and watch my game fall apart, live."), ("its just a loop", "annoyed", "A loop? {who}, are we serious? This is not a recording, type something and I'll read it."),
         ("old video", "sarcastic", "An old video? {who}, how would a video know your name? We're live, bro."), ("ur not live", "laughing", "Not live? {who}, I'm literally reading your comment, dude! It's not a recording.")]
# Somebody comes in. "Welcome back" is only for people who really were here before, and then the scene says so.
BACK = re.compile(r"\b(?:welcome back|(?:good|great|nice) to (?:see|have) you (?:back|again)|you(?:'re| are) back|(?:is|'s) back|back again|long time no see|miss(?:ed|ing) (?:you|y'all)|where (?:have|were) you been)\b", re.I)


# The viewers are at home. Nobody sits next to the streamer, nobody is seen, and what they are watching is this stream.
ROOM = re.compile(r"\bwhat (?:are you|you|y'all|are y'all) (?:watching|playing)\b|\b(?:close to|in front of|behind|into|look at|on) (?:the|my) (?:camera|cam|screen|monitor)\b|\bblock(?:ing)? my (?:view|screen)\b|\b(?:sit|sitting|stand|standing) (?:next to|beside|behind) me\b|\bi (?:can )?see you (?:sitting|standing|there|in)\b|\b(?:have|take|grab) a seat\b|\bclose the door\b", re.I)


# When nobody has written anything, nobody has asked anything either.
NOBODY = re.compile(r"\b(?:you|y'all|you guys|chat|everybody|everyone|somebody|someone|people)(?:'re| are| is| keep| keeps| just)? (?:all )?(?:ask(?:s|ed|ing|in'?)?|wonder(?:s|ed|ing|in'?)?|want(?:s|ed)? to know|said|told me)\b", re.I)


# He read out how much of a level was done, and begged a chat of two people to write.
READS = re.compile(r"\bpercent\b|\d ?%|\bhalf ?way\b", re.I)
BEGS = re.compile(r"\bdead chat\b|\bchat(?:'s| is|'s so| is so) (?:dead|quiet|asleep|sleeping)\b|\b(?:talk|say something|write something|type something) to me\b|\bsay something\b|\b(?:is )?any(?:body|one) (?:even )?(?:there|here|alive|watching)\b|\bso quiet\b|\b(?:start|keep) (?:donating|gifting)\b|\bwhy (?:is (?:nobody|no one)|are you all so quiet)\b", re.I)


def begging(scene, text):
    """Whether a line begs for chat or reads the progress out loud, and nobody has brought that up."""
    return any(r.search(text.replace("\u2019", "'")) and not r.search(scene) for r in (READS, BEGS))


# What cannot be true about somebody who has just come in, or what nobody says to them: he cannot see them, does not know who came first, and it is him who plays.
AWKWARD = re.compile(r"\b(?:lurk\w*|backseat\w*|looking (?:good|great|fine)|the first (?:ones?|person|people|viewers?)|first (?:ones?|person|people) (?:here|to)|(?:are|you're|guys) late|how long you|you (?:can|will|gonna|'ll) survive|you (?:don't|do not) exist|where the gaps are|last time)\b", re.I)


def to_himself(text):
    """Whether a line that nobody caused answers a question: one that nobody asked, or its own."""
    return bool(NOBODY.search(text.replace("\u2019", "'")) or re.search(r"\?\s+\S", text))


def stranger(scene, text):
    """Whether a line treats somebody like an old friend, and nothing says that they are one."""
    return bool(BACK.search(text.replace("\u2019", "'"))) and not re.search(r"\b(?:back|miss\w*)\b", scene, re.I)


WELCOMES = [("hype", "Yo, {who}! What's up, bro?"), ("chill", "Hey, {who}, welcome in."), ("chill", "What's up, {who}? How you doing?"),
            ("laughing", "Oh, {who} is here! Yo, yo, welcome."), ("hype", "{who}! Welcome, welcome."), ("chill", "Yo, {who}, good to see you, dude.")]  # short, like somebody who is busy playing. Longer ones made every hello a little speech
PLAIN_NO = [REQUESTS[2], REQUESTS[5], ("", "sarcastic", "Nah, bro, nobody touches the music but me."), ("", "laughing", "You guys can break my game, but the music is mine!")]  # these fit however somebody asks
CAUGHT = [("are you ai", "laughing", "Oh no, they found me! Chat, act normal, act normal!"), ("this is a bot", "sarcastic", "And this bot is still better at the game than you, so what does that make you?"),
          ("bro is a robot", "laughing", "You figured that out all by yourself? Somebody give this guy a medal, chat!"), ("ai voice", "sarcastic", "Yeah, and the trash talk comes for free. Now watch this level."),
          ("is this real", "laughing", "You're crazy, dude, you come in here and that's your first question? Beep boop, sit down and watch."),
          ("stop lying we know its ai", "annoyed", "You're crazy, bro, you're actually crazy. My circuits are hurting right now!"), ("are you even real", "sarcastic", "Ask my cousin, he's a toaster. Okay, chat, next level."),
          ("this guy is a bot lol", "shocked", "What? You are insane, dude! Mods, unplug him, not me!")]
# Another idea every time, because the same joke twice sounds more like a machine than anything else.
IDEAS = ["Call them crazy for it", "Act like you just got caught", "Tell the mods to do something about it", "Say that an update is coming, or that your battery is low", "Brag that a machine is beating them at everything",
         "Talk about your family of kitchen machines", "Ask them to solve a captcha first", "Offer to do their homework", "Say that this answer costs extra", "Thank the great detective", "Pretend to glitch in the middle of the sentence",
         "Ask who told them, because that was a secret", "Say they are the first one you will not let use your charger", "Make fun of how long it took them to notice"]
GAGS = "beep boop circuit toaster silicon battery update charger captcha homework detective medal unplug sarcasm module glitch oil bolts wires software factory microwave blender fridge vacuum mods extra secret".split()


def gags(text):
    return {g for g in GAGS if re.search(rf"\b{g}", text, re.I)}


CLEAR = 3  # from here on a line makes sense, see sense()
NONSENSE = 0.5  # below this nothing is said at all
GENERIC = "You are a funny live streamer talking out loud to your chat. Answer in one to four short spoken sentences. No emoji, no stage directions."
WARMTH = 0.9  # how freely Luro picks its words
CALM = 0.7  # and for what happens in the game, where it otherwise wandered off
ALWAYS = 40  # answers that are in every prompt. Luro reads them only once, so they cost no time
SHOWN = 8  # answers to the most similar situations
COPIED = 8  # more words in a row than this from one old answer is repeating, not reacting
THANKS = re.compile(r"\bthank|\bappreciate|\bthanks\b", re.I)
SHRUG = re.compile(r"(doesn.t|does not|didn.t|did not|don.t) (even )?(matter|affect|bother|care|do anything)|\bno big deal|\bit.s fine\b", re.I)
CHAT = ROOT / "hub/assets/chat.txt"
QWEN = Path(os.environ.get("BRAIN_MODEL") or ROOT / "models/qwen/Qwen3.5-9B-Ultra-Uncensored-Heretic-Q4_K_M.gguf")  # writes the lines. Read side by side with Luro's on the same events and comments, its lines made sense far more often
LURO = ROOT / "models/luro/luro-nemotron-bolt-e4b-Q4_K_M.gguf"  # does it when Qwen is not there
LIKE_ME = ROOT / "data/luro/like-me.gguf"  # what luro_train.py learned from the owner, if it was ever run. Fits Luro only
LIKE = 0.5  # how much of it counts. At full strength it makes up things that never happened, at a quarter it sounds more like an assistant than like the owner


def start_luro():
    """The language model on the graphics card, about 5.8 GB. Gives the address and the running program."""
    luro = not QWEN.exists()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = tied(subprocess.Popen([str(ROOT / "tools/llama.cpp/llama-server.exe"), "-m", str(LURO if luro else QWEN),
                               "-ngl", "99", "-c", "24576", "-np", "4", "--jinja", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "-ub", "256", "--cache-ram", "0",  # the smaller numbers in its memory save 0.3 GB. it kept 5 GB of old prompts in memory, and the desks have theirs anyway. Four desks that each keep their examples in memory: two write a line at the same time, one checks lines, one looks at comments
                               *(["--swa-full"] if luro else []), *(["--lora-scaled", f"{LIKE_ME.relative_to(ROOT).as_posix()}:{LIKE}"] if luro and LIKE and LIKE_ME.exists() else []),
                                "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT,  # the add-on has to be a path without a colon
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sys.stderr))
    address = f"http://127.0.0.1:{port}"
    for _ in range(240):
        if server.poll() is not None:
            raise RuntimeError("Luro did not start. It needs about 6 GB of free graphics memory")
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


TAIL = re.compile(r"(?<=[.!?])\s+(?:whatever|alright)(?:,? (?:whatever|alright|bro|guys|chat|man))*[.!]*$", re.I)  # a saying stuck on the end that belongs to nothing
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


def hollow(text):
    """Mostly the same words again: "Chat, chat, chat, chat" or "bro, bro, bro, no, no, no"."""
    ws = words(text)
    return len(ws) > 5 and len(set(ws)) < 0.6 * len(ws)


FILLERS = re.compile(r"\b(honestly|seriously|basically|literally|totally|absolutely|you know|i guess|period|i swear|trust me|clutch|chaos|just)\b", re.I)


LIMP = re.compile(r"\b(nice one|you did it|i appreciate|appreciate (?:the|it|that)|i guess|kind of|sort of|a classic|it's (?:also|just|still)|that's just|not (?:even )?sure|pretty much|at least|i suppose|a bit|quite|simple as that|i need a (?:minute|moment)|whatever|annoying|ridiculous)\b", re.I)


def piled(text, names):
    """Calls two people in one breath, like "bro, Mia" or "guys, River": nobody talks like that."""
    who = "|".join(map(re.escape, names)) or "$^"
    call = "bro|dude|man|yo|guys|chat|everyone"
    return len(re.findall(rf"\b(?:{call}),? (?:{who})\b|\b(?:{who}),? (?:{call})\b|\b(?:{call}), (?:{call})\b", text, re.I))


def picks_up(message, text, first=14):
    """The beginning of the answer says what the comment was about."""
    ws = {w[:5] for w in words(message) if len(w) > 3 or w.isdigit()} or {w for w in words(message)}
    return not ws or bool(ws & {x for w in words(text)[:first] for x in (w[:5], w)})


def unanswered(message, text, user):
    """How far an answer misses its comment: nobody can tell what it is about, or it talks about the viewer instead of to them."""
    about = re.search(rf"\b{re.escape(user.split()[0])}\b[^.!?]{{0,24}}\b(says|said|asks|asked|wants to know)\b", text) if user else None
    return (2.5 if not picks_up(message, text) else 0) + (2.5 if turned(message, text) else 0) + (4 if about else 0) + 0.8 * len(LIMP.findall(text))


YOU = {"you": "you", "u": "you", "ya": "you", "your": "your", "ur": "your", "youre": "you're", "you're": "you're", "yours": "your"}


def turned(message, text):
    """Whoever says a comment back has to turn it around: "you are the best" is "I'm the best?" out loud. True when it stayed as it was."""
    said, asked = re.findall(r"[a-z']+", re.split(r"[.!?]", text.lower())[0]), re.findall(r"[a-z']+", message.lower())
    pairs = lambda ws: {(YOU[a], b) for a, b in zip(ws, ws[1:]) if a in YOU}
    return bool(pairs(asked) & pairs(said))


def mixed_up(text, scene):
    """Talks about a thing from the other game: a shredder while it cuts grass with a strimmer."""
    return sum(re.search(word, text, re.I) is not None and re.search(word, scene, re.I) is None and re.search(other, scene, re.I) is not None
               for word, other in ((r"shredder|leaf blower", r"grass|strimmer|lawn|blade"), (r"strimmer|\bblade", r"leaf|leaves|shredder|blower")))


BLAME = re.compile(r"\b(hit(?:ting|s)? me|attack\w*|against me|jump(?:ing|ed) me|mess(?:ing|ed) (?:with|up)|ruin\w*|grief\w*|take it back|stop (?:it|that|this|doing|sending)|ban (?:this|him|her|them|that)|did (?:i|we) (?:ever )?do to|why (?:are|would|did) you|you guys are broken|troll\w*|cooked)\b", re.I)


def ungrateful(kind, text):
    """Takes help for an attack: "a tornado and a mower hitting me at the same time"."""
    return 3 * min(2, len(BLAME.findall(text))) if kind == "good moment" else 0


LINKS = re.compile(r"\b(?:because|cause|so|but|and|then|like|when|if|since|that's why|which)\b", re.I)
SLOGANS = re.compile(r"\bbuilt different\b|\bmain character\b|\bskill issue\b|\bcook(?:ing)? (?:everyone|you all)\b|\bwatch me cook\b|\bi'?m the goat\b|\bthat'?s cap\b|\brage bait\b|\bwhat'?s next\b|\bstay tuned\b|\bdone with this stream\b", re.I)


ASKS_BACK = re.compile(r"(?<=[.!?])(?:\s+(?:(?:so|and|but|now),? )?(?:tell me,? )?(?:what about (?:you|y'all)|how about (?:you|y'all)|what's (?:your (?:pick|answer|take)|up|next|yours)|what do you (?:think|guys think|say)|and you|you agree|do you (?:agree|save|like)[^.!?]*)[^.!?]{0,14}\?)+\s*$", re.I)


def answered(text):
    """Without "What about you?" at the end. The model hands every question back like an interviewer, and the owner just answers."""
    short = ASKS_BACK.sub("", text).strip()
    return short if len(short.split()) >= 6 else text


def choppy(text):
    """An answer in chat that is a row of remarks instead of one thought, or shouted. The owner links seven words in a hundred, and hardly ever shouts there."""
    parts, ws = [words(p) for p in re.split(r"(?<=[.!?])\s+", text) if words(p)], words(text)
    long = [len(p) for p in parts]
    return ((2 if len(ws) > 11 and not LINKS.search(text) else 0) + 1.5 * len(SLOGANS.findall(text)) + 0.6 * max(0, text.count("!") - 1)
            + (1 if len(parts) > 2 and max(long) - min(long) < 4 else 0))  # every sentence as long as the last one is how a machine reads


def limp(text):
    """A shrug, where the owner would yell: "It's a nice one, but it's also annoying"."""
    return 1.3 * len(LIMP.findall(text)) + (1.2 if not re.search(r"[!?]", text) else 0) + (0.6 if "!" not in text else 0)


def habits(text, before, scene):
    """What makes line after line sound like the same machine: the same small words, a name at the start every time, and "again" for the first time."""
    here, lately = [{w.lower() for w in FILLERS.findall(t)} for t in (text, " ".join(before[-4:]))]
    starts = lambda t: re.match(r"[A-Z]\w+(?: [A-Z]\w+)?(?:,| \w+ed\b| (?:just|made|sent|put|gave|got|says|said|built|cut|locked)\b)", t) is not None
    return (0.7 * max(0, len(here - {"just"}) - 1) + 0.9 * len(here & lately) + (2 if before and starts(text) and starts(before[-1]) else 0)
            + (4 if re.search(r"\b(second|third|fourth|fifth) time\b", text, re.I) and "time already" not in scene else 0)
            + (3 if re.search(r"\b(he|she|him|his|her)\b", text, re.I) and not re.search(r"\b(he|she|him|his|her)\b", scene, re.I) else 0)  # nobody knows that about a viewer
            + (4 if re.search(r"\bagain\b|\banother\b", text, re.I) and "time already" not in scene and not re.search(r"\bagain\b|\banother\b|\bmore\b", scene) else 0))


def stiff(text, scene, vocabulary):
    """Long words that the owner never says, like "completely overwhelmed by this chaos". What the scene says is fine."""
    known = set(words(scene)) | vocabulary
    return 2.5 * sum(len(w) > 7 and w not in known for w in set(words(text)))


def parrot(scene, text):
    """Only tells what happened, in the words it was told: "Bento dropped a giant leaf on my garden". Everybody saw that already."""
    same = lambda t: re.sub(r"\b(your|you|my|me|i)\b", "x", once(t).lower())
    return max(0, copied(same(text), [same(scene)]) - 4)


def deaf(way, text):
    """Was told to call out to chat or the mods, and does not. Or to say something more than once, and says it once."""
    if not way:
        return 0
    calls = re.search(r"\b(chat|mods)\b", way, re.I) and not re.search(r"\b(chat|mods?|guys|everyone|everybody|y'all|you all)\b", text, re.I)
    return 2 * bool(calls) + 2 * bool(re.search(r"\b(again and again|over and over|more than once|twice)\b", way) and not repeats(words(text)))


def echo(text, before, names=()):
    """Nearly the same sentence as one of the last lines, in other words: "stop making that grass grow back", "stop making grass grow right behind me"."""
    own = {w for n in names for w in words(n)}
    of = lambda t: {w for w in words(t) if len(w) > 3} - own
    here = of(text)
    return 4 * max((max(0.0, len(here & of(b)) / max(4, min(len(here), len(of(b)))) - 0.45) for b in before[-4:]), default=0)


HA = r"(?:[bmw]*u?[ae]*(?:h+[aeiou]+){2,}h*|h[aeio]h?(?:[ -]+h[aeio]h?)+)"
LAUGH = re.compile(rf"\s*(?<![\w-]){HA}(?:[ ,!-]+{HA})*(?![\w-])[ ,.!?~]*", re.I)


def without_laughs(text):
    """"BWHAHAHAHA!" is no word, and the voice read it out like one. Nobody can hear from a spelling how the owner laughs."""
    parts, out = LAUGH.split(text), ""
    for p in filter(None, (p.strip(" ,") for p in parts)):
        out += (" " if out else "") + (p[0].upper() + p[1:] if not out or out[-1] in ".!?" else p) if not out or out[-1] in ".!?," else ", " + p
    return out if len(parts) > 1 else text


CURSES = re.compile(r"\b(?:\w*fuck\w*|\w*shit\w*|bitch\w*|asshole\w*|dick\w*|pussy|cunt|whore|slut\w*)\b", re.I)  # hell and crap are fine
DIGIT = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())} | {"oh": "0", "o": "0"}
BY_DIGIT = re.compile(rf"\b(?:one|two|three|four|five|six|seven|eight|nine)(?:[ -](?:{'|'.join(DIGIT)})){{1,3}}\b", re.I)


def whole_numbers(text, told):
    """"My record is one zero six levels": a number that he was told, read digit by digit. Then it is one number again."""
    known = set(re.findall(r"\d+", told))

    def one(m):
        n = "".join(DIGIT[w.lower()] for w in re.split(r"[ -]", m[0]))
        if n not in known:
            return m[0]
        n, a = int(n), "A" if m[0][0].isupper() else "a"
        return spoken(str(n)) if not 100 < n < 200 else f"{a} hundred and {spoken(str(n - 100)).lower()}"
    text = BY_DIGIT.sub(one, text)
    text = re.sub(r"(?<![\d,.$])1(0[1-9]|[1-9]\d)(?![\d%]|[,.]\d)", lambda m: "a hundred and " + spoken(str(int(m[1]))).lower() if "1" + m[1] in known else m[0], text)
    return re.sub(r"\b(that|this|the|my|your|a) a (?=hundred\b)", r"\1 ", text, flags=re.I)  # "until I hit that a hundred and six mark"


# What a language model thinks a streamer sounds like. In one night "endless pipe" came 66 times, "listen up" 51 times and "like a boss" 30 times, and the owner says none of it.
STOCK = re.compile(r"\b(?:chaos|wild (?:ride|stream)|train ?wreck|welcome aboard|buckle up|strap in|grab (?:a|some) (?:snack|seat|popcorn)\w*|stick around|like a (?:boss|pro|champ|king|ninja|leaf)|listen up|in for a|let's find out|don't (?:worry|blink)|"
                   r"endless\w*|steer\w* through|weav\w+|nobody's business|g-?force|fresh meat|perfect time|get comfortable|piece of cake|child's play|show you how|in my sleep|like butter|bring it on|you picked a|name matches|a boss)\b", re.I)


ABOUT_NAMES = re.compile(r"\b(?:names?|tags?|usernames?|handle|called)\b", re.I)  # "you got the name of a monkey or something?" to somebody who has just come in


def stock(scene, text):
    """How many of those are in a line, apart from what somebody else brought up."""
    return len({m.lower() for m in STOCK.findall(text.replace("\u2019", "'"))} - {m.lower() for m in STOCK.findall(scene.split(" says: ", 1)[1])} if " says: " in scene else {m.lower() for m in STOCK.findall(text.replace("\u2019", "'"))})


def not_forever(text):
    """The owner does say "bro, bro, bro". "Ooh, ooh, ooh, ooh, ooh" in place of an answer is something else."""
    return re.sub(r"\b(\w+)((?:[ ,.!?]+\1\b){3,})", lambda m: ", ".join([m[1]] + [m[1].lower()] * 2), text, flags=re.I)


OTHER = re.compile(r"^@?([^\W\d_][\w.]{2,}) (?:is|isn'?t|does|doesn'?t|can'?t|won'?t|didn'?t|said|says|has|was|wants|thinks|likes|hates|left|speaks|plays)\b", re.I)
NOBODY_ELSE = set("bro bruh dude man guy streamer luro chat game stream live video audio sound music voice mic screen lag wifi internet phone ping level this that there here what who she they you nobody everybody everyone someone somebody anyone tiktok".split())


def somebody_else(text, vocabulary):
    """The name that a comment is about, if it is not the streamer: "andres doesnt speak english" was answered as if he were Andres."""
    m = OTHER.match(text.strip())
    return called(m[1]) if m and m[1].lower() not in NOBODY_ELSE | vocabulary else ""


EARLY_ON = re.compile(r"\b(?:right at the (?:start|beginning)|from (?:nothing|zero|scratch|the bottom)|climb(?:ing)? back|(?:just|only) (?:started|getting started|starting)|the very (?:start|beginning))\b", re.I)


def untimely(text, stands):
    """Talks as if the run had just begun, ninety levels in."""
    m = re.search(r"with (\d+) levels in a row", stands or "")
    return bool(m and int(m[1]) >= 5 and EARLY_ON.search(text))


def worn(text, before, scene, usual):
    """Phrases and words that came a while ago already: "weaving through those gaps like nobody's business" twice, and "watch me cook" for everybody who
    came in. Whoever stays for ten minutes hears that. `usual` are words that the owner uses all the time."""
    known = usual | set(words(scene))
    old = [set(words(b)) for b in before[-16:]]
    often = sum(min(2, sum(w in o for o in old)) for w in set(words(text)) if len(w) > 3 and w not in known)
    return min(5, 0.7 * often) + 1.5 * max(0, min(3, copied(once(text), [once(b) for b in before]) - 3))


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
    """The names a line should say and does not. When three or more things happened at once, one name is enough, unless everybody asked something."""
    names = list(dict.fromkeys(s.get("names") or ()))
    missing = [n for n in names if not named(text, n)]
    return missing if s.get("every") or len(names) < 3 and not s.get("crowd") else names[:1] if len(missing) == len(names) else []


class Brain:
    def __init__(self, data, address):
        from picker import MiniLM

        everything = build(data)
        self.game = None  # what is being played on this stream
        self.ready_for = False  # the game for which the language model knows by heart what is in front of every line
        self.address, self.answers = address, [a for a in everything if a["about"] != PRIVATE]
        self.own = own(data)
        # Longer answers in chat where the owner explains something. Without them Luro learned the words and not how one thought leads to the next.
        known = {a["message"] for a in self.own}
        self.own += [dict(kind="chat", about=a["message"], user="", message=a["message"], mood=a["mood"], said=a["said"]) for a in self.answers
                     if a["kind"] == "chat" and a["about"] != "dodging-politics" and a["message"] not in known and 9 <= len(a["said"].split()) <= 48 and len(LINKS.findall(a["said"])) > 1]
        try:  # new sayings from everything that was recorded since the last time
            found = lingo.update(data, [a["said"] for a in everything], lambda before, q: self.odds(before, q, "yes", "no", 2))
        except Exception as e:  # a talk without new sayings is better than none
            print("sayings:", e, file=sys.stderr)
            found = lingo.load(data)["sayings"]
        lingo.learn(found)
        self.style = Style(everything, self.own)
        self.joke_file = Path(data) / "jokes.json"  # what was said to those who called this an AI
        try:
            self.jokes = json.loads(self.joke_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.jokes = []
        self.moved, self.bursts = [], []  # the last of the MOVES, and of the shouts when it is all too much
        self.both, self.dice = ThreadPoolExecutor(2), np.random.default_rng()
        self.usual = {w for w, _ in Counter(w for a in self.answers for w in words(a["said"])).most_common(220)}
        self.vocabulary = {w for a in self.answers for w in words(a["said"])} | {w for d in LINES for w in words(d["said"])} | set(words(KNOWN))
        self.alone = {k for k in ("bad moment", "good moment", "gift", "chat") if sum(a["kind"] == k for a in self.own) >= OWN}
        self.lines_near = [*LINES, *self.own]
        self.shown = [once(d["said"]) for d in self.lines_near] + [once(r[-1]) for r in ROWS]
        self.streaming = [(d["message"].split("\n")[0], d["said"]) for d in LINES if used(d["said"])]  # lines that have a streamer word in them
        self.thanked = np.array([d.get("big", False) for d in self.lines_near])
        self.embed = MiniLM(ROOT / "models/all-MiniLM-L6-v2")
        self.known = self.embed([a["message"] for a in self.answers])
        self.near = self.embed([a["message"] for a in self.lines_near])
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

    def odds(self, before, last, a, b, slot):
        """How much more likely the model says `a` than `b`."""
        body = {"messages": [*before, {"role": "user", "content": last}], "temperature": 0, "max_tokens": 1, "logprobs": True, "top_logprobs": 20, "id_slot": slot, "cache_prompt": True,
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0}
        request = urllib.request.Request(self.address + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            top = json.load(reply)["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        yes, no = (sum(math.exp(t["logprob"]) for t in top if t["token"].strip().lower() == w) for w in (a, b))
        return math.log((yes + 1e-6) / (no + 1e-6))

    def sense(self, scene, text):
        """How sure the model is that a normal person would say this at that moment. On 16 good and 15 odd lines the good ones scored higher in 92 of 100 pairs,
        and only in 70 without the examples in judge.py: good ones got about 4, odd ones about 1."""
        return self.odds(LINE_CHECK, line_question(scene, text), "ok", "odd", 2)

    def matters(self, text):
        """How much everybody watching would react if this comment was answered: above 1 is worth it even in a busy chat, below 0 hardly anybody cares.
        On 30 comments that matter and 41 that do not, 99 of 100 pairs were in the right order."""
        return 2.0 if asks_for_song(text) or asks_if_recorded(text) else self.odds(COMMENT_CHECK, text, "yes", "no", 3)  # a request always hears its no, and nobody gets away with calling this a recording

    def examples(self):
        """What is in front of every line, always the same, so Luro reads it only once: some of each kind, and the owner's own answers that somebody else can follow."""
        spread = lambda some, n: [some[int(i)] for i in np.linspace(0, len(some) - 1, min(n, len(some)))] if some else []
        def of(kind):  # every third one has a word in it that streamers use
            all = [a for a in LINES if a["kind"] == kind]
            plain, some = ([a for a in all if bool(used(a["said"])) == b] for b in (False, True))
            return [x for i, a in enumerate(spread(plain, 2 * len(some))) for x in ((a, some[i // 2]) if i % 2 else (a,))] if some else plain
        mine = lambda kind: [a for a in self.own if a["kind"] == kind]
        half = lambda kind, n: spread(mine(kind), n + 4) if kind in self.alone else [*spread(of(kind), n - len(m)), *m] if (m := spread(mine(kind), n * 3 // 5)) else spread(of(kind), n)
        kinds = half("bad moment", 9), half("chat", 9), half("good moment", 8), spread(of("quiet"), 4)
        return [self.example(a) for some in zip_longest(*kinds) for a in some if a]  # mixed, so no kind is far away

    @staticmethod
    def example(a):
        return situation(a["kind"], called(a["user"]) if a["user"] else "", a["message"]), a["mood"], a["said"]

    def closest(self, s, shown=5):
        """The lines for the situations that are most like this one, the closest last, because Luro looks at the end the most.
        Only one of them is about the very same thing, and not always the same one: with more, Luro only wrote them down again."""
        near = self.near @ self.embed([s["message"]])[0]
        if s["kind"] == "chat":
            near[near > 0.9] = -1  # the same comment again: what was said then would only be repeated
        elif s["kind"] == "quiet":
            near += self.dice.normal(size=len(near)) * 0.15  # there are only few kinds of quiet moments, so they get other examples every time
        near = near + 0.3 * (self.thanked == (s.get("note") == BIG)) + self.dice.normal(size=len(near)) * 0.04
        out, seen, own_ones = [], set(), 0
        for i in np.argsort(-near):
            a, mine = self.lines_near[i], i >= len(LINES)
            # Some of the closest are always the owner's own, because the others only know what an event is, and not how the owner talks about it.
            if s["kind"] in self.alone and not mine:
                continue
            if a["kind"] == s["kind"] and a["about"] not in seen and (s["kind"] in self.alone or own_ones < 2 if mine else len(out) - own_ones < shown - min(2, len(self.own))):
                out.append(self.example(a)), seen.add(a["about"])
                own_ones += mine
            if len(out) == shown:
                break
        return out[::-1]

    def lines(self, s, recent=(), about=lambda user, gift=False, text="": ""):
        """Like line(), but comments that wait together get one answer each, said one after the other. In one line for two people, Luro mixed them up or forgot one."""
        ms = s.get("moments") or ()
        if s.get("form") != "chats" or len(ms) < 2:
            return self.line(s, recent, " ".join(filter(None, (about(u, s["kind"] != "chat", s["message"] if s["kind"] == "chat" else "") for u in dict.fromkeys(m.get("user") for m in ms) if u))))
        said = []
        for m in ms:
            if one := self.line({**comments([m]), "way": ("", 5, 18)}, [*recent, *said], about(m["user"], text=m["text"]), tries=2):
                said.append(one)
        return {**said[0], "text": " ".join(x["text"] for x in said), "now": situation(s["kind"], "", s["message"])} if said else None

    @staticmethod
    def same_talk(s, recent):
        """What he said before that belongs to this line, for the language model to go on from. With his last two lines in front of everything, he kept
        coming back to them, however little they had to do with it. What he should not repeat is checked with all of them, see `before`."""
        now = time.time()
        if s["kind"] == "chat":  # what was said to the same person, asked or answered, and what everybody just heard, because that is what people write about
            who, old = s.get("user"), lambda r: now - r.get("at", now)
            mine = [r for r in recent if who and old(r) < 300 and (r["now"].startswith(f"{who} says:") or re.search(rf"\b{re.escape(who)}\b", r["text"]))][-2:]
            return [*mine, *(r for r in recent[-1:] if r not in mine and old(r) < 45)]
        return [] if s["kind"] in ("quiet", "join", "follow") else [r for r in recent if now - r.get("at", now) < 12][-1:]  # the same moment goes on

    @staticmethod
    def asked(s, recent):
        """The question he asked this person, if the comment can be the answer. "Nothing" to "what are you eating" was answered as if nobody had asked."""
        who, now = s.get("user"), time.time()
        if s["kind"] != "chat" or not who or "?" in s["message"] or re.match(r"(?:what|why|how|who|when|where|are|is|do|did|can|will)\b", s["message"], re.I):
            return ""
        for r in reversed(recent):
            q = [x.strip() for x in re.findall(r"[^.!?]+\?", r["text"]) if len(x.split()) > 2]  # "Nothing?" only repeats the comment
            if now - r.get("at", now) > 150 or r["now"].startswith(f"{who} says:") and not q:
                return ""
            if q and re.search(rf"\b{re.escape(who)}\b", r["text"]):
                return q[-1]
        return ""

    def line(self, s, recent=(), about="", without=(), tries=3):
        """The next line of the streamer. `s` is a situation (see situations.py), `recent` what came out of here before, oldest first, and `about`
        what is remembered. Two lines are written at the same time, and the one that makes the most sense counts."""
        self.prepare(s.get("game"))
        if s.get("form") in ("mess", "huge"):
            return self.outburst(s, recent)
        politics, real, song, taped = (s["kind"] == "chat" and f(s["message"]) for f in (self.is_politics, asks_if_real, asks_for_song, asks_if_recorded))
        song = song and not real
        wish = s["kind"] == "chat" and not (real or taped) and bool(WISH.search(s["message"]))
        scene = situation(s["kind"], s.get("user", ""), s["message"])
        way = s.get("way")  # an idea for this one, see FORMS in situations.py
        size = (4, 16) if real else (5, 18) if song or taped else way[1:] if way else (3, 16) if s.get("short") else (5, 16 if len(s["message"].split()) < 3 else 34) if s["kind"] == "chat" else (3, 10) if s["kind"] == "join" else (4, 15) if s["kind"] == "quiet" and s.get("small") else (5, 26)  # nobody holds a speech about "ayo?"
        talk, asked = self.same_talk(s, recent), self.asked(s, recent)
        other = somebody_else(s["message"], self.vocabulary) if s["kind"] == "chat" and s.get("user") else ""
        if not other and s["kind"] == "chat" and re.match(r"(?:he|she|they)(?:'?s|'?re)?\b", s["message"], re.I):  # still the one from their last comment
            other = next((o for r in reversed(talk) if " says: " in r["now"] and (o := somebody_else(r["now"].split(" says: ", 1)[1], self.vocabulary))), "")
        hurry = size[1] <= RUSH
        notes = ["" if s["kind"] in self.alone and s.get("note") == BIG else s.get("note", ""), about,  # the owner never thanks anybody who just hurt them
                  f'You asked {s["user"]}: "{asked}" This is the answer, so react to it.' if asked else "",
                  f"{other} is another viewer, not you. {s['user']} tells you something about {other}." if other else "",
                  "This is politics. Dodge it like you always do and give no opinion." if politics else "",
                 "They say you are an AI. Do not agree politely and do not explain anything: tease them with one short joke and play the robot, like in the examples. Never deny it, never say you are human, and never say that you are kidding." if real else "",
                 "They want to pick the music. Say no and tease them a little." if song else "",
                 f"They say this is a recording. It is not, it is live. Say so with their name, {s.get('user', '')}, and tease them: you are reading their comment right now." if taped else "", "One short sentence, ten words or less." if hurry else "",
                 f"{WISHED} {WISHES[int(self.dice.integers(len(WISHES)))]}" if wish else "",
                 s["stands"] if s["kind"] == "chat" and s.get("stands") and not wish and ABOUT_PLAY.search(s["message"]) else ""]  # the idea of `way` stays out: it pulled lines to things that nobody asked about
        now = scene + "".join(f"\n[{n}]" for n in [" ".join(n for n in notes if n)] if n)
        near = [(follows([{"user": a["user"]}])["message"], a["mood"], a["said"]) for a in self.answers if a["kind"] == "gift" and re.search(r"\bfollow", a["message"], re.I)][:4] if s["kind"] == "follow" else [(welcome([{"user": who}])["message"], mood, said.format(who=who)) for (mood, said), who in zip((WELCOMES[i] for i in self.dice.permutation(len(WELCOMES))), ("Mia", "Jayden", "Lena", "Kai", "Noah", "Zoe"))] if s["kind"] == "join" else [] if politics else [(situation("chat", "", asked), mood, said) for asked, mood, said in (CAUGHT[i] for i in self.dice.permutation(len(CAUGHT)))] if real else [(situation("chat", "", asked), mood, said) for asked, mood, said in (REQUESTS[i] for i in self.dice.permutation(len(REQUESTS)))] if song else [(situation("chat", who, asked), mood, said.format(who=who)) for (asked, mood, said), who in zip((TAPED[i] for i in self.dice.permutation(len(TAPED))), ("Mia", "Jayden", "Lena", "Kai", "Noah", "Zoe"))] if taped else self.closest(s)
        began = time.time()
        before, loud, best = [r["text"] for r in recent], s.get("form") in EVENTS or s.get("short"), None
        alone = s["kind"] in self.alone and s.get("form") in ("hurt", "help", "lost")
        if alone:  # the next gift waits until this is said, and longer lines made it wait for up to 16 seconds
            size, tries = (size[0], min(size[1], SHOUT)), min(tries, 2)
        for _ in range(tries):
            if best and time.time() - began > (1.2 if best[0] < 8 else 3):  # nobody waits longer for a slightly better line. With every new rule more lines were written twice, and he took three seconds in place of one and a half
                break
            said = [self.style.flavour(s["kind"], before, self.dice, len(set(s.get("names") or ())) == 1) for _ in (0, 1)]  # each of the two gets other words of the owner to talk with
            if s["kind"] == "chat":
                said = [said[0] if self.dice.random() < 0.25 else "", ""]  # the owner's own answers already show how they talk, and a saying that is asked for sounds forced
            if not politics and not song and not taped and not s.get("small") and self.dice.random() < SHARE.get(s["kind"], 0) and (hint := offer(s["kind"], scene, before, self.dice, self.streaming)):
                said[1] = hint  # what streamers say, in place of the owner's saying
            if alone and not hurry:
                left = [m for m in MOVES[s["kind"] == "bad moment"] if m not in self.moved[-4:]]
                said[1] = left[int(self.dice.integers(len(left)))]
                self.moved.append(said[1])
            if real:  # the joke is enough. Both desks get an idea that was not used lately
                new = [i for i in IDEAS if i not in [j["idea"] for j in self.jokes[-len(IDEAS) + 4:]]]
                said = ideas = [new[int(i)] for i in self.dice.permutation(len(new))[:2]]
            told = [now + (f"\n[{f}.]" if f and not politics else "") for f in said]
            for slot, out in enumerate(self.both.map(lambda slot: self.go_on(talk, told[slot], near, s.get("moods") or MOODS, ("fast",) if loud else ("normal", "fast"), size[1], slot, CALM if alone else WARMTH), (0, 1))):
                text = steady(ended(HANGING.sub("", ended(fresh(out["text"], before)))), 0 if loud else 1) if out else ""
                text = answered(text) if s["kind"] == "chat" else text
                text = whole_numbers(TAIL.sub("", text) or text, f"{now} {s.get('stands', '')}")
                if not text or s["kind"] == "quiet" and to_himself(text) or s["kind"] in ("quiet", "join") and (stock(scene, text) or CLEVER.search(text)) or s["kind"] in ("join", "follow") and ABOUT_NAMES.search(text) or s["kind"] in ("quiet", "join", "chat") and begging(scene, text) or s["kind"] == "follow" and not (THANKS.search(text) and "follow" in text.lower()) or s["kind"] in ("join", "follow") and AWKWARD.search(text.replace("\u2019", "'")) or s["kind"] in ("join", "chat", "quiet") and (stranger(scene, text) or ROOM.search(text.replace("\u2019", "'")) and not re.search(r"\b(?:cam\w*|face|screen)\b", scene, re.I)) or not allowed(text) or CLAIMS.search(text) or MACHINE.search(text) or real and DENIES.search(text) or song and (PROMISES.search(text) or not REFUSES.search(text)) or taped and (DENIES.search(text) or not SAYS_LIVE.search(text)):
                    continue
                sense = self.sense(s.get("check") or scene, text)
                old = max((copied(once(text), [once(a["said"])]) for a in self.answers), default=0)
                demo = copied(once(text), self.shown)
                again = copied(once(text), [once(b) for b in before]) if before else 0
                wrong = (1.5 * max(0, CLEAR + 1 - sense) + parrot(scene, text) + 2 * max(0, sum(len(re.findall(rf"\b{re.escape(n)}\b", text)) for n in s.get("names") or ()) - max(1, len(s.get("names") or ()))) + 2 * max(0, old - COPIED + 2) + 2 * max(0, demo - 5) + (8 if again > 4 else 0) + (3 if opening(text) in [opening(b) for b in before[-3:]] else 0)
                         + 3 * miscounts(text, now) + 2 * len(forgot(s, text)) + (4 if out["cut"] else 0) + habits(text, before, now) + 2 * echo(text, before, s.get("names") or ()) + (limp(text) if loud else choppy(text) if s["kind"] == "chat" and not (real or song or taped) else 0) + (0.7 if not hurry else 0.4) * max(0, len(text.split()) - size[1] - 2) + 3 * mixed_up(text, now) + stiff(text, now, self.vocabulary) + (3 if s.get("thanks") and not THANKS.search(text) else 0)
                         + (5 if hollow(text) else 0) + (worn(text, before, now, self.usual) if s["kind"] in ("quiet", "join", "chat") else 0) + (4 if s["kind"] == "quiet" and re.search(r"\bmods?\b|\bban", text, re.I) else 0) + (6 if untimely(text, s.get("stands")) else 0) + (2 * max(0, copied(once(text), [once(s["you"])]) - 1) + (4 if len(text.split()) < 9 else 0) if s.get("you") else 0) + (4 if other and other.lower() not in text.lower() else 0) + 9 * len(CURSES.findall(text)) + 4 * stock(scene, text) + self.beside(s, text) + (self.style.dry(s["kind"], text, before) if s["kind"] != "chat" and not used(text) else 0) + overdone(s["kind"], text, before) + ungrateful(s["kind"], text) + 2.5 * piled(text, s.get("names") or ())
                         + (1.5 * max(0, copied(once(text), [once(scene)]) - 2) + (1.5 if len(text.split()) < 12 and not hurry else 0) if alone else 0))  # read out like a report, or over after the first shout
                if real:
                    wrong += 2.5 * len(gags(text) & {g for j in self.jokes[-12:] for g in gags(j["said"])}) + 2 * max(0, copied(once(text), [once(j["said"]) for j in self.jokes] + [once(c[2]) for c in CAUGHT]) - 3)
                if best is None or wrong < best[0]:
                    best = wrong, {**out, "text": text, "copied": old, "again": again, "now": scene, "sense": round(sense, 1), **({"idea": ideas[slot]} if real else {})}
            if best and best[0] < 3.5:
                break
        # A line that nobody understands is worse than a short silence.
        if not best or best[1]["again"] >= 7 or CURSES.search(best[1]["text"]) or best[1]["sense"] < NONSENSE:
            hello = [("", mood, said.format(who=" and ".join(s["names"]))) for mood, said in WELCOMES] if s["kind"] == "join" else [("", "hype", (" and ".join(s["names"]) + ", t" if s["names"] else "T") + "hank you for the follow!")] if s["kind"] == "follow" else []
            fresh_one = [c for c in hello if not any(copied(once(c[2]), [once(b)]) > 4 for b in before)] or [c for c in CAUGHT if real and not any(c[2] == j["said"] for j in self.jokes)] or [(q, mood, said.format(who=s.get("user", "dude"))) for q, mood, said in sorted(TAPED, key=lambda t: TAPE.search(t[0])[0].lower() not in s["message"].lower()) if taped and not any(copied(once(said.format(who=s.get("user", "dude"))), [once(b)]) > 5 for b in before)] or [c for c in PLAIN_NO if song and not any(once(c[2]) == once(b) for b in before)]
            if not fresh_one:
                return None
            _, mood, text = fresh_one[0 if taped else int(self.dice.integers(len(fresh_one)))]  # "a loop?" is no answer to "this is an old video"
            if real:
                self.joked("", text)  # an answer they can laugh about, instead of silence
            return {"mood": mood, "speed": "normal", "text": text, "cut": False, "copied": 0, "again": 0, "now": scene, "sense": CLEAR}
        if missing := forgot(s, best[1]["text"]):  # whoever sent something always hears their name, even when Luro forgot it
            best[1]["text"] = hail(best[1]["text"], missing, s["kind"] == "chat")
        if not hurry and not (alone and len(best[1]["text"].split()) > SHOUT - 3):
            best[1]["text"] = self.style.twice_over(s["kind"], best[1]["text"], before, self.dice, s.get("names") or ())
        if s["kind"] == "quiet" and not hurry:  # in chat it writes its own by now, where somebody would really think
            best[1]["text"] = self.style.loose(best[1]["text"], before, self.dice)
        if real:
            self.joked(best[1]["idea"], best[1]["text"])
        return {**best[1], "closed": bool(politics or real or song or taped)}  # nobody goes back to that later

    def joked(self, idea, said):
        """Kept for the next streams, too."""
        self.jokes = [*self.jokes, {"idea": idea, "said": said}][-60:]
        try:
            self.joke_file.write_text(json.dumps(self.jokes, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def outburst(self, s, recent=()):  # SCREAMS are the owner's own words
        """Shouts that need no thought: a short one at everybody when so much happens that nobody could say what, and a scream for whoever sent a huge gift."""
        huge, mine = s["form"] == "huge", [a for a in self.own if a["kind"] == s["kind"]]
        most, who, others = (SCREAM if huge else BURST), s.get("names") or [], [called(u) for u in s.get("users", ())]
        told = lambda user, message: situation("gift", user, f"just sent you {message.rstrip('.')}!") if huge else situation("bad moment", "", message.rstrip(".") + ". It is way too much")
        scene = told(s.get("user", ""), s["message"])
        now = scene + (f"\n[You go crazy. Two to four short screams, {most} words or less, with their name in it once. {s['way'][0]} Say nothing about the game.]" if huge else
                       f"\n[One or two short shouts at the whole chat, {most} words or less. {s['way'][0]} Say no names, and not what happened.]")
        near = [(told(called(a["user"]) if a["user"] else "", a["message"]), a["mood"], a["said"]) for a in (mine[int(i)] for i in self.dice.permutation(len(mine))[:7])]
        before, best, own_ones = [r["text"] for r in recent], None, [once(a["said"]) for a in mine]
        for _ in (0, 1):
            for out in self.both.map(lambda slot: self.go_on((), now, near, s["moods"], ("fast",), most, slot, WARMTH), (0, 1)):
                text = ended(out["text"]) if out else ""
                if not text or out["cut"] or not allowed(text) or CURSES.search(text) or CLAIMS.search(text) or MACHINE.search(text):
                    continue
                n, low = len(text.split()), text.lower()
                wrong = (2 * max(0, n - most) + 3 * sum(w.lower() in low for w in others) + 2 * sum(abs(low.count(w.lower()) - 1) for w in who) + (3 if CLEVER.search(text) else 0) + (1.5 if once(text) in own_ones else 0)
                         + 1.5 * max([0, *(copied(once(text), [once(b)]) - (4 if huge else 2) for b in self.bursts[-6:])]) + 0.5 * max([0, *(copied(once(text), [once(b)]) - 3 for b in before)]) + (3 if huge and n < 6 else 0) + (1.5 if huge and not re.search(r"[A-Z]{3}", text) else 0))
                if best is None or wrong < best[0]:
                    best = wrong, {**out, "text": text, "copied": 0, "again": 0, "now": scene, "sense": 5.0}
            if best and best[0] < 2.5:
                break
        if not best or best[0] > 6:
            if not huge:
                return None
            left = [t for t in SCREAMS if f"{who[0].upper()}! {t}" not in self.bursts[-3:]] or SCREAMS  # nobody sends that much and hears nothing
            best = 0, {"mood": "shocked", "speed": "fast", "text": left[int(self.dice.integers(len(left)))], "cut": False, "copied": 0, "again": 0, "now": scene, "sense": 5.0}
        if who and who[0].lower() not in best[1]["text"].lower():  # whoever sends that much hears their name
            best[1]["text"] = f"{who[0].upper()}! {best[1]['text']}"
        self.bursts.append(best[1]["text"])
        return best[1]

    @staticmethod
    def beside(s, text):
        """How far a reaction misses what happened: it names neither the event nor what it does, says thanks for something bad, or shrugs it off."""
        said, bad = re.findall(r"[a-z]+", text.lower()), s.get("form") in ("hurt", "crowd", "lost")
        # The owner shouts at whoever did it and seldom says what it was. Everybody sees that on the screen.
        off = (1 if s.get("form") in ("hurt", "help", "crowd") else 3) if s.get("topic") and not any(w.startswith(t) for w in said for t in s["topic"]) else 0
        if s.get("quiet") and s.get("topic") and len(said) < 8:  # asks its question and stops
            off += 3
        if s.get("form") in ("hurt", "help", "crowd", "lost", "won", "close"):
            off += 3 * len(CLEVER.findall(text))
        if bad and not s.get("thanks") and THANKS.search(text):
            off += 3
        if s.get("form") in ("hurt", "help", "crowd") and re.search(r"\banother\b|\bagain\b", text, re.I) and not re.search(r"\bagain\b|\btime already\b|\ball the time\b|\bone more\b|\banother\b", s["message"]):
            off += 2.5  # "another tornado", and it was the first one
        return off + (3 if bad and SHRUG.search(text) and "nothing" not in (s.get("way") or [""])[0] else 0)

    def prepare(self, game):
        """Lets the language model read once what is in front of every line. It keeps its place only 256 tokens before the end of a request, and
        the end is different for every line. So without this it read all 3000 tokens again each time, which took longer than the writing."""
        self.game = game or self.game
        if self.ready_for != self.game:
            self.ready_for = self.game
            list(self.both.map(lambda slot: self.go_on((), "Mia says: hi", (), ("chill",), ("fast",), 1, slot), (0, 1)))

    def go_on(self, recent, now, near, moods, speeds, most, slot=0, warmth=WARMTH):
        """One line from Luro as {mood, speed, text, cut}, or None."""
        messages = [{"role": "system", "content": LIVE + setting(self.game)}]
        for scene, mood, text in [*self.examples(), *near]:
            messages += [{"role": "user", "content": scene}, {"role": "assistant", "content": f"({mood}, fast) {text}"}]
        for r in recent:
            messages += [{"role": "user", "content": r["now"]}, {"role": "assistant", "content": f"({r['mood']}, {r['speed']}) {r['text']}"}]
        body = {"messages": messages + [{"role": "user", "content": now}], "temperature": warmth, "top_p": 0.95, "min_p": 0.06, "cache_prompt": True, "id_slot": slot,
                "max_tokens": 20 + round(1.6 * most), "repeat_penalty": 1.0,
                # After so many sentences the line is over. It then ends by itself, where a limit on the words would cut it off in the middle.
                "grammar": 'root ::= "(" (%s) ", " (%s) ") " part (" " part){0,%d}\npart ::= [^\\n()\\[\\].!? ] [^\\n()\\[\\].!?]+ ("..." | "?!" | "." | "!" | "?")' % (*(" | ".join(f'"{x}"' for x in some) for some in (moods, speeds)), max(1, round(most / 5))),
                "chat_template_kwargs": {"enable_thinking": False}, "thinking_budget_tokens": 0, "reasoning_budget": 0}
        request = urllib.request.Request(self.address + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            choice = json.load(reply)["choices"][0]
        m = re.match(r"\((\w+), (\w+)\) (.+)", choice["message"]["content"].strip(), re.S)
        if not m:
            return None
        text, cut = re.sub(r"\s+", " ", m[3].replace("*", "")).strip(), choice["finish_reason"] == "length"
        text = not_forever(without_laughs(text))
        if not text:
            return None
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
