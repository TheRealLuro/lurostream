"""What happens in the game, told the way Luro needs it to react: what it is, who did it, what to do with it, and which moods fit.

None of this is ever said out loud. Luro reads it, looks at how the owner talks, and makes up a new line every time.
"""
import re
import time
import unicodedata
from pathlib import Path

from limits import allowed
from spoken import number

GAMES = {"dropper": "falling down an endless pipe and steering through gaps", "strimmer": "cutting a huge lawn with a strimmer",
         "leaf-blower": "blowing autumn leaves into shredders"}
# What the owner's viewers see, in the words Luro reads. Without it he took a viewer for somebody who sits in the same room, and asked them what they were watching.
PLAYS = {"dropper": "Dropper. You fall down an endless pipe and steer through the gaps in the platforms, faster with every level. Touch a platform and the streak is over",
         "strimmer": "Strimmer. You cut the grass of a whole football pitch before the time runs out, level after level. Too slow, and the streak is over",
         "leaf-blower": "Leaf Blower. You blow autumn leaves into shredders before the time runs out, level after level. Too slow, and the streak is over"}


def setting(game):
    """Where the streamer is and who is listening. The same for every line of a stream."""
    return (f"\nYou are live on TikTok right now and play {PLAYS[game]}. Your viewers are at home on their phones and watch you play. They see your game and hear your voice. There is no camera, and you cannot see or hear them: "
            "all you get from them are their comments and their gifts, and every gift does something to your game. They do not play, you do. Some cheer for you, and some only wait for you to mess up and lose. So what they write is about you, your game or your stream, unless it clearly is about something else. Your viewers also write about each other: a name in a comment is another viewer, never you.") if game in PLAYS else ""


ABOUT_PLAY = re.compile(r"\b(?:levels?|streak|records?|best|high ?score|score|how far|how long|how many|percent)\b", re.I)  # who asks for a number gets it. With the numbers in every answer he recited them like a scoreboard


# Somebody asks the others for a gift that ends the run, or just hopes that it goes wrong. Luro thanked them for a reset that never came.
WISH = re.compile(r"\b(?:donate|gift|send|somebody|someone|any(?:one|body))\b.*\b(?:reset\w*|end\w*|stop\w*|kill\w*|ruin\w*|mess\w*|lose|loses|streak|him|run)\b|\b(?:someone|somebody|please|pls|just|or) (?:donate|gift|send)\b"
                  r"|\b(?:we|i|everybody|everyone|chat) (?:all )?(?:want|wants|wanna|hope|hopes|need|needs)\b.*\b(?:lose|die|fail|crash|mess up|choke|end)\b|^\W*(?:please |pls |just )*(?:mess up|lose|die|choke|crash|fail|end (?:the|his|your|that|this))\b", re.I)
WISHED = "They want to see you lose, and maybe hope that somebody sends a gift against you. Nobody has sent one, nothing has happened to you, and your run is still going. So there is nothing to thank for."
WISHES = ["Tell them that they have to do better than that.", "Laugh at them, because you are doing great.", "Ask them what you ever did to them.", "Say that you are not going anywhere.", "Act hurt for a second, and then tease them back.", "Tell them that you play even better when they talk like that."]


def standing(facts):
    """How the game stands, from the numbers that its page reports all the time, or None."""
    run, way = facts.get("levels") or {}, facts.get("progress") or {}
    if run:
        return {"level": run["level"], "streak": run["streak"], "best": run["best"], "goal": {"done": run["done"], "all": run["goal"], "left": run["seconds_left"]}}
    if "level" in facts and "streak" in facts and "obstacles_total" in way:
        return {"level": facts["level"], "streak": facts["streak"]["now"], "best": facts["streak"]["best"], "name": facts.get("level_name"), "goal": {"done": way["obstacles_passed"], "all": way["obstacles_total"], "left": None}}
    return None


