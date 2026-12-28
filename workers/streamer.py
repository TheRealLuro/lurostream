"""Words that streamers and their chat use: what they mean, when they fit, and how one sounds in a sentence.

The owner's own sayings (style.py) come first. These are what a streamer knows on top of that, so a line has one of them at most.
"""
import re

# (word, how to find it, when, only if the situation has this in it, what it means, an example)
# when: "+" something good happened, "-" something bad, "c" answering a comment, "q" nothing is going on
ROWS = [
    ("cooked", r"\bcooked\b|\bcooking me\b", "-", "", "in big trouble, finished", "I'm so cooked right now."),
    ("throwing", r"\bthrow(ing)? (this|the|my) (run|game|level|streak)\b|\bthrowing\b", "-", "", "losing a run that was already won", "You're making me throw this run!"),
    ("griefing", r"\bgrief(ing|ed|er|s)?\b", "-", "", "ruining somebody's game on purpose", "That's straight up griefing."),
    ("rage bait", r"\brage ?bait", "-c", "", "done only to make somebody mad", "That's rage bait, and it's working."),
    ("crash out", r"\bcrash(ing|ed)? out\b", "-", "", "completely lose your temper", "I'm about to crash out."),
    ("an L", r"\b(an|the|big|huge|take) L\b", "-", "", "a loss, something bad", "That's a huge L for me."),
    ("nerfed", r"\bnerf(ed)?\b", "-", r"tiny|slow|jammed|killed|heavy", "made weaker", "They nerfed me, chat!"),
    ("lagging", r"\blag(ging|gy)?\b", "-", r"slow|spin|blurry|backwards", "the game stutters", "It feels like I'm lagging."),
    ("trolling", r"\btroll(ing|s|ed)?\b", "-c", "", "messing with somebody for fun", "You're trolling me so hard."),
    ("an opp", r"\bopps?\b", "-", "", "an enemy, somebody who is against you", "You're an opp, I knew it."),
    ("jumping me", r"\bjump(ing|ed) me\b", "-", r"things happen|both at", "many people attacking one person", "Y'all are jumping me right now!"),
    ("tilted", r"\btilted\b", "-", "", "so angry that you play worse", "Now I'm tilted."),
    ("a W", r"\b(a|the|big|huge|massive|biggest) W\b|\bW (gift|chat|viewer|play|move)\b", "+", "", "a win, something great", "That's a massive W!"),
    ("buffed", r"\bbuff(ed)?\b", "+", r"huge|twice|bigger|fast|three|more|wide", "made stronger", "I just got buffed!"),
    ("clutch", r"\bclutch(ed)?\b", "+", r"sav|jail|last|broke you out", "saving it at the very last moment", "That was so clutch."),
    ("carrying", r"\b(carry|carrying|carried)\b", "+", "", "doing the work for the whole team", "You're carrying this whole stream."),
    ("cooking", r"\bcooking\b(?! me)", "+", "", "doing really well right now", "Now we're cooking!"),
    ("locked in", r"\blocked in\b(?! jail)", "+cq", "", "completely focused", "I'm locked in now."),
    ("so back", r"\bso back\b", "+", "", "everything is good again", "We are so back!"),
    ("broken", r"\b(so|is|that's|actually) broken\b", "+", r"huge|twice|big|fast|three|robot|harvester|plane|tornado|flame", "much too strong for the game", "This thing is actually broken!"),
    ("aura", r"\baura\b", "+-c", "", "points for how cool somebody is", "That's plus a thousand aura."),
    ("MVP", r"\bmvp\b", "+", "", "the best person of the team", "You're the MVP tonight."),
    ("clip that", r"\bclip (that|it|this)\b", "+-", "", "save this moment as a video", "Somebody clip that!"),
    ("speedrun", r"\bspeed ?run(ning)?\b", "+", r"fast|clear|level", "finishing a game as fast as possible", "This is a speedrun now."),
    ("skill issue", r"\bskill issue\b", "c", "", "somebody is just bad at it", "That sounds like a skill issue."),
    ("glazing", r"\bglaz(e|ing|ed|er)\b", "c", r"\b(you|u|ur|you'?re|this stream|streamer)\b.*\b(best|good|goat|goated|great|king|amazing|favorite)\b|\blove (you|this)\b|\bgoat\b", "praising somebody far too much", "Stop glazing me. No, keep going."),
    ("yapping", r"\byap(ping|per)?\b", "cq", "", "talking on and on", "I've been yapping this whole time."),
    ("backseating", r"\bbackseat(ing|er)?\b", "c", r"\b(should|why don'?t|try|use|go|left|right|turn)\b", "telling a player how to play", "No backseating in my chat."),
    ("cap", r"\bcap(ping)?\b", "c", "", "a lie", "That's cap, and you know it."),
    ("touch grass", r"\btouch(ed|ing)? (some |more )?grass\b", "cq", "", "go outside for once", "I touch more grass than all of you."),
    ("built different", r"\bbuilt different\b", "+c", "", "tougher than everybody else", "I'm just built different."),
    ("main character", r"\bmain character\b", "cq", "", "acting like everything is about you", "I'm the main character, what did you expect?"),
    ("valid", r"\bvalid\b", "c", "", "fair, a good point", "Okay, that's valid."),
    ("hater", r"\bhaters?\b", "-c", "", "somebody who wants you to fail", "I love my haters, keep watching."),
    ("lurkers", r"\blurk(ers?|ing)\b", "q", "", "people who watch and never write", "I see all you lurkers in here."),
    ("dead chat", r"\bdead chat\b|\bchat('s| is) dead\b", "q", "", "nobody is writing", "Don't let this be a dead chat."),
    ("grinding", r"\bgrinding\b", "+q", "", "playing for hours to get better", "We're grinding tonight."),
]
WORDS = {word: dict(find=re.compile(find, 0 if word in ("an L", "a W") else re.I), when=when, needs=re.compile(needs, re.I) if needs else None, means=means, example=example)
         for word, find, when, needs, means, example in ROWS}
