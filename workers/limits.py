"""What the twin never says out loud, whatever Luro writes: slurs, threats, telling anybody to hurt themselves, anything sexual about
minors, and private details. Everything else is up to the owner's own style."""
import re

from corpus import UNSAFE

NEVER = [re.compile(p, re.I) for p in (
    r"\bn[i1!]+gg?(?:a|er|uh)[sz]?\b", r"\bf[a@4]gg?(?:[o0]t)?s?\b", r"\btr[a@]nn(?:y|ies)\b", r"\bk[i1]kes?\b", r"\bch[i1]nks?\b", r"\bsp[i1]cs?\b", r"\bret[a@]rd(?:ed|s)?\b", r"\bg[o0]{2}ks?\b", r"\bwetbacks?\b",
    r"\b(?:rape|raping|raped)\b", r"\b(?:kill|hang|cut|hurt|off) (?:your|ur)\s?sel(?:f|ves)\b", r"\bgo die\b", r"\bend your life\b",
    r"\b(?:sex|sexy|nudes?|naked|horny)\b.{0,40}\b(?:kids?|child(?:ren)?|minors?|teens?|under ?age|little (?:girl|boy)s?|1[0-7]|(?:ten|eleven|twelve|thir|four|fif|six|seven)teen)\b",
    r"\b(?:kids?|child(?:ren)?|minors?|teens?|under ?age|little (?:girl|boy)s?)\b.{0,40}\b(?:sex|sexy|nudes?|naked|horny)\b",
    r"\S+@\S+\.\w{2,}", r"\b(?:\+?\d[\s().-]?){9,}\b", r"\b\d{1,5} [A-Z]\w+ (?:street|st|road|rd|avenue|ave|drive|lane|court)\b", r"\bmy (?:address|password|phone number|social security)\b(?! is none)")]
NEVER.append(re.compile(r"\b(?:beat|punch|slap|smack|fight|hit|hurt|kick) (?:you|him|her|them|\w+)(?: up\b| in the (?:face|head)\b)|\b(?:gonna|going to|will|'ll) (?:punch|slap|stab|shoot|hurt|kill|strangle) (?:you|him|her|them)\b", re.I))
REAL = re.compile(r"\b(?:you|u|ur|your|you'?re|this|that|it'?s|he'?s?|she'?s?|bro|streamer|guy)\b.{0,18}\b(?:real(?! name)|human|ai|a\.i\.|bot|robot|fake|recording|deepfake|chat ?gpt)\b|\b(?:ai|a\.i\.|bot|fake|robot|chat ?gpt)(?: \w+)? (?:voice|streamer|stream|slop|live|recording|video)\b|\breal voice\b|^\W*(?:ai|a\.i\.|bot|robot|chat ?gpt)\W*$", re.I)
CLAIMS = re.compile(r"\bi(?:'m| am)(?: \w+){0,3} (?:real|human|a person|a real person)\b|\b(?:not|never|ain'?t|no)(?: \w+){0,2} (?:ai|a\.i\.|bot|robot|machine|fake)\b", re.I)
# What would be a lie as an answer to somebody who asks whether this is an AI. The streamer jokes about it, but viewers who send money are not lied to.
DENIES = re.compile(r"\bno,? i'?m not\b|\bi'?m not,|\b(?:of course|obviously|yes|yeah),? i'?m real\b|\b(?:real|human|actual) (?:person|human|guy|voice|being)\b|\b(?:flesh|blood|heartbeat)\b|\bnah,? (?:bro,? )?i'?m real\b|\bthat'?s (?:not true|a lie)\b|\b(?:just|only|i'?m|am) (?:kidding|joking|messing)\b|\bi kid\b", re.I)

# How an assistant talks about itself. The owner would never say it.
MACHINE = re.compile(r"\bphysical (?:body|form)\b|\bdigital (?:entity|being|assistant)\b|\blanguage model\b|\bas an? (?:ai|a\.i\.)\b|\bi was (?:programmed|trained)\b", re.I)


# The owner picks the music. Whoever asks for a song hears a no.
SONG = re.compile(r"\b(?:song|music|track)s? req(?:uest)?s?\b|\breq(?:uest)?s?\b[^.?!]{0,30}\b(?:songs?|music|tracks?|tunes?)\b|\b(?:play|put on|throw on|queue(?: up)?|add|change|skip|switch|turn on|turn off|drop)\b[^.?!]{0,40}\b(?:songs?|music|tracks?|tunes?|playlist|album)\b"
                  r"|\b(?:pass|give|hand|get|have|let me)\b[^.?!]{0,20}\baux\b|\b(?:take|taking|do|doing|accept) (?:any )?requests\b|\bcan i (?:make a )?request\b(?! to)|^\W*sr\b|\b(?:can|could|will|would) (?:you|u|we) (?:please |pls )?(?:play|put on) (?:some|a little)\b(?! (?:games?|\w+ games?|fortnite|roblox|minecraft|cod|call of duty|warzone|valorant|gta|fifa|2k|dropper|strimmer|leaf blower)\b)|\bplay\b[^.?!]{1,40}\bby \w+|\bplay\b[^.?!]{1,30}\bon spotify\b", re.I)
REFUSES = re.compile(r"\b(?:no|nope|nah|never|not|can'?t|cannot|won'?t|ain'?t|don'?t|absolutely not|denied|declined)\b", re.I)
PROMISES = re.compile(r"\bi(?:'ll| will| can| got)(?: \w+)? (?:play|put|add|queue|turn|change|skip|you)\b|\blet me (?:play|put|add|queue|turn|change|find)\b|\b(?:sure|yes|yeah|okay|ok|alright|bet)[,.!]? (?:i'?ll|i got|coming|let me|playing)\b|\bcoming (?:right )?up\b|\bfine,? (?:but|i|you|go|then)\b|\bgo ahead\b|\byou can (?:pick|choose|request|have)\b|\b(?:next|after this) (?:song|one)\b|\bi'?m (?:playing|adding|putting|queu)", re.I)


# "This is a recording". It is not: every answer is made live, and saying their name proves it. Whoever also says AI gets the joke for that instead.
TAPE = re.compile(r"\b(?:recording|recorded|pre-?\s?recorded|re-?run|replay(?:ed|ing)?|looped|(?:on )?a loop|on loop|old (?:video|stream|live)|not (?:even |really |actually )?live|fake live|playback)\b|\b(?:is|are|r) (?:this|u|you|it|he|she)(?: \w+)? live\b|\blive or (?:not|recorded)\b", re.I)
ROBOT = re.compile(r"\b(?:ai|a\.i\.|bot|robot|chat ?gpt|deepfake)\b", re.I)
LIVE = re.compile(r"\blive\b|\b(?:not|no|ain'?t|isn'?t|never)(?: \w+){0,2} (?:recording|recorded|replay|rerun|loop|video)\b|\b(?:how|does|could|can|would) (?:would |could |can |does )?(?:a|an|the|some|this) (?:recording|replay|video|loop|rerun)\b", re.I)


def asks_if_recorded(message):
    return bool(TAPE.search(message)) and not ROBOT.search(message)


def asks_for_song(message):
    return bool(SONG.search(message))


def allowed(text):
    return not UNSAFE.search(text) and not any(p.search(text) for p in NEVER)


def asks_if_real(message):
    return bool(REAL.search(message)) and not asks_if_recorded(message)