HURT, HELP, LOST = ["shocked", "annoyed", "sarcastic", "laughing"], ["hype", "laughing", "shocked"], ["shocked", "annoyed"]
WON, TEASE, CALM = ["hype", "laughing"], ["laughing", "sarcastic", "hype"], ["chill", "laughing", "sarcastic", "hype"]
# How much each moment matters, and for how many seconds it is still worth a word.
HUGE = 1000  # coins. The streamer loses it, whatever the gift does in the game
WEIGHT = {"streak over": (100, 14), "record": (85, 9), "mess": (72, 5), "crash": (55, 6), "close": (45, 5), "gift": (40, 12), "survived": (30, 6),
          "chat": (25, 30), "level": (20, 5), "join": (22, 40), "follow": (34, 60), "quiet": (0, 8)}

# How a line is built: what to do, the fewest and the most words. The same way never comes twice within a few lines, because
# answers that are all built alike are what gives a robot away.
# A reaction takes three to five seconds. Whatever comes in meanwhile has to wait for its end, so long ones made gifts wait for 20 seconds.
FORMS = {
    "hurt": [("You cannot believe that they really did this to you, right now.", 9, 16),
             ("You ask the mods to ban them for it, as a joke.", 9, 16),
             ("You were doing so well, and then they had to do this.", 9, 16),
             ("You want them to take it back, and you beg a little.", 9, 16),
             ("It will not stop you, because nobody is better at this game than you.", 9, 16),
             ("You show chat what they just did to you.", 9, 16),
             ("You act like you give up, and then you go on anyway.", 9, 16),
             ("You promise that you remember this, and that you get them back in the game.", 9, 16)],
    "help": [("You thank them, and tell them what it changes for you.", 8, 15),
             ("You get the whole chat to celebrate them for it.", 8, 15),
             ("You scream for joy, and then you thank them.", 8, 15),
             ("Now nobody can stop you, and that is thanks to them.", 8, 15),
             ("You tell the haters in chat to look at what this person did.", 8, 15)],
    "lost": [("You cannot accept that it is over because of this.", 9, 16),
             ("You blame all of chat for it, and never yourself.", 9, 16),
             ("You want them banned for it, as a joke.", 9, 16),
             ("You were so close, and you tell them how close.", 9, 16),
             ("You swear that the next run goes further.", 9, 16)],
    "mess": [("Shout at all of chat to stop.", 2, 9), ("So much is going on that you cannot take it.", 2, 9), ("They are messing you up, all of them.", 2, 9), ("You cannot believe it.", 2, 9)],
    "huge": [("You lose your mind.", 6, 16), ("You cannot believe that somebody really sent that.", 6, 16), ("They are insane for sending that.", 6, 16), ("You scream first, and then you thank them.", 6, 16)],
    "won": [("This is why nobody is better than you.", 7, 14),
             ("You want somebody to clip that.", 7, 14),
             ("You act like it was easy.", 7, 14),
             ("You dare chat to try harder next time.", 7, 14),
             ("You laugh at everybody who thought this would stop you.", 7, 14)],
    "close": [("Shout at yourself to hurry.", 3, 10), ("Swear that you will still make it.", 3, 11), ("Beg the clock to slow down.", 3, 11)],
    "chat": [("One short answer, six words at most, and stop.", 1, 9), ("Disagree or say no, and give your reason.", 8, 28), ("Turn it around on them.", 6, 20), ("Say why it is like that for you.", 12, 34), ("Think out loud and change your mind halfway.", 12, 34),
             ("Make fun of them for asking, then answer anyway.", 8, 28), ("Answer it straight, like to a friend.", 8, 30)],
    "chats": [("Quick fire. A few words for each of them, with their names.", 6, 14), ("Answer each of them, and play them off against each other.", 8, 16)],
    "follow": [("Thank them for the follow.", 4, 14), ("Thank them, and tell everybody else to do the same.", 7, 20), ("Thank them and be really happy about it.", 6, 18)],
    "join": [("Just say hi and welcome them.", 3, 12), ("Welcome them and say what you are doing right now.", 6, 18), ("Welcome them and ask one easy question.", 6, 18), ("Welcome them and joke that now you have to play better.", 6, 18)],
    "quiet": [("Two or three sentences, easy and relaxed.", 9, 20), ("One sentence to the people who are watching.", 3, 12), ("Start in the middle of a thought.", 6, 14)],
}
EVENTS = {"hurt", "help", "lost", "mess", "huge", "won", "close"}  # shouted as a reflex. Everything else is talking
RUSH = 11  # the most words while more is waiting to be said
LOUD = {"join": 1.0, "follow": 1.12, "huge": 1.5, "lost": 1.35, "close": 1.2, "mess": 1.35, "hurt": 1.22, "help": 1.2, "won": 1.15, "chat": 0.92, "chats": 0.95, "quiet": 0.85}  # an event has to jump out of the talking


