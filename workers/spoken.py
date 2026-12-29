"""Spells text the way it is said: "32GB" becomes "thirty two gigs", "10,000" becomes "ten thousand".

The written-out answers, the training clips and the live voice all go through here, so the voice always sees the same
spelling for the same sound. It never removes what was said: repeats, fillers and cut-off words stay.
"""
import re

SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
         "eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
UNITS = {"gb": "gigs", "tb": "terabytes", "mb": "megabytes", "fps": "frames per second", "hz": "hertz", "ghz": "gigahertz",
         "k": "thousand", "m": "million", "x": "x", "am": "a.m.", "pm": "p.m.", "km": "kilometers", "kg": "kilos", "lbs": "pounds",
         "ms": "milliseconds", "min": "minutes", "mins": "minutes", "sec": "seconds", "secs": "seconds", "hr": "hour", "hrs": "hours"}
FIXED = {"911": "nine one one", "24/7": "twenty four seven", "50/50": "fifty fifty"}
# Said as letters. Any other word in capitals is only loud, and is written small.
LETTERS = set("PC TV AI GG XP HP DM OP CEO FBI USA UK NPC RPG FPS GPU CPU RTX OBS VIP AFK RNG PVP DLC DIY ID LOL OMG ASMR DJ BBQ ATM".split())
WORDS = {"ok": "okay", "o.k.": "okay", "k.o.": "K.O.", "w/": "with", "vs": "versus", "vs.": "versus", "goaded": "goated", "ws": "W's",
         "ls": "L's", "fs": "F's", "idk": "I don't know", "tbh": "to be honest", "ngl": "not gonna lie", "fr": "for real", "rn": "right now"}


def number(n):
    if n < 20:
        return SMALL[n]
    if n < 100:
        return TENS[n // 10] + (f" {SMALL[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{SMALL[n // 100]} hundred" + (f" {number(n % 100)}" if n % 100 else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            return f"{number(n // size)} {name}" + (f" {number(n % size)}" if n % size else "")


def digits(text):
    """A number as people say it. Four digits without a comma go in pairs, like a year or a graphics card."""
    if "," in text:
        return digits_plain(text.replace(",", ""))
    if len(text) == 4 and text.isdigit() and text[0] != "0" and text[1:] != "000" and not text.startswith("200"):
        first, last = number(int(text[:2])), int(text[2:])
        return f"{first} hundred" if last == 0 else f"{first} oh {SMALL[last]}" if last < 10 else f"{first} {number(last)}"
    return digits_plain(text)


def digits_plain(text):
    whole, _, rest = text.partition(".")
    if len(whole) > 12 or (len(whole) > 1 and whole[0] == "0"):
        return " ".join(SMALL[int(d)] for d in whole)
    return number(int(whole or 0)) + (" point " + " ".join(SMALL[int(d)] for d in rest) if rest else "")


def ordinal(n):
    head, _, last = number(n).rpartition(" ")
    last = ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return f"{head} {last}".strip()


NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"


def spoken(text):
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", "...")
    text = re.sub(r"\s*[\u2013\u2014]\s*", ", ", text)
    for fixed, said in FIXED.items():
        text = re.sub(rf"(?<![\w/,.]){re.escape(fixed)}(?![\w/]|[,.]\d)", said, text)
    text = re.sub(rf"\$({NUMBER})(\s*(?:k|m|thousand|million|billion)\b)?", lambda m: f"{m[1]}{m[2] or ''} dollar{'' if m[1] == '1' and not m[2] else 's'}", text, flags=re.I)
    text = re.sub(rf"({NUMBER})\s*%", r"\1 percent", text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: ordinal(int(m[1])), text, flags=re.I)
    text = re.sub(r"\b(\d{1,2}):00\b", lambda m: f"{number(int(m[1]))} o'clock", text)
    text = re.sub(r"\b(\d{1,2}):(\d\d)\b", lambda m: f"{number(int(m[1]))} {'oh ' if m[2][0] == '0' else ''}{number(int(m[2]))}", text)
    text = re.sub(r"\b(\d+)\s*v\s*(\d+)\b", lambda m: f"{number(int(m[1]))} v {number(int(m[2]))}", text, flags=re.I)
    text = re.sub(rf"({NUMBER})\s?({'|'.join(sorted(UNITS, key=len, reverse=True))})\b", lambda m: f"{m[1]} {UNITS[m[2].lower()]}", text, flags=re.I)
    text = re.sub(rf"(?<=[A-Za-z])(?={NUMBER})|(?<=\d)(?=[A-Za-z])", " ", text)
    text = re.sub(NUMBER, lambda m: digits(m[0]), text)
    text = text.replace("&", " and ").replace("+", " plus ").replace("@", "").replace("#", "")
    text = re.sub(r"[^\w\s.,!?'\"\-:;/]|_", " ", text)  # emoji and the like have no sound

    def word(m):
        w = m[0]
        if w.isupper() and len(w) > 1 and w not in LETTERS and w.lower() not in WORDS:
            w = w.lower()
        said = WORDS.get(w.lower())
        return said[0].upper() + said[1:] if said and w[0].isupper() else said or w

    text = re.sub(r"[A-Za-z][A-Za-z']*(?:\.[A-Za-z]\.)?", word, text)
    text = re.sub(r"\ball right\b", lambda m: m[0].replace(" ", "").replace("llr", "lr"), text, flags=re.I)
    text = re.sub(r"([!?])[!?]+", r"\1", re.sub(r"\.{4,}", "...", text))
    text = re.sub(r"\s+([.,!?;:])", r"\1", re.sub(r"\s+", " ", text)).strip()
    return re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text)


GOES_ON = re.compile(r"(?<=[a-z'’])\. (So|But|And|Because|Cause|Then|Like|Which)\b(?=,? [A-Za-z])")


def in_one_breath(text):
    """"I save it. But I spend it, too." is one breath for a person. The voice stops at every full stop, and a row of stops was heard as a robot."""
    out, at = [], 0
    for m in GOES_ON.finditer(text):
        if len(re.split(r"[.!?] ", text[at:m.start()])[-1].split()) > 14:  # out of air by then
            continue
        out += [text[at:m.start()], ", ", m[1].lower()]
        at = m.end()
    return "".join([*out, text[at:]])
