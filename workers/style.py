"""How the owner talks, counted from their own answers: the slang they use, how they start, and slang they never use."""
import re
from collections import Counter

import numpy as np

SLANG = set("""bro bruh bruv dude man homie fam chat yo ayo yooo nah nope yup yep yeah gonna wanna gotta ain't y'all lowkey highkey deadass fire lit goat goated cracked cooked
cooking washed trash garbage cap bet sus mid based cringe salty clutch clutched rekt noob bot sweaty tryhard sheesh slay vibe vibes vibing dope sick insane crazy wild wack whack legit literally
frfr goofy ahh rizz sigma gyat bussin drip flex flexing hype hyped pog poggers kekw lmao lol dawg dog king queen legend bestie sis babe folks buddy pal mate lads boys guys heck damn dang crap hell freaking
frickin fricking w's l's snap gosh jeez whoa woah oof yikes yeet""".split())


ALWAYS = set("bro chat yo yeah gonna guys nah yep man".split())  # said all the time without anybody noticing
PLAIN = set("""about after again anything because been before being chat could does doing down even every from game going happens have here into just keep kept like more most much near nobody nothing
only other over really right same some stop stopped still than that their them then there these they thing things think this those through time tried want were what when where which while will with without
your yours you're level sent gift gifts helped until away back""".split())


# Things streamers say, for finding out which of them are the owner's and how often. The first ones are only a way to call somebody.
CALLS = {w: rf"\b{w}\b" for w in ("bro", "dude", "man", "yo", "guys", "chat", "everyone", "y'all", "buddy", "boys", "my friend", "my guy")}
SAYINGS = {**{w: rf"\b{w}\b" for w in ("oh my gosh", "oh my god", "what the heck", "what the hell", "you know what", "matter of fact", "let's go", "come on", "hold on", "honestly", "seriously", "literally", "trust me", "i swear",
                                       "for real", "no cap", "you feel me", "whatever", "that's tough", "pretty much", "at the end of the day", "not gonna lie", "to be fair", "by the way", "alright", "it's over", "i give up",
                                       "clip that", "take it back", "no shot", "say less", "facts", "my bad", "good lord", "holy", "here we go", "we're good", "i can't", "i love that", "no worries", "that's why")},
           "there's no way": r"\b(there's|there is) no way\b", "are we serious": r"\bare we (dead )?serious\b", "are you serious": r"\bare you (dead )?serious\b", "are you kidding me": r"\bare you kidding\b", "i'm kidding": r"\b(i'm|just) kidding\b",
           "that's crazy": r"\b(that's|that is|you're|are|is) (actually )?crazy\b", "that's wild": r"\b(that's|that is) (actually )?wild\b", "that's insane": r"\b(that's|that is) (actually )?insane\b", "that's awesome": r"\bawesome\b", "that's amazing": r"\bamazing\b",
           "i'm the goat": r"\bi('m| am) (just )?the goat\b", "you are the goat": r"\b(you|they)(('| a)?re) the goat\b", "i'm the king": r"\bi('m| am) the king\b", "spam w's": r"\bspam w's\b", "mods, ban this guy": r"\bmod'?s?\b.{0,12}\bban", "get out of here": r"\bget out\b",
           "it was all you guys": r"\bit was (all )?you guys\b", "i told you": r"\bi told (you|y'all)\b", "you guys are crazy": r"\byou guys are crazy\b"}


SHOUT = re.compile(r"(no|yes|yo|stop|wait|come on|oh no|go|look at that|get out)\b[^,]*$", re.I)


UM = re.compile(r"\b(?:um|uh)\b", re.I)
TRAILS = re.compile(r"\bso,? yeah\W*$", re.I)
STAYS = re.compile(r"I\b|I'|[A-Z][a-z]+[A-Z]|[A-Z]{2}|(?!The|A|An|You|We|He|She|It|That|This|There|They|What|Who|Why|How|But|And|So|No|Nah|Yeah|My|If|When|Now|Just|Let|Do|Did|Is|Are|Everyone)[A-Z][a-z]+\b")  # keeps its capital after an "um"


def said_in(text, some):
    """Which of these expressions are in a text."""
    plain = text.lower().replace("\u2019", "'").replace(",", "")
    return {k for k, find in some.items() if re.search(find, plain)}


def words(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower().replace("\u2019", "'"))