DIGITS = "Zero One Two Three Four Five Six Seven Eight Nine".split()
FRONT = {"xoxo", "ttv", "itz", "itzz", "its", "xxx", "xx", "x", "im", "iam"}
TAILS = {"plays", "gaming", "games", "live", "ttv", "official", "wav", "real", "the"}


LEET = str.maketrans("013457@$!", "oieastasi")
HIDDEN = re.compile(r"nigg|fagg?ot|retard|wetback|tranny")  # also in the middle of a name. Others would hit good names, like Spicy Ramen


def clean(name):
    """Whether a name can be said out loud, also when it is written with numbers or signs between the letters."""
    plain = (name or "").lower()
    ways = plain, re.sub(r"[\W_]+", " ", plain), re.sub(r"[\W_\d]+", "", plain), re.sub(r"[\W_]+", " ", plain.translate(LEET)), re.sub(r"[\W_]+", "", plain.translate(LEET))
    return all(allowed(t) and not HIDDEN.search(t) for t in ways)


def called(name):
    """A viewer's name the way a person says it: "jayden_07" is Jayden, "xoxo_ren" is Ren, and "user8273649261" is User Eight Two."""
    name = unicodedata.normalize("NFKC", name or "")  # letters from a font generator are read as nothing, or the name was said twice
    if m := re.fullmatch(r"\W*user\W*(\d{3,})\W*", name, re.I):  # what TikTok calls people who never picked a name
        return "User " + " ".join(DIGITS[int(d)] for d in m[1][:2])
    if not clean(name):
        return "Mystery Guest"
    words = re.findall(r"[^\W\d_]+", name or "")
    while len(words) > 1 and words[0].lower() in FRONT:
        words = words[1:]
    long = [w for w in words if len(w) > 2 or w.lower() in ("mo", "jo", "al", "ty", "bo", "ed")]
    words = [w for i, w in enumerate(long) if i == 0 or w.lower() not in TAILS | FRONT]
    return " ".join(w.capitalize() for w in words[:2]) or re.sub(r"[\W_]+", " ", name or "").strip() or "somebody"


def unnamed(name):
    """Somebody who never picked a name. "Welcome, User Eight Three" sounds like a machine."""
    return bool(re.fullmatch(r"\W*user\W*\d{3,}\W*", unicodedata.normalize("NFKC", name or ""), re.I)) or not clean(name)


def named(text, name):
    """Whether a line says this name. For Big Tony, Tony is enough."""
    text = unicodedata.normalize("NFKC", text)
    said, words = re.findall(r"[^\W\d_]+", text.lower()), name.lower().split()
    return any(w in said for w in words if len(w) > 2 or len(words) == 1) or bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I))


# Comments that only mean something to whoever wrote them: "yes it is", "i did that", "there u go". Nobody answers those.
LITTLE = set("""i me my we us it its it's is isn't isnt was wasn't wasnt are arent aren't am be been do does doesnt doesn't did didnt didn't done not no nope yes yeah yea yep ye u you your ur the a an this that thats that's
    there here he she him her they them to of for from in on at and or but so too all of one got get gets have has had will would could should just now then again lol lmao haha oh ah hey ok okay well saw see seen seent knew know said
    im i'm ill i'll id i'd ive i've hes he's shes she's theres there's go goes went xd really like same if as with me some more most time what""".split())
ASKS = re.compile(r"^(what|who|why|how|when|where|which|are|do|did|can|will|would|is) ", re.I)
KEEP = {"you got this", "u got this", "you got it", "we got this", "we did it", "you did it", "do it again", "you know it", "go for it", "i just got here", "i like you", "i like it", "what time is it", "here we go"}


def says_nothing(text):
    """Whether a comment has nothing in it that somebody could answer."""
    words = re.findall(r"[a-z']+", text.lower())
    if " ".join(words) in KEEP or ASKS.match(text) and ({"you", "u", "ur", "your", "this", "that"} & set(words)):
        return False
    return len(words) > 0 and all(w in LITTLE for w in words) and len(words) < 7