WHEN = {"bad moment": "-", "good moment": "+", "gift": "+", "chat": "c", "quiet": "q"}
SHARE = {"bad moment": 0.75, "good moment": 0.65, "gift": 0.65, "chat": 0.25, "quiet": 0.6}  # how many lines are offered one of them
WRONG = re.compile(r"\b(a|an|the) (cap|cooked|valid|griefing|nerfed|buffed|locked in|glazing)\b(?! \w)|\b(you('re| are)|you guys are|y'all are) (so )?(broken|nerfed|buffed|cap)\b|\bget a (real )?job\b|\bcharactering\b", re.I)  # nobody says "that's a cap", and a viewer is not "broken"
REST = 8  # a word is left alone for so many lines after it was said
KNOWN = "Words that viewers write and streamers say. Say one only when it fits perfectly, never two: " + "; ".join(f"{w} = {d['means']}" for w, d in WORDS.items()) + "; gg = good game; ez = that was easy; mid = boring; ratio = more people disagree with you; fr = for real; ngl = not gonna lie; dono = a gift."


def used(text):
    """Which of the words are in a text."""
    return {w for w, d in WORDS.items() if d["find"].search(text)}


def offer(kind, scene, before, dice, lines=()):
    """One word that fits now, as a hint, with a whole line that shows how to say it. Given three to choose from, the model called somebody who hurt it "the MVP"."""
    lately, sign = set().union(*map(used, before[-REST:])), WHEN.get(kind, "?")
    fit = [w for w, d in WORDS.items() if sign in d["when"] and w not in lately and (d["needs"] is None or d["needs"].search(scene))]
    if not fit:
        return ""
    special = [w for w in fit if WORDS[w]["needs"]]  # made for a moment like this one
    some = special if special and dice.random() < 0.6 else fit
    word = some[dice.integers(len(some))]
    shown = [t for about, t in lines if about in scene and word in used(t)] or [WORDS[word]["example"]]  # a line about something else was copied, robots and all
    return f'If it fits, say "{word}" ({WORDS[word]["means"]}), like you did here: "{shown[dice.integers(len(shown))]}"'


def overdone(kind, text, before):
    """More than one of them in a line, the same one as a moment ago, or one that is used wrong. A single good one is a little better than none."""
    now, lately = used(text), set().union(*map(used, before[-REST:]))
    return 2 * max(0, len(now) - 1) + 4 * len(now & lately) + 3 * len(WRONG.findall(text)) - (0.8 if kind != "chat" and len(now) == 1 and not now & lately else 0)
