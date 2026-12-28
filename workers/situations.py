"""What happens in the game, told the way Luro needs it to react: what it is, who did it, what to do with it, and which moods fit.

None of this is ever said out loud. Luro reads it, looks at how the owner talks, and makes up a new line every time.
"""
import re

from spoken import number

GAMES = {"dropper": "falling down an endless pipe and steering through gaps", "strimmer": "cutting a huge lawn with a strimmer",
         "leaf-blower": "blowing autumn leaves into shredders"}
HURT, HELP, LOST = ["shocked", "annoyed", "sarcastic", "laughing"], ["hype", "laughing", "shocked"], ["shocked", "annoyed"]
WON, TEASE, CALM = ["hype", "laughing"], ["laughing", "sarcastic", "hype"], ["chill", "laughing", "sarcastic", "hype"]
# How much each moment matters, and for how many seconds it is still worth a word.
WEIGHT = {"streak over": (100, 14), "record": (85, 9), "pile": (70, 6), "crash": (55, 6), "close": (45, 5), "gift": (40, 20), "survived": (30, 6),
          "chat": (25, 100), "level": (20, 5), "quiet": (0, 8)}

# How a line is built: what to do, the fewest and the most words. The same way never comes twice within a few lines, because
# answers that are all built alike are what gives a robot away.
# A reaction takes three to five seconds. Whatever comes in meanwhile has to wait for its end, so long ones made gifts wait for 20 seconds.
FORMS = {
    "hurt": [("One word again and again in shock, then ask if this is serious.", 4, 14),
             ("Call for the mods to get rid of them, as a joke.", 4, 14),
             ("Complain how close you were, until they showed up.", 5, 15),
             ("Tell them to take it back, more than once.", 4, 13),
             ("Swear that it will not stop you, because nobody is better at this.", 5, 15),
             ("Ask chat if they just saw that.", 4, 14),
             ("Point them out to the whole chat.", 4, 14),
             ("Say that you give up, over and over, and do not mean it.", 4, 13),
             ("Threaten what happens to them once this is over.", 5, 14)],
    "help": [("Thank them twice, fast, and call them something great.", 4, 14),
             ("Get the whole chat to celebrate them.", 5, 14),
             ("Scream for joy first, then thank them.", 3, 12),
             ("Say that nobody can stop you now, thanks to them.", 5, 14),
             ("Tell chat to look at what a real supporter does.", 5, 14),
             ("Promise them something silly for it.", 5, 14)],
    "lost": [("No, again and again, and then who did it.", 4, 14),
             ("Say that it is over, as if the world ended.", 4, 14),
             ("Blame all of chat, and never yourself.", 5, 15),
             ("Want them banned, as a joke.", 4, 13),
             ("Ask how that could even happen.", 4, 14),
             ("Swear that the next run goes further.", 5, 15)],
    "crowd": [("Panic. Short shouts about everything that goes wrong.", 6, 18),
             ("Ask all of chat what you ever did to them.", 5, 16),
             ("It cannot be serious. Say how many came at once.", 6, 18),
             ("Give up in front of everybody, loudly.", 5, 16),
             ("Declare war on the whole chat.", 5, 16),
             ("Call for the mods against all of them.", 5, 16)],
    "won": [("Say that this is why nobody is better than you.", 4, 14),
             ("Tell them to clip it.", 4, 12),
             ("Tell chat to celebrate you.", 4, 13),
             ("Act bored, because it was so easy.", 3, 12),
             ("Dare the next one to try.", 4, 12),
             ("Laugh at whoever thought this would stop you.", 4, 13),
             ("Talk about yourself like a sports commentator.", 6, 16)],
    "close": [("Shout at yourself to hurry.", 3, 10), ("Swear that you will still make it.", 3, 11), ("Beg the clock to slow down.", 3, 11)],
    "chat": [("One short answer, six words at most, and stop.", 1, 9), ("Disagree or say no, and give your reason.", 5, 16), ("Turn it around on them.", 3, 12), ("Tell the tiny story behind your answer.", 12, 28), ("Think out loud and change your mind halfway.", 7, 20),
             ("Make fun of them for asking, then answer anyway.", 5, 16), ("Brag about it like it is a world record.", 5, 15), ("Answer it, then find something in the game that is just like it you are playing.", 6, 18), ("Answer it straight, like to a friend.", 4, 16)],
    "chats": [("Quick fire. A few words for each of them, with their names.", 6, 20), ("Answer each of them, and play them off against each other.", 8, 24)],
    "quiet": [("Two or three sentences, easy and relaxed.", 7, 22), ("One sentence, half to yourself.", 3, 12), ("Start in the middle of a thought.", 6, 20)],
}
EVENTS = {"hurt", "help", "lost", "crowd", "won", "close"}  # shouted as a reflex. Everything else is talking
RUSH = 9  # the most words while more is waiting to be said
LOUD = {"lost": 1.35, "close": 1.2, "crowd": 1.35, "hurt": 1.22, "help": 1.2, "won": 1.15, "chat": 0.92, "chats": 0.95, "quiet": 0.85}  # an event has to jump out of the talking