STAYS = re.compile(r"I\b|(?!Well|Yeah|Nah|No|Oh|Okay|So|But|And|Now|Look|Wait)[A-Z][a-z]+,")  # keeps its capital in the middle of a sentence


BIG = "You also thank them for the big gift."


def hail(text, names, answer=False):
    """Puts the names of people a line forgot where a person would say them: "Yo, what is that" becomes "Yo Mia, what is that".
    An `answer` starts with what it says and has the name after it: "Yes, I do." becomes "Yes, I do, Mia."."""
    who = several(names)
    if (answer or re.match(r"(bro|dude|guys|chat)\b", text, re.I)) and (first := re.match(r"[^.!?]+(?=[.!?])", text)) and len(first[0].split()) <= 12:
        return f"{first[0]}, {who}{text[first.end():]}"
    if first := re.match(r"(yo|bro|dude|hey|no|okay|wow|oh my gosh|what|come on|thank you|thanks|let's go)\b(?:, (?:yo|bro|no)\b)*[,.!]+ ", text, re.I):
        return f"{text[:first.end(1)]} {who}, {text[first.end():][:1].lower() if not STAYS.match(text[first.end():]) else 'I'}{text[first.end() + 1:]}"
    return f"{who}, {text if STAYS.match(text) else text[:1].lower() + text[1:]}"


SMALL = {"the", "you", "your", "and", "with", "for", "that", "this", "from", "out", "into", "every", "while", "back", "than", "them", "they", "then", "wide", "over", "more", "less", "seconds",
         "time", "times", "metres", "makes", "goes", "comes", "random", "current", "viewer", "level", "levels", "steering",
         "all", "are", "their", "right", "ran", "can", "cannot", "anything", "everything", "everywhere", "somebody", "something", "got", "get", "now", "just", "twice", "through", "way", "too", "did", "one", "two",
         "three", "unless", "there", "not", "next", "around", "whole", "themselves", "like", "has", "have", "was", "super", "already", "sooner", "doing", "does", "what", "here", "coming", "new", "keeps", "side", "front"}
# What people say instead of the name of an event.
SAID = {"fog": "see blind vision", "blur": "see blurry vision blind", "blind": "see dark", "dark": "see light", "reverse": "backwards controls wrong flipped", "slow": "slow crawl speed", "stall": "stuck engine broke dead start",
        "jail": "locked cage out free prison", "push": "shoved wall hit", "restart": "start zero again beginning gone", "reset": "start zero again beginning gone streak", "teleport": "where am", "upside": "flip head",
        "spin": "dizzy round spun", "wind": "blow blew storm", "grass": "grow lawn cut", "leaves": "leaf pile mess", "shredder": "machine jam", "speed": "fast slow quick", "shield": "safe touch protect", "tornado": "wind storm"}