def habits(texts):
    """Numbers for how somebody talks: words in a line and in a sentence, and the share of lines that repeat, ask, shout or thank."""
    n = max(1, len(texts))
    lines = [words(t) for t in texts]
    parts = [words(p) for t in texts for p in re.split(r"[.!?]+", t) if words(p)]
    middle = lambda some: sorted(some)[len(some) // 2] if some else 0
    return {"words": middle([len(w) for w in lines]), "sentence": middle([len(p) for p in parts]), "sentences": round(len(parts) / n, 1), "repeats": round(sum(repeats(w) for w in lines) / n, 2),
            "asks": round(sum("?" in t for t in texts) / n, 2), "shouts": round(sum("!" in t for t in texts) / n, 2), "different": round(len({w for ws in lines for w in ws}) / max(1, sum(map(len, lines))), 2)}


STANCE = re.compile(r"(?:it's|it is|that's|i'm|i am|i don't|i do|i never|i can't|you're|you are|they're|nope|nah|no|yes|yeah|both|never|always|not|there's no)\b", re.I)  # says where they stand


def once(text):
    """Without words that are said again and again: "bro, bro, bro, stop" is "bro stop". For comparing what lines say."""
    ws = words(text)
    return " ".join(w for i, w in enumerate(ws) if i == 0 or w != ws[i - 1])


def punch(text, most=18):
    """The first seconds of an answer, up to a place where it could have ended: the reflex, before the owner goes on talking."""
    parts, out = re.split(r"(?<=[.!?])\s+", text.strip()), []
    for p in parts:
        if out and len(" ".join([*out, p]).split()) > most:
            break
        out.append(p)
    ws = " ".join(out).split()
    if len(ws) > most:  # one endless sentence ends at its last comma
        end = max((i for i, w in enumerate(ws[:most]) if w.endswith(",")), default=most - 1)
        ws = [*ws[:end], ws[end].rstrip(",") + "."]
    return " ".join(ws)


def flat(text):
    """An event that is only talked about: nothing said twice, nobody called, no shout."""
    return not (repeats(words(text)) or "!" in text or re.search(r"\b(chat|guys|mods?|everyone|everybody|y'all)\b", text, re.I))


def repeats(ws):
    """Says a word or a short phrase twice in a row, like "bro, bro" or "take it back, take it back"."""
    return any(ws[i:i + k] == ws[i + k:i + 2 * k] for k in (1, 2, 3, 4) for i in range(len(ws) - 2 * k + 1))


class Style:
    def __init__(self, answers, clean=()):
        """`clean` are answers that are easy to follow. They are the first choice for showing how something is said."""
        said = [words(a["said"]) for a in answers]
        self.known = {w for ws in said for w in ws}
        used = Counter(w for ws in said for w in set(ws) if w in SLANG)
        self.often = [w for w, n in used.most_common(14) if n >= max(2, len(said) * 0.02)]
        starts = Counter(" ".join(ws[:2]) for ws in said if len(ws) > 3)
        self.starts = [s for s, n in starts.most_common(8) if n >= 2]
        loud = [a["said"] for a in answers if a.get("kind") in ("bad moment", "good moment", "gift")]
        self.habits = habits(loud or [a["said"] for a in answers])
        # How often the owner says what, when something goes wrong, when something goes right, and in answers to chat.
        self.rates, self.share, self.twice, self.uses = {}, {}, {}, {}
        for kind, of in (("bad moment", ("bad moment",)), ("good moment", ("good moment", "gift")), ("chat", ("chat", "quiet"))):
            some = [a["said"] for a in answers if a.get("kind") in of]
            count = Counter(k for t in some for k in said_in(t, {**CALLS, **SAYINGS}))
            self.rates[kind] = {k: n / len(some) for k, n in count.items() if n > 1}
            self.share[kind] = sum(bool(said_in(t, SAYINGS)) for t in some) / max(1, len(some))
            self.twice[kind] = sum(repeats(words(t)) for t in some) / max(1, len(some))
        for x in (self.rates, self.share, self.twice):
            x["quiet"] = x["chat"]
        self.sayings = set().union(*self.rates.values()) - set(CALLS)
        # Whole sentences that show how the owner uses each saying, and whether it usually comes first.
        for a in [*clean, *answers]:
            t, private = a["said"], a.get("about") == "just-talking"  # a story for a friend: only the saying counts, the sentence stays here
            for i, part in enumerate(p for p in re.split(r"(?<=[.!?])\s+", t) if p):
                for k in said_in(part, SAYINGS) & self.sayings:
                    at = re.search(SAYINGS[k], part.lower().replace("\u2019", "'").replace(",", ""))
                    self.uses.setdefault(k, []).append((i == 0 and at.start() < 14, "" if private else part.strip()))
        # How often they hesitate and trail off while they just talk. In the game they do not, so only calm lines get it.
        easy = [a["said"] for a in answers if a.get("kind") in ("chat", "quiet")]
        self.ums = sum(len(UM.findall(t)) for t in easy) / max(1, sum(len(t.split()) for t in easy))
        self.yeahs = sum(bool(TRAILS.search(t)) for t in easy) / max(1, len(easy))
        thick = sorted(self.slang(ws) for ws in said if len(ws) > 6)
        self.thick = thick[int(len(thick) * 0.9)] if thick else 0.2  # nine out of ten answers have less slang than this

    def flavour(self, kind, before, dice, alone=False):
        """What the owner might say this time, as a hint: one of their sayings the way they use it, or how they call people.
        Each as often as they really do it, and nothing that was just said. When somebody did it `alone`, not everybody gets the blame."""
        lately = [said_in(t, {**CALLS, **SAYINGS}) for t in before[-4:]]

        def one(some, back):
            used = set().union(*lately[-back:]) if lately else set()
            left = {k: r for k, r in self.rates.get(kind, {}).items() if k in some and k not in used and not (alone and "you guys" in k)}
            p = np.array([*left.values()])
            return [*left][dice.choice(len(p), p=p / p.sum())] if left else None

        out = []
        if dice.random() < self.share.get(kind, 0) and (k := one(SAYINGS, 4)):
            all = self.uses.get(k, ())
            uses = [(first, t) for first, t in all if 3 <= len(t.split()) <= 14][:4]
            of = uses or all
            first = of and sum(f for f, _ in of) > len(of) / 2
            out.append((f'Start with "{k}"' if first else f'After you said what happened, say "{k}"' if kind != "chat" else f'Say "{k}" in it') + (f', like you did here: "{uses[dice.integers(len(uses))][1]}"' if uses else ""))
        if (not out or dice.random() < 0.3) and (k := one(CALLS, 1)):
            out.append(f'Say "{k}" once')
        return ". ".join(out)

    def twice_over(self, kind, text, before, dice, names=()):
        """Says a short shout twice, like "Are we serious? Are we serious?", if the owner does that and as often as they do. Asked for it, Luro wrote "I'm gonna say it twice"."""
        parts = re.split(r"(?<=[.!?])\s+", text)
        if repeats(words(text)) or any(repeats(words(b)) for b in before[-6:]) or dice.random() > self.twice.get(kind, 0):
            return text
        for i, p in enumerate(parts):
            shout = p[-1:] in "!?" and len(p.split()) < 5 and (said_in(p, SAYINGS) & self.sayings or SHOUT.match(p))
            # In chat the owner says what they mean twice: "Never. Never." or "That's a bad idea. That's a bad idea."
            meant = kind == "chat" and i > 0 and p[-1:] in ".!" and p[-3:] != "..." and 2 <= len(p.split()) < 5 and STANCE.match(p)
            if (shout or meant) and not any(n in p for n in names):
                return " ".join([*parts[:i], p, p, *parts[i + 1:]])
        return text

    def loose(self, text, before, dice):
        """An "um" and a "so, yeah" where the owner has them, as often as the owner does. Luro never writes one, and talk without any sounds read out."""
        if UM.search(text) or (before and UM.search(before[-1])):
            return text
        if dice.random() < self.ums * len(text.split()):
            # Mostly after a comma, sometimes at the start of a sentence. Never in the first two words or the last three, and not between a word and its copy.
            spots = [(m.end(), 2 if m[0][0] == "," else 1) for m in re.finditer(r"(?:,|[.!?]) (?=[A-Za-z])", text) if len(text[:m.end()].split()) >= 2 and len(text[m.end():].split()) >= 3
                     and text[:m.start()].split()[-1].lower() != text[m.end():].split()[0].strip(",.!?").lower()]
            if spots:
                at = spots[dice.choice(len(spots), p=np.array([w for _, w in spots]) / sum(w for _, w in spots))][0]
                rest = text[at:]
                if text[at - 2] != ",":
                    rest = rest if STAYS.match(rest) else rest[0].lower() + rest[1:]
                return text[:at] + ("um, " if text[at - 2] == "," else "Um, ") + rest
        if text[-1:] == "." and len(text.split()) > 7 and not TRAILS.search(text) and dice.random() < self.yeahs:
            return text + " So, yeah."
        return text

    def dry(self, kind, text, before):
        """How little a line sounds like the owner: none of their expressions in it, or the same saying as a moment ago."""
        if not self.sayings:
            return 0
        now = said_in(text, {**CALLS, **SAYINGS})
        lately = set().union(*(said_in(t, SAYINGS) for t in before[-4:]))
        few = (2 if "moment" in kind else 0.8) * self.share.get(kind, 0)  # the owner hardly ever reacts to the game without one of them, but often answers a comment plainly
        return (0 if now & set(self.rates.get(kind, {})) else few) + 1.5 * len(now & lately) + 1.5 * len(now & set(SAYINGS) - self.sayings) + 1.2 * max(0, len(now) - 3)

    @staticmethod
    def slang(ws):
        return sum(w in SLANG or w in ("oh", "gosh") for w in ws) / max(1, len(ws))

    def stacked(self, text):
        """How much more slang than the owner uses. They almost never say two different slang words in a row, like "yo bro" or "gosh, chat"."""
        ws = words(text)
        pairs = sum(a in SLANG and b in SLANG and a != b for a, b in zip(ws, ws[1:]))
        return 2 * max(0, pairs - 1) + (12 * max(0, self.slang(ws) - self.thick) if len(ws) > 6 else 0)

    def size(self, short=False, busy=False):
        """How long the line should be, from how the owner talks: (what Luro is told, the fewest words, the most words)."""
        h = self.habits
        if short or not h["words"]:
            return ("Four to nine words, shouted." if short else "Two or three short sentences."), 2, 12 if short else 45
        whole = max(9, round(h["words"] * (0.55 if busy else 0.9)))
        plan = "React, then one jab or question for them." if busy else "One thought that keeps going: you react, you say what it does to you, then a question or a jab for them."
        twice = " When something shocks you, you may say it twice." if h["repeats"] > 0.25 else ""
        return f"About {whole} words in quick sentences that follow from each other, like talking without stopping. {plan}{twice}", round(whole * 0.5), round(whole * 1.6)

    @staticmethod
    def chopped(text):
        """How much a line is a pile of slang and scraps instead of talking: "Yep, yep, bro, man, yo, chat, gonna be good"."""
        ws = words(text)
        parts = [words(p) for p in re.split(r"[.!?]+", text) if words(p)]
        filler = sum(w in SLANG or w in ("oh", "gosh") for w in ws) / max(1, len(ws))
        scraps = sum(len(p) < 3 for p in parts) / max(1, len(parts))
        return (3 if len(ws) > 6 and filler > 0.4 else 0) + (2 if len(parts) > 2 and scraps > 0.5 else 0)

    @staticmethod
    def alike(text, before):
        """How much a line is put together like the last ones: the same way in, or the same pairs of words, like "because, well"."""
        ws = words(text)
        pairs = lambda some: set(zip(some, some[1:]))
        old = [words(b) for b in before[-6:]]
        same = len(pairs(ws) & set().union(*map(pairs, old))) if old else 0
        return max(0, same - 1) * 0.7 + (2 if ws and any(b and b[0] == ws[0] for b in old[-3:]) else 0)

    def far(self, text, size, short=False, loud=False):
        """How far the shape of a line is from what it should be: too short, too long, too stiff or too chopped."""
        least, most = size
        now, out = habits([text]), 0
        out += max(0, least - now["words"]) / 2 + max(0, now["words"] - most)
        if loud:  # "No! No! No! Chat!" is how the owner reacts. Only a line that is nothing but shouts says too little
            return out + (2 if len(set(words(text))) < 4 and least > 3 else 0)
        if not short and self.habits["words"]:
            out += max(0, now["sentence"] - self.habits["sentence"] - 5) + self.chopped(text) + self.stacked(text)
        return out

    @staticmethod
    def worn(text, before):
        """Strong words that came up in the last lines already. "Crazy" is only crazy once."""
        lately = {w for line in before[-4:] for w in words(line) if w in SLANG - ALWAYS}
        return sorted(lately & set(words(text)))

    @staticmethod
    def vague(text, message):
        """True if nothing in the line belongs to what happened, so it could be about anything."""
        about = {w.rstrip("s")[:6] for w in words(message) if len(w) > 3 and w not in PLAIN}
        return bool(about) and not about & {w.rstrip("s")[:6] for w in words(text)}

    def foreign(self, text):
        """Slang in a text that the owner never says."""
        return sorted({w for w in words(text) if w in SLANG and w not in self.known})