DIGITS = "Zero One Two Three Four Five Six Seven Eight Nine".split()
FRONT = {"xoxo", "ttv", "itz", "itzz", "its", "xxx", "xx", "x", "im", "iam"}
TAILS = {"plays", "gaming", "games", "live", "ttv", "official", "wav", "real", "the"}


def called(name):
    """A viewer's name the way a person says it: "jayden_07" is Jayden, "xoxo_ren" is Ren, and "user8273649261" is User Eight Two."""
    if m := re.fullmatch(r"\W*user\W*(\d{3,})\W*", name or "", re.I):  # what TikTok calls people who never picked a name
        return "User " + " ".join(DIGITS[int(d)] for d in m[1][:2])
    words = re.findall(r"[^\W\d_]+", name or "")
    while len(words) > 1 and words[0].lower() in FRONT:
        words = words[1:]
    long = [w for w in words if len(w) > 2 or w.lower() in ("mo", "jo", "al", "ty", "bo", "ed")]
    words = [w for i, w in enumerate(long) if i == 0 or w.lower() not in TAILS | FRONT]
    return " ".join(w.capitalize() for w in words[:2]) or re.sub(r"[\W_]+", " ", name or "").strip() or "somebody"


def named(text, name):
    """Whether a line says this name. For Big Tony, Tony is enough."""
    said, words = re.findall(r"[^\W\d_]+", text.lower()), name.lower().split()
    return any(w in said for w in words if len(w) > 2 or len(words) == 1) or bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I))


def hail(text, names):
    """Puts the names of people a line forgot where a person would shout them: a short line ends with them, a long one starts with them."""
    who, end = several(names), re.search(r"[.!?]+$", text)
    if len(text.split()) < 9 and end:
        return f"{text[:end.start()]}, {who}{end[0]}"
    return f"{who}! {text}"


SMALL = {"the", "you", "your", "and", "with", "for", "that", "this", "from", "out", "into", "every", "while", "back", "than", "them", "they", "then", "wide", "over", "more", "less", "seconds",
         "time", "times", "metres", "makes", "goes", "comes", "random", "current", "viewer", "level", "levels", "steering",
         "all", "are", "their", "right", "ran", "can", "cannot", "anything", "everything", "everywhere", "somebody", "something", "got", "get", "now", "just", "twice", "through", "way", "too", "did", "one", "two",
         "three", "unless", "there", "not", "next", "around", "whole", "themselves", "like", "has", "have", "was", "super", "already", "sooner", "doing", "does", "what", "here", "coming", "new", "keeps", "side", "front"}
# What people say instead of the name of an event.
SAID = {"fog": "see blind vision", "blur": "see blurry vision blind", "blind": "see dark", "dark": "see light", "reverse": "backwards controls wrong flipped", "slow": "slow crawl speed", "stall": "stuck engine broke dead start",
        "jail": "locked cage out free prison", "push": "shoved wall hit", "restart": "start zero again beginning gone", "reset": "start zero again beginning gone streak", "teleport": "where am", "upside": "flip head",
        "spin": "dizzy round spun", "wind": "blow blew storm", "grass": "grow lawn cut", "leaves": "leaf pile mess", "shredder": "machine jam", "speed": "fast slow quick", "shield": "safe touch protect", "tornado": "wind storm"}