# What the viewer did to the streamer, the way the moments read that the owner reacted to: "ty_the_guy did it: got chat to vote away your best item".
# The name of an event never gets to Luro. It took "Slow Player" and "Dog" for people, and mixed them up with the viewers.
DID = {
    "Balloon Drop": "dropped balloons that burst all over your garden", "Tornado": "sent a tornado that rips out the grass for you",
    "Slow Down": "put the whole game in slow motion, so it is easy now", "Freeze Obstacles": "froze all the obstacles for you", "Extra Leeway": "made all the gaps bigger for you", "Shield": "gave you a shield, so the next crash does nothing",
    "Next Level": "let you skip a whole level", "Reset Save": "saved your whole run at the last second", "Speed Up": "made you fall way too fast", "Black Fog": "filled the pipe with black fog, so you cannot see what is coming",
    "Blur": "made your whole screen blurry", "Push": "keeps shoving you around in the pipe", "Flip Controls": "swapped your left and right", "Spin Obstacles Faster": "made all the obstacles spin like crazy",
    "Wobble Camera": "made your camera wobble until you get seasick", "Previous Level": "threw you back a whole level", "Restart Level": "made you start the level all over again", "Restart Game": "threw you all the way back to level one",
    "Reset Timer": "started a countdown that deletes your whole run unless somebody saves you",
    "Remove Grass": "cut a big piece of the lawn for you", "Ride Mower": "gave you a huge riding mower", "Wider Blade": "made your blade twice as wide", "Triple Strimmer": "gave you three strimmers at once", "Speed Boost": "made you super fast",
    "Robot Mower": "sent robots that mow the lawn for you", "Groundskeeper": "sent a helper who cuts the grass with you", "Flamethrower": "gave you a flamethrower", "Crop Duster": "sent a plane that clears the lawn for you", "Lawn Roller": "sent a roller that flattens the grass for you",
    "Scythe Sweep": "cut down everything around you", "Golf Ball Rain": "made it rain golf balls that clear the grass", "Combine Harvester": "sent a giant harvester that clears the lawn for you", "Remove Jail Time": "got you out of jail sooner",
    "Remove From Jail": "broke you out of jail", "Reset Game Save": "saved everything you did from being deleted", "Add Grass": "made the grass grow back", "Slow Player": "made you super slow",
    "Stall Engine": "killed your strimmer", "Sprinklers": "turned the sprinklers on, so the grass grows back", "Rain Shower": "made it rain, so the grass grows back", "Seed Drop": "dropped seeds all over your lawn",
    "Regrow Trail": "makes the grass grow back behind you", "Upside Down": "flipped your screen upside down", "Spin Screen": "made your screen spin", "Teleport": "teleported you to the other side",
    "Narrow Blade": "made your blade tiny", "Reverse Controls": "flipped your controls", "Tall Grass": "made the grass huge", "Fog Bank": "put fog everywhere, so you can't see", "Fertiliser Truck": "sent a truck that makes the grass grow back",
    "Meteor Garden": "dropped meteors on your lawn", "Jail": "locked you in jail", "Reset Game Timer": "started a countdown that deletes everything",
    "Reset Game": "deleted everything you did, so you start from zero",
    "Remove Leaves": "made a big pile of leaves disappear", "Bigger Blower": "made your leaf blower huge", "Leaf Vacuum": "made your blower eat the leaves", "Faster Shredder": "made your shredders twice as fast", "Leaf Magnet": "made the shredders pull in the leaves by themselves",
    "Gardener": "sent a gardener to help you", "Robot Vacuum": "sent robots to clean up for you", "Street Sweeper": "sent a street sweeper to help you", "Extra Shredder": "gave you one more shredder",
    "Add Leaves": "dropped more leaves right in front of you", "Shake Trees": "shook the trees, so all the leaves are back", "Grow Tree": "planted another tree", "Leaf Truck": "dumped a truck of leaves on you",
    "Leaf Plane": "sent a plane that drops leaves on you", "Giant Leaf": "dropped a giant leaf on you", "Leaf Fountain": "built a fountain that sprays leaves", "Leaf Cannon": "is shooting leaves at you",
    "Exploding Pumpkin": "blew up a pumpkin next to you", "Leaf Monster": "sent a leaf monster after you", "Leaf Tornado": "sent a tornado through your leaves", "Dog": "sent a dog through your leaves",
    "Reverse Blower": "flipped your blower, so it sucks the leaves back", "Wind Gust": "blew all your leaves away", "Jam Shredders": "jammed your shredders", "Move Shredder": "moved your shredder away", "Stall Blower": "killed your leaf blower",
    "Smaller Blower": "made your blower tiny", "Rain": "made it rain on your leaves",
}


def did(m):
    """What a viewer did, to be read after their name."""
    return DID.get(m["event"]) or f"did something to you: {m.get('does', '')[:1].lower()}{m.get('does', '')[1:]}".rstrip(".: ")


def topic(ms):
    """Beginnings of the words that show a line is about these events and not about just anything."""
    out = set()
    for m in ms:
        ws = [re.sub(r"(ing|ed|s)$", "", w) or w for w in re.findall(r"[a-z]+", f"{m['event']} {did(m)} {m['gift']}".lower()) if len(w) > 2 and w not in SMALL]
        out |= {w[:5] for w in ws} | {x[:5] for w in ws for k, more in SAID.items() if w.startswith(k[:5]) for x in more.split()}
    return out


def several(names):
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def score(m):
    run = m.get("streak") or 0
    return f"You are on level {m['level']} with {run} in a row." if run > 1 else f"You are on level {m['level']}."


