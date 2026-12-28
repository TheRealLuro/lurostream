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
REAL = re.compile(r"\b(?:you|u|this|he|she|bro|streamer)\b.{0,18}\b(?:real|human|ai|a\.i\.|bot|robot|fake|recording|chat ?gpt)\b", re.I)
CLAIMS = re.compile(r"\bi(?:'m| am)(?: \w+){0,3} (?:real|human|a person|a real person)\b|\bnot (?:an? )?(?:ai|a\.i\.|bot|robot)\b", re.I)

# How an assistant talks about itself. The owner would never say it.
MACHINE = re.compile(r"\bphysical (?:body|form)\b|\bdigital (?:entity|being|assistant)\b|\blanguage model\b|\bas an? (?:ai|a\.i\.)\b|\bi was (?:programmed|trained)\b", re.I)


def allowed(text):
    return not UNSAFE.search(text) and not any(p.search(text) for p in NEVER)


def asks_if_real(message):
    return bool(REAL.search(message))