# What an event does to the streamer, told so that somebody can shout about it. The plan in games/events.mjs is written for the player and reads like a manual.
FEELS = {
    "Slow Down": "everything is in slow motion now, so it got easy", "Freeze Obstacles": "all the obstacles froze", "Extra Leeway": "the gaps got bigger for you", "Shield": "you have a shield, the next crash does nothing",
    "Next Level": "you skipped a whole level for free", "Reset Save": "they saved your whole run from the reset", "Speed Up": "you are falling way too fast now", "Black Fog": "black fog, you cannot see what is coming",
    "Blur": "the whole screen is blurry", "Push": "something keeps pushing you around", "Flip Controls": "left is right and right is left now", "Spin Obstacles Faster": "the obstacles spin like crazy",
    "Wobble Camera": "the camera is wobbling, you are getting seasick", "Previous Level": "you got thrown back a level", "Restart Level": "the level starts over from the top", "Restart Game": "you are back on level one, everything is gone",
    "Reset Timer": "a countdown is running, and at zero your whole run is gone unless somebody saves you",
    "Remove Grass": "a big piece of the lawn just got cut for you", "Ride Mower": "you are riding a huge mower now", "Wider Blade": "your blade is twice as wide", "Triple Strimmer": "you have three strimmers at once", "Speed Boost": "you are running super fast",
    "Robot Mower": "robots are mowing the lawn for you", "Groundskeeper": "a helper is cutting the grass for you", "Flamethrower": "you have a flamethrower", "Crop Duster": "a plane clears the lawn for you", "Lawn Roller": "a roller flattens the grass for you",
    "Scythe Sweep": "a scythe cuts everything around you", "Golf Ball Rain": "golf balls rain down and clear the grass", "Combine Harvester": "a giant harvester clears the lawn for you", "Remove Jail Time": "you get out of jail sooner",
    "Remove From Jail": "you are free, the jail is open", "Reset Game Save": "they saved everything you did from the reset", "Add Grass": "the grass you already cut is growing back", "Slow Player": "you are walking like a snail",
    "Stall Engine": "your engine just died", "Sprinklers": "the sprinklers are on and the grass grows back", "Rain Shower": "it is raining and the grass grows back", "Seed Drop": "a plane is dropping seeds all over your lawn",
    "Regrow Trail": "the grass grows back right behind you", "Upside Down": "your screen is upside down", "Spin Screen": "your screen is spinning, you are getting dizzy", "Teleport": "you got teleported to the wrong side of the garden",
    "Narrow Blade": "your blade got tiny", "Reverse Controls": "all your controls are backwards", "Tall Grass": "the grass is huge now", "Fog Bank": "there is fog everywhere, you cannot see anything", "Fertiliser Truck": "a truck makes the grass grow back",
    "Meteor Garden": "meteors are hitting your lawn", "Jail": "you are locked in jail and cannot do anything", "Reset Game Timer": "a countdown is running, and at zero everything you did is gone unless somebody saves you",
    "Reset Game": "everything you did is gone, you start from zero",
    "Remove Leaves": "a big pile of leaves just disappeared for you", "Bigger Blower": "your blower is huge now", "Leaf Vacuum": "your blower eats the leaves now", "Faster Shredder": "the shredders eat twice as fast", "Leaf Magnet": "the shredders pull the leaves in by themselves",
    "Gardener": "a helper is cleaning up the leaves for you", "Robot Vacuum": "robots are cleaning up the leaves for you", "Street Sweeper": "a street sweeper cleans the garden for you", "Extra Shredder": "you got one more shredder",
    "Add Leaves": "more leaves are falling right in front of you", "Shake Trees": "all the trees are dumping their leaves on you", "Grow Tree": "a new tree is growing and dumping leaves", "Leaf Truck": "a truck dumped a giant pile of leaves on your garden",
    "Leaf Plane": "a plane is dropping leaves on your garden", "Giant Leaf": "a giant leaf crashed into your garden", "Leaf Fountain": "a fountain is spraying leaves everywhere", "Leaf Cannon": "a cannon is shooting leaves at you",
    "Exploding Pumpkin": "a pumpkin just exploded into leaves", "Leaf Monster": "a monster made of leaves is walking around in your garden", "Leaf Tornado": "a tornado is throwing your leaves around", "Dog": "a dog ran right through your pile and wrecked it",
    "Reverse Blower": "your blower sucks the leaves back at you", "Wind Gust": "the wind blows all your leaves away", "Jam Shredders": "your shredders are jammed", "Move Shredder": "somebody moved your shredder away", "Stall Blower": "your blower just died",
    "Smaller Blower": "your blower got tiny", "Rain": "it is raining and the leaves are wet and heavy",
}