def both(ms):
    """Who did what. Somebody who did two things is named once."""
    told, last = [], None
    for m in ms:
        who = called(m["user"])
        told.append(did(m) if who == last else f"{who} {did(m)}")
        last = who
    return " and ".join(told)


FAMOUS = {"galaxy", "lion", "universe", "tiktok universe", "whale", "rocket", "yacht", "private jet"}  # everybody knows these. Other names, such as Desert Tom, sound like a viewer


def worth(m):
    return m["coins"] * m["count"]


def gifts(ms):
    """One reaction to one gift, or to two that belong together. Many bad ones at once are a mess, see moment(), and many good ones are a party."""
    if (top := max(ms, key=worth)) and worth(top) >= HUGE:
        what = f"a {top['gift']}" if top["gift"].lower() in FAMOUS and top["count"] == 1 else "a huge gift"
        return dict(kind="huge gift", form="huge", user=called(top["user"]), message=f"{what}, {worth(top)} coins", note="", moods=["shocked", "hype"], names=[called(top["user"])], topic=set(), thanks=False)
    if len(ms) > 2:
        return crowd(ms)
    hurt, big = any(m["kind"] == "hinder" for m in ms), max(m["coins"] * m["count"] for m in ms) >= 99
    again = {2: " It is the second time already.", 3: " It is the third time already."}.get(ms[-1]["times"], " They keep doing it all the time." if ms[-1]["times"] > 3 else "")
    people = several([called(m["user"]) for m in ms])
    good, bad = [m for m in ms if m["kind"] != "hinder"], [m for m in ms if m["kind"] == "hinder"]
    if good and bad:  # told as one list, the helper got the blame
        told = f"{called(good[0]['user'])} helped you and {did(good[0])}. At the same moment {called(bad[0]['user'])} messed it up and {did(bad[0])}"
    else:
        told = did(ms[0]) if len(ms) == 1 else both(ms) + ", both at the same time"
    return dict(kind="bad moment" if hurt else "good moment", form="hurt" if hurt else "help", user=people if len(ms) == 1 else "", message=f"{told}.{again}",
                note=BIG if big and hurt else "", moods=HURT if hurt else HELP,
                names=[called(m["user"]) for m in ms], topic=topic(ms), thanks=not hurt or big)


def crowd(ms):
    """Many gifts at once that all help."""
    top = sorted(ms, key=lambda m: -m["coins"] * m["count"])[:2]
    names = list(dict.fromkeys(called(m["user"]) for m in top))
    return dict(kind="good moment", form="help", message=f"{len(ms)} good things happen for you at the same time, and all of them help you. {both(top)}.", note="", moods=HELP, names=names, crowd=True,
                topic=topic(top) | {"once", number(len(ms))}, thanks=True)


def comments(ms):
    """What viewers wrote. Several that wait together get one answer that takes them all."""
    if len(ms) == 1:
        who = called(ms[0]["user"])
        return dict(kind="chat", form="chat", user=who, message=ms[0]["text"], note="", names=[who])
    told = " ".join(f'{called(m["user"])}: "{m["text"]}"' for m in ms)
    return dict(kind="chat", form="chats", user="", message=told, note="Answer everybody by name.", names=[called(m["user"]) for m in ms], every=True)


def welcome(ms, known=()):
    """People who just came in. `known` are the names of those who wrote or sent something on an earlier stream."""
    both = lambda some: some[0] if len(some) == 1 else ", ".join(some[:-1]) + " and " + some[-1]
    names, back = [called(m["user"]) for m in ms], [called(m["user"]) for m in ms if m["user"] in known]
    return dict(kind="join", form="join", user="", message=f"{both(names)} just started watching your stream." + (f" You know {both(back)} from before, so it is a welcome back." if back and len(back) == len(names) else "") + " Say hi with the name.",
                note="", names=names, moods=["hype", "chill", "laughing"], every=True)


def follows(ms):
    """People who just followed the streamer. Up to three are named, and whoever has no real name is thanked without one."""
    names = list(dict.fromkeys(called(m["user"]) for m in ms if not unnamed(m["user"]) and allowed(m["user"])))[:3]
    more = len(ms) - len(names)
    who = names + ([] if not more else ["somebody new" if not names else "somebody else"] if more == 1 else [f"{more} {'other ' if names else ''}people"])
    told = who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]
    return dict(kind="follow", form="follow", user="", message=f"{told[:1].upper() + told[1:]} just followed you. Thank them for the follow.", note="", names=names, moods=["hype", "laughing", "chill"], every=True)


