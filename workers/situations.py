"""What happens in the game, told the way Luro needs it to react: what it is, who did it, what to do with it, and which moods fit.

None of this is ever said out loud. Luro reads it, looks at how the owner talks, and makes up a new line every time.
"""
import re

GAMES = {"dropper": "falling down an endless pipe and steering through gaps", "strimmer": "cutting a huge lawn with a strimmer",
         "leaf-blower": "blowing autumn leaves into shredders"}
HURT, HELP, LOST = ["shocked", "annoyed", "sarcastic", "laughing"], ["hype", "laughing", "shocked"], ["shocked", "annoyed"]
WON, TEASE, CALM = ["hype", "laughing"], ["laughing", "sarcastic", "hype"], ["chill", "laughing", "sarcastic", "hype"]
# How much each moment matters, and for how many seconds it is still worth a word.
WEIGHT = {"streak over": (100, 14), "record": (85, 9), "pile": (70, 6), "crash": (55, 6), "close": (45, 5), "gift": (40, 20), "survived": (30, 6),
          "chat": (25, 40), "level": (20, 5), "quiet": (0, 8)}


TAILS = {"plays", "gaming", "games", "live", "ttv", "official", "wav", "real", "the"}


def called(name):
    """A viewer's name the way a person says it: "jayden_07" is Jayden, "xoxo_ren" is Xoxo Ren."""
    words = [w for w in re.split(r"[\W_\d]+", name or "") if len(w) > 2 or (w.lower() in ("mo", "jo", "al", "ty", "bo", "ed"))]
    words = [w for i, w in enumerate(words) if i == 0 or w.lower() not in TAILS]
    return " ".join(w.capitalize() for w in words[:2]) or re.sub(r"[\W_]+", " ", name or "").strip() or "somebody"


def several(names):
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def score(m):
    run = m.get("streak") or 0
    return f"You are on level {m['level']} with {run} in a row." if run > 1 else f"You are on level {m['level']}."


def gifts(ms):
    """One reaction to everything that arrives at once."""
    told = []
    for m in ms[:4]:
        again = f", for the {['', '', 'second', 'third', 'fourth', 'fifth'][m['times']] if m['times'] < 6 else 'hundredth'} time" if m["times"] > 1 else ""
        told.append(f"{called(m['user'])} sent {m['gift']}{again} and {'helped you' if m['kind'] == 'help' else 'got you'} with {m['event']}: {m['does'][0].lower()}{m['does'][1:]}")
    hurt = any(m["kind"] == "hinder" for m in ms)
    people = several([called(m["user"]) for m in ms])
    plan = f"Talk straight to {people}, by name. " + ("Shocked, or cocky because it is not enough." if hurt else "Happy, with a thank you.")
    if hurt and max(m["coins"] * m["count"] for m in ms) >= 99:
        plan += " It was a big gift, so there is a thank you in it."
    return dict(kind="bad moment" if hurt else "good moment", message=" ".join(told), note=f"{score(ms[-1])} {plan}", moods=HURT if hurt else HELP,
                names=[called(m["user"]) for m in ms], thanks=not hurt or max(m["coins"] * m["count"] for m in ms) >= 99)


def moment(m):
    what, by = m["what"], m.get("by")
    who = f" {called(by['user'])} did it with {by['event']}." if by else ""
    if what == "streak over":
        return dict(kind="bad moment", message=f"Your streak just ended at {m['levels']} in a row.{who}", moods=LOST,
                    note=(f"Talk straight to {called(by['user'])}, half angry and half joking." if by else "It was not your fault, of course.") + " This is not over.")
    if what == "crash":
        return dict(kind="bad moment", message=f"You just crashed.{who}", moods=LOST, note=f"{score(m)} Quick and dramatic.")
    if what == "record":
        return dict(kind="good moment", message=f"New record: {m['streak']} levels in a row!", moods=WON, note="Loud and cocky. Nobody in chat can beat you.")
    if what == "level":
        hard = f" with {several(m['despite'])} on" if m.get("despite") else " with seconds to spare" if m.get("close") else ""
        return dict(kind="good moment", message=f"You cleared the level{hard}. That is {m['streak']} in a row.", moods=WON, note="Cocky. Chat still has not stopped you.")
    if what == "survived":
        return dict(kind="good moment", message=f"{called(m['user'])} tried to stop you with {m['event']}. It just ran out, and it did nothing.", moods=TEASE, names=[called(m["user"])],
                    note=f"{score(m)} Talk straight to {called(m['user'])} and laugh about it. Cocky.")
    if what == "pile":
        return dict(kind="bad moment", message=f"{len(m['events'])} things are going wrong at once: {several(m['events'])}. {several([called(u) for u in m['users'][:3]]) if m['users'] else 'Chat'} did this.",
                    moods=LOST + ["laughing"], note="Overwhelmed, but funny.")
    if what == "close":
        return dict(kind="bad moment", message=f"Only {m['left']} seconds left and you are {round(100 * m['share'])} percent there.", moods=["hype", "shocked"], note="Sweating. Short and fast.")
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
    return dict(kind="quiet", message=f"{note} You are {GAMES[game]}.", note="", moods=moods, quiet=True)


def spare(now, game):
    """Made in advance, because nobody can see a crash coming. So it must not name anybody or any number."""
    return dict(kind="bad moment", message="You just crashed out of nowhere.", moods=["shocked"], short=True,
                note="Only the first shout. No names and no numbers.")