def feels(m):
    return FEELS.get(m["event"]) or f"{m['does'][:1].lower()}{m['does'][1:]}".rstrip(".")


def topic(ms):
    """Beginnings of the words that show a line is about these events and not about just anything."""
    out = set()
    for m in ms:
        ws = [re.sub(r"(ing|ed|s)$", "", w) or w for w in re.findall(r"[a-z]+", f"{m['event']} {feels(m)} {m['gift']}".lower()) if len(w) > 2 and w not in SMALL]
        out |= {w[:5] for w in ws} | {x[:5] for w in ws for k, more in SAID.items() if w.startswith(k[:5]) for x in more.split()}
    return out


def several(names):
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def score(m):
    run = m.get("streak") or 0
    return f"You are on level {m['level']} with {run} in a row." if run > 1 else f"You are on level {m['level']}."


def gifts(ms):
    """One reaction to what arrives at once. From three on it is a crowd, and a crowd is one big mess, not a list."""
    if len(ms) > 2:
        return crowd(ms)
    told = []
    for m in ms[:4]:
        again = f", for the {['', '', 'second', 'third', 'fourth', 'fifth'][m['times']] if m['times'] < 6 else 'hundredth'} time" if m["times"] > 1 else ""
        told.append(f"{called(m['user'])} sent {m['gift']}{again} and {'helped you' if m['kind'] == 'help' else 'got you'} with {m['event']}: {feels(m)}.")
    hurt = any(m["kind"] == "hinder" for m in ms)
    people = several([called(m["user"]) for m in ms])
    plan = f"{several([m['event'] for m in ms])} {'hits' if hurt else 'helps'} you right now. Shout about what it does {'to' if hurt else 'for'} you, in your own words, so that everybody knows what happened, and talk straight to {people}, by name."
    if hurt and max(m["coins"] * m["count"] for m in ms) >= 99:
        plan += " It was a big gift, so there is a thank you in it."
    return dict(kind="bad moment" if hurt else "good moment", form="hurt" if hurt else "help", message=" ".join(told), note=f"{score(ms[-1])} {plan}", moods=HURT if hurt else HELP,
                names=[called(m["user"]) for m in ms], topic=topic(ms), thanks=not hurt or max(m["coins"] * m["count"] for m in ms) >= 99)


def crowd(ms):
    bad, good = [m for m in ms if m["kind"] == "hinder"], [m for m in ms if m["kind"] == "help"]
    names = list(dict.fromkeys(called(m["user"]) for m in sorted(ms, key=lambda m: -m["coins"] * m["count"])))
    who = several(names) if len(names) < 4 else f"{', '.join(names[:2])} and {len(names) - 2} more"
    worst = lambda some: " and ".join(dict.fromkeys(feels(m) for m in sorted(some, key=lambda m: -m["coins"] * m["count"])[:2]))
    told = f"{len(ms)} events hit you at the same time, from {who}." + (f" The worst of it: {worst(bad)}." if bad else f" The best of it: {worst(good)}.")
    return dict(kind="bad moment" if bad else "good moment", form="crowd" if len(bad) > 1 else "hurt" if bad else "help", message=told, note=f"{score(ms[-1])} React to the whole mess at once, but name one thing that really happened. Go after one or two of them by name.",
                moods=["shocked", "annoyed", "laughing"] if bad else HELP, names=names, topic=topic(ms) | {"once", number(len(ms))}, thanks=False)


def comments(ms):
    """What viewers wrote. Several that wait together get one answer that takes them all."""
    if len(ms) == 1:
        who = called(ms[0]["user"])
        return dict(kind="chat", form="chat", user=who, message=ms[0]["text"], note=f"Answer what they wrote, so that people who missed the comment still get it, and call {who} by name.", names=[who])
    told = " ".join(f'{called(m["user"])}: "{m["text"]}"' for m in ms)
    return dict(kind="chat", form="chats", user="", message=told, note="These came in together. Everybody gets an answer, by name.", names=[called(m["user"]) for m in ms], every=True)