def moment(m):
    what, by = m["what"], m.get("by")
    who = f" It was {called(by['user'])}, who {did(by)}." if by else ""
    if what == "streak over":
        return dict(kind="bad moment", message=f"Your streak just ended at {m['levels']} in a row.{who}", moods=LOST, form="lost", names=[called(by["user"])] if by else [],
                    note="")
    if what == "crash":
        return dict(kind="bad moment", message=f"You just crashed.{who}", moods=LOST, form="lost", names=[called(by["user"])] if by else [], note=score(m))
    if what == "record":
        return dict(kind="good moment", message=f"New record: {m['streak']} levels in a row!", moods=WON, form="won", note="")
    if what == "level":
        hard = f", even though somebody {DID.get(m['despite'][0], 'messed with you')}" if m.get("despite") else " with seconds to spare" if m.get("close") else ""
        return dict(kind="good moment", message=f"You cleared the level{hard}." + (f" That is {m['streak']} in a row." if m["streak"] > 1 else ""), moods=WON, form="won", note="")
    if what == "survived":
        return dict(kind="good moment", user=called(m["user"]), message=f"{did(m)}, but it is over now and it did not stop you.", moods=TEASE, form="won", names=[called(m["user"])],
                    note=score(m))
    if what == "mess":  # nobody can follow so much, so the streamer names nothing and nobody and only shouts
        return dict(kind="too much", message=f"{m['count']} things at once", moods=["shocked", "annoyed"], form="mess", names=[], note="", users=m.get("users", []))
    if what == "close":
        return dict(kind="bad moment", message=f"Only {m['left']} seconds left and you are {round(100 * m['share'])} percent there.", moods=["hype", "shocked"], busy=True, form="close", note="")
    raise KeyError(what)


def topics(file):
    """The owner's list of things to talk about: "topic | what you think about it" in every line."""
    rows = [r.split("|", 1) for r in Path(file).read_text(encoding="utf-8").splitlines() if "|" in r and not r.startswith("#")] if Path(file).exists() else []
    return [(a.strip(), b.strip()) for a, b in rows if a.strip() and b.strip() and allowed(a + " " + b)]


# The same few ideas in the same few words came round every five minutes, and so did the lines about them. So there is another way to look at each.
ANGLES = {"dare": ["Nobody has stopped you yet. Act a little disappointed about that.", "Say how sure you are that nobody in chat can end this run."],
          "goal": ["You are at {run} right now. Say what you will do when you beat your record of {best} levels.", "You are at {run} levels in a row right now, and your record is {best}. Say if you believe in this run or not, and why."],
          "play": ["Say that this game is way too easy for you right now.", "Admit that one of the last gaps scared you, and then act cool again.", "Give yourself a grade for how you play tonight."],
          "why": ["Say what the hardest part of this game is for you.", "Tell somebody who never played this the one thing they have to know."],
          "how": ["Tell new people what you are trying to do here."],
          "fast": ["Say what falling this fast would do to a normal person.", "Say which is worse for you: a blurry screen, or falling too fast."],
          "look": ["The level that you are in is called {name}. Say what you would call it."]}
ONCE = 25 * 60  # seconds until the same idea may come again


