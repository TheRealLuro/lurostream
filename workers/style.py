"""How the owner talks, counted from their own answers: the slang they use, how they start, and slang they never use."""
import re
from collections import Counter

SLANG = set("""bro bruh bruv dude man homie fam chat yo ayo yooo nah nope yup yep yeah gonna wanna gotta ain't y'all lowkey highkey deadass fire lit goat goated cracked cooked
cooking washed trash garbage cap bet sus mid based cringe salty clutch clutched rekt noob bot sweaty tryhard sheesh slay vibe vibes vibing dope sick insane crazy wild wack whack legit literally
frfr goofy ahh rizz sigma gyat bussin drip flex flexing hype hyped pog poggers kekw lmao lol dawg dog king queen legend bestie sis babe folks buddy pal mate lads boys guys heck damn dang crap hell freaking
frickin fricking w's l's snap gosh jeez whoa woah oof yikes yeet""".split())


ALWAYS = set("bro chat yo yeah gonna guys nah yep man".split())  # said all the time without anybody noticing
PLAIN = set("""about after again anything because been before being chat could does doing down even every from game going happens have here into just keep kept like more most much near nobody nothing
only other over really right same some stop stopped still than that their them then there these they thing things think this those through time tried want were what when where which while will with without
your yours you're level sent gift gifts helped until away back""".split())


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
    def __init__(self, answers):
        said = [words(a["said"]) for a in answers]
        self.known = {w for ws in said for w in ws}
        used = Counter(w for ws in said for w in set(ws) if w in SLANG)
        self.often = [w for w, n in used.most_common(14) if n >= max(2, len(said) * 0.02)]
        starts = Counter(" ".join(ws[:2]) for ws in said if len(ws) > 3)
        self.starts = [s for s, n in starts.most_common(8) if n >= 2]
        loud = [a["said"] for a in answers if a.get("kind") in ("bad moment", "good moment", "gift")]
        self.habits = habits(loud or [a["said"] for a in answers])
        thick = sorted(self.slang(ws) for ws in said if len(ws) > 6)
        self.thick = thick[int(len(thick) * 0.9)] if thick else 0.2  # nine out of ten answers have less slang than this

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