def moment(m):
    what, by = m["what"], m.get("by")
    who = f" {called(by['user'])} did it with {by['event']}." if by else ""
    if what == "streak over":
        return dict(kind="bad moment", message=f"Your streak just ended at {m['levels']} in a row.{who}", moods=LOST, form="lost", names=[called(by["user"])] if by else [],
                    note=(f"Talk straight to {called(by['user'])}, half angry and half joking." if by else "It was not your fault, of course.") + " This is not over.")
    if what == "crash":
        return dict(kind="bad moment", message=f"You just crashed.{who}", moods=LOST, form="lost", names=[called(by["user"])] if by else [], note=f"{score(m)} Quick and dramatic.")
    if what == "record":
        return dict(kind="good moment", message=f"New record: {m['streak']} levels in a row!", moods=WON, form="won", note="Loud and cocky. Nobody in chat can beat you.")
    if what == "level":
        hard = f" with {several(m['despite'])} on" if m.get("despite") else " with seconds to spare" if m.get("close") else ""
        return dict(kind="good moment", message=f"You cleared the level{hard}." + (f" That is {m['streak']} in a row." if m["streak"] > 1 else ""), moods=WON, form="won", note="Cocky. Chat still has not stopped you.")
    if what == "survived":
        return dict(kind="good moment", message=f"{called(m['user'])} tried to stop you with {m['event']}. It just ran out, and it did nothing.", moods=TEASE, form="won", names=[called(m["user"])],
                    note=f"{score(m)} Talk straight to {called(m['user'])} and laugh about it. Cocky.")
    if what == "pile":
        return dict(kind="bad moment", message=f"{len(m['events'])} things are going wrong at once: {several(m['events'])}. {several([called(u) for u in m['users'][:3]]) if m['users'] else 'Chat'} did this.",
                    moods=LOST + ["laughing"], form="crowd", names=[called(u) for u in m["users"][:3]], note="Overwhelmed, but funny. Name at least one of them.")
    if what == "close":
        return dict(kind="bad moment", message=f"Only {m['left']} seconds left and you are {round(100 * m['share'])} percent there.", moods=["hype", "shocked"], busy=True, form="close", note="Sweating. Short and fast.")
    raise KeyError(what)


def quiet(now, game, memory, dice):
    """Something to talk about when nothing happens. `now` is how the game stands."""
    run, best, level, goal = now["streak"], now["best"], now["level"], now["goal"]
    share = round(100 * goal["done"] / max(1, goal["all"]))
    ideas = [("tease", "Make fun of chat, because everything they sent so far was weak.", TEASE), ("dare", f"Dare chat to stop you. You have {run} levels in a row." if run > 1 else "Dare chat to stop you.", TEASE),
             ("goal", f"Tell them what you are after: {'more than ' + str(best) + ' in a row, your best ever' if run < best else 'this is your best run ever'}.", ["hype", "chill"]),
             ("play", f"Show off how good you are at this game. Level {level}, {share} percent done.", ["sarcastic", "laughing", "chill"]),
             ("ask", "Ask chat one easy question about them, and say your own answer to it.", ["chill", "laughing"]),
             ("story", "Tell chat something from your day, or something dumb that you cannot stop thinking about.", ["laughing", "chill"]),
             ("how", "Tell new people how this works: every gift changes the game. Small ones annoy you, big ones can end the run.", ["chill", "hype"])]
    person = memory.somebody(dice)
    if person:
        ideas += [("person", f"About {called(person[0])}: {person[1]}", TEASE)] * 2
    fresh = [i for i in ideas if i[0] not in memory.topics[-3:]] or ideas
    what, note, moods = dice.choice(fresh)
    memory.topics.append(what)
    # The idea itself is the scene. When Luro was told that it is quiet, it said so out loud.
    return dict(kind="quiet", message=f"{note} You are {GAMES[game]}.", note="", moods=moods, quiet=True, form="quiet")


def spare(now, game):
    """Made in advance, because nobody can see a crash coming. So it must not name anybody or any number."""
    return dict(kind="bad moment", message="You just crashed out of nowhere.", moods=["shocked"], short=True,
                note="Only the first shout. No names and no numbers.")