def quiet(now, game, memory, dice, opinions=(), small=False):
    """Something to talk about when nothing happens. `now` is how the game stands. `opinions` are (topic, what the owner thinks about it): about a third
    of the talk is the game and the rest is life, and what the streamer thinks about life must be what the owner thinks, not something made up.
    In a `small` live there is no crowd that such a topic could be for: there it was heard as somebody who talks to himself. So he talks about his run, or to somebody who is there."""
    run, best, level, goal = now["streak"], now["best"], now["level"], now["goal"]
    ideas = [*([("tease", "Make fun of chat, because everything they sent so far was weak.", TEASE)] if any(t["gifts"] and time.time() - t["at"] < 180 for t in memory.today.values()) else []), ("dare", f"Dare chat to stop you. You have {run} levels in a row." if run > 1 else "Dare chat to stop you.", TEASE),
             ("goal", f"Your best ever is {best} levels in a row, and right now you have {run or 'none'}. Say that you will beat it." if run < best else f"You have {run} levels in a row, your best run ever. Say how far you want to go.", ["hype", "chill"]),
             ("play", "Show off how good you are at this game.", ["sarcastic", "laughing", "chill"]),
             ("why", f"Think out loud: what you are going to do next in the game, and why you think it will work.", ["chill", "sarcastic"]),
             ("ask", "Ask chat one easy question about them, like what they are eating or why they are still awake, and make fun of what they will say.", ["chill", "laughing"])]
    ideas += [("how", "Tell new people how this works: every gift changes the game. Small ones annoy you, big ones can end the run.", ["chill", "hype"])]
    names, there, talk = [], memory.here(), memory.talk
    if small and talk and 20 < time.time() - talk["at"] < 240 and dice.random() < 0.75:  # a conversation goes on, in place of the next thing about the game
        memory.talk = None
        who = called(talk["user"])
        return dict(kind="quiet", message=f'{who} wrote "{talk["them"]}" a moment ago, and you said: "{talk["you"]}" Go on with that: one more thought about it, or one easy question to {who} about it.', note="",
                    moods=["chill", "laughing"], quiet=True, small=small, form="quiet", names=[who], topic=[], you=talk["you"], check=f'The streamer goes on talking with {who}, who wrote "{talk["them"]}".')
    if small:
        opinions = ()
        ideas = [i for i in ideas if i[0] != "ask"] + ([("fast", "The game gets faster with every level. Say how that feels for you right now.", ["hype", "shocked", "chill"])] if game == "dropper" else [])
        if now.get("name"):
            ideas += [("look", f"The level that you are in is called {now['name']}. Say what you think of how it looks.", ["chill", "laughing", "sarcastic"])]
        if there:
            names = [called(dice.choice(there))]
            ideas += [("ask", f"{names[0]} is watching. Ask {names[0]} one easy question about them or about your game, and stop there.", ["chill", "laughing"])] * 3
    person = memory.somebody(dice)
    if person:
        ideas += [("person", f"About {called(person[0])}: {person[1]}", TEASE)] * 2
    if left := [o for o in opinions if o[0] not in memory.topics[-30:]]:
        asked, said = dice.choice(left)
        ideas += [(asked, f"You bring up something to talk about: {asked}. What you think: {said}.", ["chill", "laughing", "sarcastic"])] * (len(ideas) // 2)
    ideas += [(what, a.format(best=best, run=run, name=now.get("name")), moods) for what, _, moods in dict((i[0], i) for i in ideas).values() for a in ANGLES.get(what, ()) if small or what != "ask"]
    left = [i for i in ideas if i[0] not in memory.topics[-3:]] or ideas
    said = lambda i: time.time() - memory.used.get((i[0], re.sub(r"\d+", "#", i[1])), -ONCE)
    fresh = [i for i in left if said(i) >= ONCE] or sorted(left, key=said)[-3:]
    what, note, moods = dice.choice(fresh)
    memory.topics.append(what)
    memory.used[(what, re.sub(r"\d+", "#", note))] = time.time()
    if what == "person":
        memory.brought_up(person)
    # The idea itself is the scene. When Luro was told that it is quiet, it said so out loud.
    life = any(what == o[0] for o in opinions) or what in ("ask", "how", "goal", "person")  # only the rest is about what happens in the game right now
    return dict(kind="quiet", message=note if life else f"{note} You are {GAMES[game]}.", note="", moods=moods, quiet=True, small=small, form="quiet", names=names if what == "ask" else [],
                topic=[w[:5] for w in re.findall(r"[a-z]+", what.lower()) if len(w) > 3] if any(what == o[0] for o in opinions) else [],  # it has to say what it is talking about
                check=f"Nothing much happens, so the streamer chats about something: {note if what in ('how', 'goal', 'person') else what}." if life else f"The streamer is {GAMES[game]} and talks to chat. {note}")


def spare(now, game):
    """Made in advance, because nobody can see a crash coming. So it must not name anybody or any number."""
    return dict(kind="bad moment", message="You just crashed out of nowhere.", moods=["shocked"], short=True,
                note="Only the first shout. No names and no numbers.")
