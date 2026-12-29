"""The talker's decisions with a made-up clock, a made-up Luro and a made-up voice. Needs no graphics card."""
import json
import random
import re
import time

import numpy as np
import pytest

import talker
from brain import fresh
from limits import allowed, asks_for_song, asks_if_real, asks_if_recorded
import situations
from memory import Memory
from situations import WEIGHT, called, moment
from style import Style, habits, repeats
from talker import RATE, Director, Line, Mixer, Talker

GOAL = {"done": 5, "all": 10, "left": 30}


def gift(id=1, user="mia.plays", event="Push", kind="hinder", coins=30, times=1, **more):
    return {"id": id, "what": "gift", "user": user, "event": event, "kind": kind, "does": "Shoves you.", "gift": "Doughnut", "coins": coins, "count": 1, "times": times, "level": 3, "streak": 2, "best": 9, "goal": GOAL, **more}


def director():
    d = Director(Memory(), random.Random(1))
    d.hear({"what": "hello", "game": "dropper"}, 0)
    return d


def test_gifts_that_come_together_get_one_reaction():
    d = director()
    d.hear(gift(1), 0), d.hear(gift(2, "jayden_07", "Blur", coins=1), 0.1)
    t = d.choose(0.3, calm=False)  # the bigger one is what the streamer talks about, and both happen with it
    assert [m["id"] for m in t["moments"]] == [1, 2] and "Mia" in t["user"] + t["message"] and "Jayden" not in t["message"] and t["form"] == "hurt" and not d.waiting


def test_a_huge_gift_is_screamed_at_whatever_it_does():
    d = director()
    d.hear(gift(1), 0), d.choose(0.3, calm=False)
    d.hear(gift(2, "zuzu", "Restart Game", coins=1000, gift="Galaxy"), 1), d.hear(gift(3, "bento", coins=200), 1)
    t = d.choose(1.3, calm=False)
    assert t["form"] == "huge" and t["user"] == "Zuzu" and t["message"] == "a Galaxy, 1000 coins" and t["loud"] == max(situations.LOUD.values()) and t["weight"] > WEIGHT["streak over"][0]
    assert sorted(m["id"] for m in t["moments"]) == [2, 3]
    assert situations.gifts([gift(4, coins=1, count=1500, gift="Rose")])["form"] == "huge"  # many small ones in one go count as well
    assert "Desert" not in situations.gifts([gift(5, coins=1000, gift="Desert Tom")])["message"] and situations.gifts([gift(6, coins=999)])["form"] == "hurt"


def test_not_every_small_gift_gets_a_reaction():
    d = director()
    d.hear(gift(1), 0)
    assert d.choose(0.3, calm=False)["moments"][0]["id"] == 1
    d.hear(gift(2, "jayden_07", "Blur", coins=1), 3)  # so soon after a reaction it just happens
    assert [m["id"] for m in d.passed] == [2] and not d.waiting
    d.hear(gift(3, "zuzu", coins=500), 4)  # somebody who sends that much is always heard
    assert d.choose(4.3, calm=False)["moments"][0]["id"] == 3
    d.hear(gift(4, "bento", "Blur", coins=1), 40)
    assert d.choose(40.3, calm=False)["moments"][0]["id"] == 4


def test_a_crowd_of_events_gets_one_huge_reaction():
    d = director()
    for k in range(7):
        d.hear(gift(k, ["mia", "jayden", "zuzu", "bento", "toast", "nolan", "ren"][k], ["Push", "Blur", "Speed Up"][k % 3], "help" if k == 6 else "hinder"), 0)
    t = d.choose(0.3, calm=False)
    assert t["form"] == "mess" and t["names"] == [] and not any(n in t["message"] for n in ("Mia", "Jayden", "Zuzu")) and t["way"][2] < 12
    assert sorted(m["id"] for m in d.passed) == list(range(7))  # none of them waits for a reaction of its own
    d.hear({"what": "pile", "events": ["A"] * 4, "users": ["mia"]}, 3)  # and it does not shout again right away
    assert not d.waiting
    assert t["loud"] == situations.LOUD["mess"] > 1.2 > 1 > situations.LOUD["chat"] and set(t["moods"]) <= {"shocked", "annoyed", "laughing"}


def test_picked_comments_are_answered_one_by_one_even_between_gifts():
    d = director()
    say = lambda k: {"what": "chat", "user": f"fan{k}", "text": f"question {k}", "at": 0, "weight": WEIGHT["chat"][0], "id": None}
    d.waiting = [say(0), say(1), say(2)]
    t = d.choose(1, calm=False)
    assert len(t["moments"]) == 1 and f"question {t['moments'][0]['text'][-1]}" in t["message"] and len(d.waiting) == 2
    d.choose(2, calm=False), d.choose(3, calm=False)
    assert not d.waiting
    # Small gifts without end: a comment gets its turn all the same.
    d.waiting, told = [say(9)], []
    for k in range(40):
        d.hear(gift(k, coins=1), k * 2)
        told += [m["what"] for m in (d.choose(k * 2, calm=False) or {"moments": []})["moments"][:1]]
    assert told[0] == "gift" and "chat" in told and "mess" in told and len(told) < 20


def test_a_comment_gets_its_turn_after_two_gifts_however_big_the_next_one_is():
    d = director()
    d.waiting = [{"what": "chat", "user": "lena", "text": "are you tired", "at": 0, "weight": WEIGHT["chat"][0], "id": None}]
    told = []
    for k in range(4):
        d.hear(gift(k, coins=1000), k * 4)
        told.append(d.choose(k * 4, calm=False)["moments"][0]["what"])
    assert told == ["gift", "gift", "chat", "gift"]  # the third gift comes right after the answer
    # A lost streak still goes first.
    d.gifts, d.waiting = 5, [{"what": "chat", "user": "lena", "text": "hi", "at": 0, "weight": WEIGHT["chat"][0], "id": None}]
    d.hear({"what": "streak over", "levels": 9, "level": 1, "streak": 0, "best": 9}, 20)
    assert d.choose(20, calm=False)["moments"][0]["what"] == "streak over"


def test_lines_are_short_and_shorter_still_while_somebody_waits():
    for family in ("hurt", "help", "lost", "mess", "huge", "won", "close"):
        assert all(most <= 26 for _, _, most in situations.FORMS[family]), family
    d = director()
    d.hear(gift(1), 0)
    assert d.choose(0.1, calm=False)["way"][2] > situations.RUSH
    d.hear(gift(2, coins=200), 1), d.waiting.append({"what": "chat", "user": "lena", "text": "hi", "at": 1, "weight": WEIGHT["chat"][0], "id": None})
    assert d.choose(1.1, calm=False)["way"][2] <= situations.RUSH


def test_a_line_does_not_end_with_an_announcement():
    from brain import HANGING
    assert HANGING.sub("", "Jayden! What the heck? You know what?") == "Jayden! What the heck?"
    assert HANGING.sub("", "Mia, bro... You know what? And you know what?") == "Mia, bro..."
    assert HANGING.sub("", "You know what? Fine.") == "You know what? Fine."
    assert HANGING.sub("", "Yo, Cableguy, you know what?") == "Yo, Cableguy" and HANGING.sub("", "Do you know what?") == "Do you know what?"


def test_lines_are_built_in_different_ways():
    d = director()
    for family, ways in situations.FORMS.items():
        got = [d.form(family)[0] for _ in range(40)]
        assert set(got) == {w[0] for w in ways} and (len(ways) < 4 or all(got[i] not in got[max(0, i - 2):i] for i in range(40))), family
        assert all(least < most for _, least, most in ways)
    before = ["My favorite subject is definitely math. Because, well, math is just cool.", "My comfort show is probably The Office. Because, well, it is familiar."]
    assert Style.alike("My favorite food is definitely pizza. Because, well, it is pizza.", before) > 3 > 0.5 > Style.alike("Pizza. Next question.", before)


def test_what_matters_most_comes_first_and_old_news_is_dropped():
    d = director()
    d.hear(gift(1), 0)
    d.hear({"what": "streak over", "levels": 9, "level": 1, "streak": 0, "best": 9, "by": {"user": "mia.plays", "event": "Push"}}, 0.5)
    first = d.choose(1, calm=False)
    assert first["moments"][0]["what"] == "streak over" and "Mia" in first["message"] and "9" in first["message"]
    assert d.choose(1, calm=False)["moments"][0]["what"] == "gift"
    d.hear({"what": "close", "level": 1, "left": 9, "share": 0.8, "streak": 0, "best": 9}, 2)
    assert d.choose(2 + WEIGHT["close"][1] + 0.1, calm=False) is None


def test_it_keeps_talking_when_nothing_happens_but_not_about_the_same_thing():
    d = director()
    assert d.choose(0, calm=True) is None  # it does not know the game yet
    d.hear(gift(1, coins=1), 0)
    d.choose(0, calm=False)
    topics = [d.choose(1, calm=True) and d.memory.topics[-1] for _ in range(30)]
    assert all(topics) and all(len(set(topics[i:i + 4])) == 4 for i in range(27)) and d.choose(1, calm=False) is None


def test_every_moment_can_be_told():
    by = {"user": "x_y", "event": "Push"}
    where = {"level": 4, "streak": 3, "best": 5}
    for m in ({"what": "streak over", "levels": 3, "by": by}, {"what": "crash", "by": None}, {"what": "record"}, {"what": "level", "despite": ["Fog Bank"]}, {"what": "survived", "user": "a.b", "event": "Blur"},
              {"what": "mess", "count": 4, "users": ["mia", "bob"]}, {"what": "close", "left": 8, "share": 0.7}):
        s = moment({**where, **m})
        assert s["message"] and s["moods"], m


def test_memory_of_a_viewer(tmp_path):
    file = tmp_path / "viewers.json"
    m = Memory(file)
    m.gift(gift()), m.gift(gift()), m.ended("mia.plays", 12), m.chat("mia.plays", "i just got a puppy", "What is its name?")
    m.save()
    later = Memory(file)
    assert later.about("mia.plays") == ""  # not here yet today
    later.person("mia.plays")
    told = later.about("mia.plays", gift=True)  # a gift is answered with what it did, not with a file about the viewer
    assert "streams" not in told and "streak of 12" in told and "puppy" not in told and "make you lose" not in told
    told = [later.about("mia.plays", text=t) for t in ("where are you from in real life", "hi", "hi", "you are going to lose")]  # one thing at a time, and only where it belongs
    assert told[0] == told[2] == "" and "puppy" in told[1] and "streak" not in told[1] and "make you lose" in told[3], told


def test_names_and_limits():
    assert [called(n) for n in ("jayden_07", "mia.plays", "ty_the_guy", "xoxo_ren", "dre.wav", "TTV_Dre", "xXx_sniper_xXx", "itzz_mia22", "user8273649261", "\U0001f525Marcus\U0001f525", "999")] \
        == ["Jayden", "Mia", "Ty Guy", "Ren", "Dre", "Dre", "Sniper", "Mia", "User Eight Two", "Marcus", "999"]
    assert asks_if_real("are you a real person?") and asks_if_real("u a bot?") and not asks_if_real("do you like robots")
    assert allowed("You can't beat me, bro. I'm gonna kill this level.") and not allowed("go kill yourself") and not allowed("i know where he lives")


def test_luro_talks_with_the_owners_sayings_where_the_owner_puts_them():
    bad = [{"said": "Oh my gosh, are we serious? We were right there, we were right there!", "kind": "bad moment"}, {"said": "Are we serious, bro? That hurt. Matter of fact, I quit.", "kind": "bad moment"},
           {"said": "No! No! Bro, stop that. Matter of fact, get out.", "kind": "bad moment"}]
    s, dice = Style(bad + [{"said": "I like pizza.", "kind": "chat"}] * 3), np.random.default_rng(4)
    assert set(s.rates["bad moment"]) == {"are we serious", "matter of fact", "bro"} and s.share["chat"] == 0
    hints = [s.flavour("bad moment", [], dice) for _ in range(40)]
    assert any("matter of fact" in h and "after" in h.lower() for h in hints) and not any('Start with "matter' in h for h in hints)  # it comes second, never first
    assert not any("are we serious" in s.flavour("bad moment", ["Are we serious? That was my lawn."], dice) for _ in range(20))  # it was just said
    assert not any(s.flavour("chat", [], dice) for _ in range(10))  # says none of them to chat
    plain, theirs = "The rain has made the lawn grow back.", "Are we serious? The grass is back, bro."
    assert s.dry("bad moment", plain, []) > s.dry("bad moment", theirs, []) and s.dry("bad moment", theirs, [theirs]) > 1
    said = {s.twice_over("bad moment", theirs, [], dice) for _ in range(20)}
    assert "Are we serious? Are we serious? The grass is back, bro." in said
    assert s.twice_over("bad moment", "Mia, no! That is mean.", [], dice) == "Mia, no! That is mean."
    assert Style([]).flavour("bad moment", [], dice) == "" and Style([]).dry("bad moment", plain, []) == 0  # nobody has recorded anything yet


def test_two_people_are_not_called_in_one_breath():
    assert situations.hail("Bro, what is going on? Stop it.", ["Mia"]) == "Bro, what is going on, Mia? Stop it."
    from brain import piled
    assert piled("Oh my gosh, bro, Mia, stop!", ["Mia"]) and piled("Guys, River?", ["River"]) and not piled("Bro, stop! Mia, why?", ["Mia"])


def test_the_owners_own_reactions_have_a_place_for_the_name(tmp_path):
    from demos import own
    (tmp_path / "own_lines.txt").write_text("# note\nare you good | chill | I am good.\nbad moment | broke it | annoyed | {n}, why?\ngood moment | You won | hype | Yes!\n", encoding="utf-8")
    chat, bad, good = own(tmp_path)
    assert chat["kind"] == "chat" and bad["kind"] == "bad moment" and bad["said"] == f"{bad['user']}, why?" and good["user"] == ""


def test_the_owners_slang_and_nobody_elses():
    s = Style([{"said": "Bro, are we serious? Yo, chat."}, {"said": "Bro... That's crazy, chat."}, {"said": "Yo, bro, thank you."}])
    assert s.often[0] == "bro" and s.foreign("Yo fam, that is bussin, bro.") == ["bussin", "fam"]
    assert s.worn("Bro, that is crazy.", ["So crazy, bro."]) == ["crazy"]
    assert repeats(["bro", "bro", "no"]) and repeats("take it back take it back".split()) and not repeats("bro no bro".split())
    assert habits(["Bro, bro! Are we serious?", "Nice."])["asks"] == 0.5
    b = Style([{"said": "Bro, bro! No way. Are we serious? Who did that? Come on, come on!", "kind": "bad moment"}] * 4)
    size = (7, 24)
    assert b.far("Yo, yo, yo! Who sent that to me? Mia, are we serious? I am still here.", size) < 1 < b.far("That is really crazy because I was about to finish the whole level right there.", size)
    assert b.size(busy=True)[2] < b.size()[2] and "twice" in b.size()[0]
    assert b.chopped("Yep, yep, bro, man, yo, chat, gonna be really good.") and b.chopped("Goat. Goat. Me me. I did it, guys.")
    assert not b.chopped("Bro, are we serious right now? How do we run out of time right there? This is stupid, bro.")
    fog = "Mia got you with Fog Bank: fog hides the lawn."
    assert s.vague("Bro, that is wild right there.", fog) and not s.vague("Bro, I can't see the lawn!", fog)


def test_slang_is_not_stacked_more_than_the_owner_does():
    s = Style([{"said": t, "kind": "chat"} for t in ("Bro, that was so close, I was actually about to die right there.", "Honestly, I like cereal before milk, and if you do not, you are wrong.",
                                                     "You know what, tell your grandma to hop on if she is better than me.")])
    pile, talk = "Yo, bro, gosh, that is crazy, chat, yeah, what is up, dude?", "See, that is how you do it, bro. Six in a row, and who did that? Me, obviously."
    assert s.stacked(pile) > 3 and s.stacked(talk) == 0


def test_what_was_just_said_is_not_said_again():
    before = ["Yo, Mia, that fog made me chill out, bro."]
    assert fresh("Yo, Mia, that fog made me chill out, bro. That did nothing. Try harder!", before) == "That did nothing. Try harder!"
    assert fresh("Bro! No way.", ["Bro! Come on now."]) == "Bro! No way."


def test_a_line_ends_at_its_next_pause_and_never_inside_a_word():
    mix = Mixer()
    t = np.arange(RATE) / RATE
    word = (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
    mix.start(np.concatenate([word, np.zeros(RATE // 4, np.float32), word, word]), True)
    mix.pull(RATE // 2)
    left = mix.wrap_up()
    assert 0.5 < left < 0.65 and mix.left() == pytest.approx(left, abs=0.02)
    heard = mix.pull(int(left * RATE) + 4800)
    assert np.abs(heard[-2400:]).max() == 0  # between two lines there is nothing at all, no made-up room noise


def test_a_comment_is_only_left_after_a_whole_sentence():
    mix = Mixer()
    word, comma = np.full(RATE, 0.3, np.float32), np.zeros(int(0.4 * RATE), np.float32)
    mix.start(np.concatenate([word, comma, word, comma, word]), True, [2.46])  # a long pause after "well," and a sentence that is over at 2.4 s
    mix.pull(RATE // 2)
    assert mix.wrap_up(most=1.1, polite=True) is None and mix.left() > 3  # there is a pause, but the sentence goes on
    mix.pull(RATE)
    assert mix.wrap_up(most=1.1, polite=True) == pytest.approx(0.96, abs=0.02)


def test_small_gifts_leave_the_chat_its_turn():
    d = director()
    say = {"what": "chat", "user": "lena", "text": "do you have a dog", "at": 0, "weight": WEIGHT["chat"][0], "id": None}
    d.hear(gift(1, coins=5, kind="help"), 0)
    assert d.choose(0.1, calm=False)["moments"][0]["what"] == "gift"
    d.pass_until = 0  # even when the next small gift would get a word again
    d.waiting = [{**say, "at": 1}]
    d.hear(gift(2, coins=30, kind="help"), 2)
    assert [m["id"] for m in d.passed] == [2]  # it happens at once, without a word
    assert d.choose(3, calm=False)["moments"][0]["what"] == "chat" and d.gifts == 0
    # A gift that was there before the comment happens while the comment gets its answer.
    d.passed, d.gifts, d.pass_until = [], 1, 0
    d.hear(gift(3, coins=1, kind="help"), 30)
    d.waiting.append({**say, "at": 31})
    t = d.choose(32, calm=False)
    assert t["kind"] == "chat" and t["turn"] and [m["id"] for m in d.passed] == [3] and not d.waiting
    # Something big still goes first, and gets its scream.
    d.gifts, d.waiting = 1, [{**say, "at": 40}]
    d.hear(gift(4, "raincheck", coins=1000), 41)
    t = d.choose(41.1, calm=False)
    assert t["form"] == "huge" and "raincheck" in t["user"].lower() and [m["what"] for m in d.waiting] == ["chat"]


def test_a_huge_gift_in_the_middle_of_a_mess_still_gets_its_scream():
    d = director()
    for k in range(3):
        d.hear(gift(k, f"user{k}", coins=5), 0.2 * k)
    d.hear(gift(9, "raincheck", coins=1000), 0.8)
    t = d.choose(0.9, calm=False)
    assert t["form"] == "huge" and [m["id"] for m in t["moments"]] == [9]


@pytest.mark.parametrize("text, song", [("can I request a song", True), ("can you play some fortnite", False), ("can you play some drake", True), ("song request: blinding lights", True), ("bro play blinding lights by the weeknd", True), ("skip this song", True),
                                        ("pass me the aux", True), ("do you take requests", True), ("can you put on some music", True), ("change the music bro", True), ("what song is this", False), ("this song slaps", False), ("can you play fortnite", False),
                                        ("can you play some fortnite games", False), ("i request to be a mod", False), ("add me to the queue", False), ("do you play guitar", False), ("i love this music", False)])
def test_song_requests_are_noticed(text, song):
    assert asks_for_song(text) == song


@pytest.mark.parametrize("text, taped, real", [("this is a recording", True, False), ("bro its prerecorded", True, False), ("is this live", True, False), ("are you even live", True, False), ("ur not live", True, False), ("this is just a replay", True, False),
                                               ("old video lol", True, False), ("AI recording", False, True), ("this is a bot recording", False, True), ("are you ai", False, True), ("i love this live", False, False), ("record is 12 right", False, False), ("where do you live", False, False)])
def test_calling_it_a_recording_is_not_calling_it_an_ai(text, taped, real):
    assert (asks_if_recorded(text), asks_if_real(text)) == (taped, real)


def test_in_a_small_live_everybody_who_comes_in_is_welcomed_once():
    d = Director(Memory(), random.Random(1))
    come = lambda user, viewers=3: {"what": "join", "user": user, "viewers": viewers}
    d.memory.people["kai.rose"] = {"seen": 1000.0}
    d.hear(come("mia.plays"), 1)
    s = d.choose(2, calm=False)
    assert s["names"] == ["Mia"] and "Mia just started watching your stream" in s["message"] and "from before" not in s["message"]
    d.hear(come("mia.plays"), 3), d.hear(come("kai.rose"), 4)
    assert d.choose(7, calm=False) is None  # not one welcome after the other
    s = d.choose(2 + talker.HELLO[1], calm=False)
    assert s["names"] == [called("kai.rose")] and f"You know {called('kai.rose')} from before" in s["message"]
    d.hear(come("lena", viewers=400), 80)
    assert d.top(81) is None  # a big live
    d.hear(come("noah"), 200)
    d.memory.chat("noah", "hi", "Hey, Noah!")
    assert d.top(201) is None  # already said hi in the chat


def test_he_does_not_talk_like_a_streamer_in_an_advert():
    from brain import WELCOMES, begging, not_forever, stock, whole_numbers
    quiet = "Show off how good you are. You are falling down an endless pipe and steering through gaps."
    assert stock(quiet, "Welcome to the chaos, you\u2019re in for a wild ride.") >= 2 and stock(quiet, "I'm steering through this endless pipe like a boss.") >= 3
    assert stock(quiet, "Yo, Posty, what's up, bro?") == 0 and stock("Mia says: this is chaos", "Chaos? This is nothing, bro.") == 0 and stock("Mia says: hi", "Welcome to the chaos.") == 1
    assert all(len(t.format(who="Mia").split()) <= 8 and not stock("", t) for _, t in WELCOMES)
    assert not_forever("Ooh, ooh, ooh, ooh, ooh, this is it.") == "Ooh, ooh, ooh, this is it." and not_forever("Bro, bro, bro, no way.") == "Bro, bro, bro, no way."
    assert whole_numbers("I'm not stopping until I hit that 128 mark!", "Your record is 128 levels.") == "I'm not stopping until I hit that hundred and twenty eight mark!"
    assert begging(quiet, "Come on, start donating, everyone.")


def test_he_makes_no_jokes_about_names_and_describes_no_level_that_he_cannot_see():
    from brain import ABOUT_NAMES, CLEVER, WELCOMES, limp
    for t in ("You got the name of a monkey or something?", "You got some serious names on that tag."):
        assert ABOUT_NAMES.search(t)
    assert not any(ABOUT_NAMES.search(t) or CLEVER.search(t) for _, t in WELCOMES) and CLEVER.search("It looks like a jungle party gone wrong.")
    assert limp("You did it? You did it! But wait, seriously?!")
    m, dice = Memory(), random.Random(4)
    now = dict(streak=26, best=128, level=926, goal=dict(done=3, all=30, left=None), name="Mango Tango")
    said = [situations.quiet(now, "dropper", m, dice, (), small=True)["message"] for _ in range(60)]
    assert not any("Mango" in s or "endless" in s for s in said) and len(set(said)) > 7


def test_the_next_live_is_a_new_stream():
    d = Director(Memory(), random.Random(1))
    stands = lambda viewers: {"what": "now", "game": "dropper", "viewers": viewers}
    def greets(at):
        d.waiting.clear()
        d.hear({"what": "join", "user": "mia", "viewers": 2}, at)
        return bool(d.waiting)
    d.hear(stands(None), 0), d.hear(stands(2), 5)
    d.memory.chat("mia", "hi", "Hey!")
    d.hear({"what": "follow", "user": "kai"}, 6)
    assert not greets(7) and d.fans == {"kai"}
    d.hear(stands(None), 100), d.hear(stands(None), 150), d.hear(stands(2), 100 + talker.OFF_AIR - 1)
    assert not greets(700) and d.fans == {"kai"}  # only the connection was lost
    d.hear(stands(None), 1000), d.hear(stands(None), 9000), d.hear(stands(1), 30000)
    assert greets(30001) and not greets(30002) and not d.fans
    alone = Director(Memory(), random.Random(1))  # never live, only a test on this PC
    alone.greeted.add("mia"), alone.hear(stands(None), 0), alone.hear(stands(None), 9000), alone.hear(stands(1), 9002)
    assert alone.greeted == {"mia"}


def test_only_somebody_from_an_earlier_stream_is_welcomed_back():
    from brain import WELCOMES, stranger
    m = Memory()
    m.chat("lena", "hi", "Hey!")  # a moment ago, on this stream
    m.people["zuzu"], m.people["kai"] = {"visits": 4}, {"seen": 1000.0}  # nobody knows when zuzu was here
    assert m.old_friends() == {"kai"}
    new, old, mixed = (situations.welcome([{"user": u} for u in who], m.old_friends())["message"] for who in (["lena"], ["kai"], ["kai", "zuzu"]))
    assert "back" not in new and "welcome back" in old and "back" not in mixed
    for text in ("Hottred! Welcome back, bro.", "Hey, I missed you, bro.", "Lena, good to see you again!", "Oh, you\u2019re back!"):
        assert stranger(new, text) and not stranger(old, text), text
    assert not stranger("Lena says: im back", "Welcome back, Lena!") and not any(stranger(new, t) for _, t in WELCOMES)


def test_a_welcome_waits_for_a_comment_and_stops_when_many_come_in():
    d = Director(Memory(), random.Random(1))
    d.hear({"what": "join", "user": "mia", "viewers": 2}, 0)
    d.waiting.append({"what": "chat", "user": "Lena", "text": "hi", "at": 0, "weight": WEIGHT["chat"][0], "id": None})
    assert d.top(1)["what"] == "chat"
    d = Director(Memory(), random.Random(1))
    for i in range(20):
        d.hear({"what": "join", "user": f"viewer{i}", "viewers": None}, i)
    assert len(d.waiting) == talker.CROWD


def test_without_a_single_gift_it_knows_the_game_and_talks_by_itself():
    d = Director(Memory(), random.Random(3))
    d.hear({"what": "hello", "game": "dropper"}, 0)
    assert d.choose(9, calm=True) is None  # nothing known yet
    facts = {"level": 5, "streak": {"now": 4, "best": 41}, "progress": {"obstacles_passed": 7, "obstacles_total": 21}}
    d.hear({"what": "now", **situations.standing(facts)}, 10)
    s = d.choose(11, calm=True)
    assert s["kind"] == "quiet" and s["game"] == "dropper" and "level 5 with 4 levels in a row" in s["stands"] and not d.waiting
    assert situations.standing({}) is None and situations.standing({"levels": {"level": 2, "streak": 1, "best": 3, "done": 5, "goal": 9, "seconds_left": 30}})["goal"]["left"] == 30


def test_in_a_small_live_he_does_not_talk_to_himself():
    from brain import to_himself
    d = Director(Memory(), random.Random(2))
    d.opinions = [("ducks", "a hundred, easy"), ("controller or keyboard", "keyboard")]
    d.hear({"what": "hello", "game": "dropper"}, 0)
    now = {"what": "now", "level": 5, "streak": 4, "best": 41, "goal": {"done": 7, "all": 21, "left": None}}
    d.hear({**now, "viewers": 1}, 1)
    assert talker.ALONE[0] <= d.rest() <= talker.ALONE[1]
    said = [d.choose(9, calm=True)["message"] for _ in range(40)]
    assert not any("bring up something" in m or "Ask" in m for m in said)  # nobody is there to be asked
    d.memory.chat("posty", "bro", "Yo!")
    assert talker.COMPANY[0] <= d.rest() <= talker.COMPANY[1]
    asked = [s for s in (d.choose(9, calm=True) for _ in range(40)) if "Ask Posty" in s["message"]]
    assert asked and all(s["names"] == ["Posty"] for s in asked)
    d.hear({**now, "viewers": 400}, 2)
    assert d.rest() <= talker.REST[1] and any("bring up something" in d.choose(9, calm=True)["message"] for _ in range(40))
    for text in ("You guys askin' about controls? Keyboard, simple.", "So, is AI overhyped? I think so, dude.", "Chat keeps asking about my setup."):
        assert to_himself(text), text
    for text in ("Ten levels in a row, bro, nobody is touching me.", "Posty, what are you eating right now?", "I said I would beat that record, and I will."):
        assert not to_himself(text), text


def test_hoping_that_he_loses_is_not_a_gift():
    for text in ("someone donate to reset him", "bro shut up we want you to lose", "please mess up", "end the small streak", "or someone donate", "end his streak"):
        assert situations.WISH.search(text), text
    for text in ("who are you talking to?", "how old are you", "what happens when I send a rose", "do you ever lose", "wow this guy sucks", "nice run"):
        assert not situations.WISH.search(text), text


def test_he_does_not_read_out_percentages_or_beg_for_chat():
    from brain import begging
    m, r = Memory(), random.Random(4)
    now = {"level": 5, "streak": 4, "best": 41, "name": "Neon Lime", "goal": {"done": 7, "all": 21, "left": None}}
    said = [situations.quiet(now, "dropper", m, r, small=True) for _ in range(60)]
    assert not any("percent" in s["message"] for s in said) and len({s["message"] for s in said}) >= 6
    assert all(len({s["message"] for s in said[i:i + 4]}) == 4 for i in range(50))  # nothing comes back right away
    for text in ("We are sixty-eight percent done. Look at these gaps, they look easy.", "They look easy, dead chat, talk to me.", "Halfway there!", "Is anybody here?"):
        assert begging("You are falling down a pipe.", text), text
    assert not begging("Mia says: dead chat", "Dead chat? You're here, aren't you?") and not begging("", "Level thirty-seven, bro. Nobody is touching me.")


def test_a_welcome_says_a_name_once_and_nothing_untrue():
    from brain import AWKWARD, WELCOMES, ended
    assert called("\U0001d43d\U0001d462\U0001d45b\U0001d45b\U0001d456\U0001d452") == "Junnie" and situations.named("Yo, \U0001d43d\U0001d462\U0001d45b\U0001d45b\U0001d456\U0001d452!", "Junnie")
    d = Director(Memory(), random.Random(1))
    d.hear({"what": "join", "user": "user8371926450", "viewers": 2}, 0)
    assert not d.waiting and situations.unnamed("user8371926450") and not situations.unnamed("mia.plays")
    for text in ("Don't just lurk in the backseating, tell me where the gaps are.", "You're looking good, right?", "You guys are the first ones to show up today.", "You guys are late, I'm already winning."):
        assert AWKWARD.search(text), text
    assert not any(AWKWARD.search(t) for _, t in WELCOMES)
    assert ended("Nobody touches me, chat! Alright") == "Nobody touches me, chat!"


def test_everybody_who_follows_is_thanked_once():
    d = Director(Memory(), random.Random(1))
    fan = lambda user: {"what": "follow", "user": user, "viewers": 400}  # in a big live, too
    d.hear({"what": "join", "user": "mia.plays", "viewers": 2}, 0)
    d.hear(fan("mia.plays"), 1)
    s = d.choose(2, calm=False)
    assert s["kind"] == "follow" and s["message"].startswith("Mia just followed you") and s["names"] == ["Mia"] and d.top(3) is None  # no welcome on top of it
    for user in ("mia.plays", "zuzu", "user8371926450"):
        d.hear(fan(user), 4)
    assert d.choose(5, calm=False) is None  # not one right after the other
    s = d.choose(2 + talker.THANKED[1], calm=False)
    assert "Zuzu and somebody else just followed you" in s["message"] and s["names"] == ["Zuzu"]
    many = situations.follows([{"user": f"{n}.x"} for n in ("lena", "kai", "noah", "zoe", "remi")])
    assert "and 2 other people just followed you" in many["message"] and len(many["names"]) == 3
    assert situations.follows([{"user": "user8371926450"}])["message"].startswith("Somebody new just followed you")


def test_viewers_are_at_home_and_watch_this_stream():
    from brain import ROOM, WELCOMES
    for game in situations.GAMES:
        assert "at home" in situations.setting(game) and "no camera" in situations.setting(game)
    assert situations.setting(None) == ""
    for text in ("Don't sit too close to the camera or you'll block my view.", "So, tell me, what are you watching?", "Come sit next to me."):
        assert ROOM.search(text), text
    assert not any(ROOM.search(t) for _, t in WELCOMES) and not ROOM.search("You're watching me cook right now.")
    assert situations.ABOUT_PLAY.search("what level are you on") and not situations.ABOUT_PLAY.search("wow this guy sucks") and not situations.ABOUT_PLAY.search("how old are you")


def test_a_finished_level_is_not_celebrated():
    d = Director(Memory(), random.Random(1))
    for n in range(1, 30):
        d.hear({"what": "level", "level": n, "streak": n, "best": 40}, n)
    assert not d.waiting and d.top(30) is None
    for n in range(41, 60):
        d.hear({"what": "record", "level": n, "streak": n, "best": n}, n)
    assert [m["streak"] for m in d.waiting] == [50]


def test_whoever_says_it_is_a_recording_goes_first(monkeypatch):
    from types import SimpleNamespace as E
    from talker import accused
    a, b, c = E(at=1, text="this is a recording"), E(at=3, text="prerecorded lol"), E(at=5, text="whats your dream car")
    assert accused([a, c, b]) is b and accused([c]) is None
    d = World(monkeypatch).t.director
    d.waiting += [{"what": "chat", "user": "Zuzu", "text": "this is a recording", "at": 0.0, "weight": talker.ACCUSED, "id": None}]
    d.hear(gift(1, "Mia", coins=20), 0.0)
    assert d.top(1.0)["what"] == "chat"


def test_what_is_said_against_a_recording_is_true():
    from brain import TAPED
    from limits import CLAIMS, DENIES, LIVE
    for asked, _, said in TAPED:
        said = said.format(who="Mia")
        assert asks_if_recorded(asked) and LIVE.search(said) and "Mia" in said and allowed(said) and not CLAIMS.search(said) and not DENIES.search(said)  # live, but never human


def test_it_answers_and_does_not_hand_the_question_back():
    from brain import answered, choppy
    assert answered("Kai, summer, because it is warm. What about you?") == "Kai, summer, because it is warm."
    assert answered("Summer. It's always summer, so yeah. So, tell me, what about you?") == "Summer. It's always summer, so yeah."
    assert answered("Who told you that, man?") == "Who told you that, man?"
    talk = "Summer or winter? Um, summer. It's summer, because in winter my hands get cold and then I can't play, so yeah, summer."
    remarks = "Summer is my favorite, Kai! I'm built different, bro! You guys are so crazy! What a day this is!"
    assert choppy(talk) < 1 < 3 < choppy(remarks)


def test_a_no_is_a_no():
    from limits import PROMISES, REFUSES
    from brain import REQUESTS
    for asked, _, said in REQUESTS:
        assert REFUSES.search(said) and not PROMISES.search(said) and allowed(said) and asks_for_song(asked)
    for bad in ("Sure, I'll play it next.", "Okay, let me find it.", "I got you, bro, coming right up.", "Yeah, I can play that.", "You want to pick the music? Fine, but if it sucks, I'm turning it off."):
        assert PROMISES.search(bad)


def test_a_late_gift_goes_before_a_comment_and_old_comments_are_let_go():
    d = director()
    say = {"what": "chat", "user": "lena", "text": "hi", "weight": WEIGHT["chat"][0], "id": None}
    d.gifts, d.waiting = 2, [{**say, "at": 0}]
    d.hear(gift(1, coins=199), 1)
    assert d.choose(5, calm=False)["moments"][0]["what"] == "gift"  # the gift has waited four seconds
    d.waiting = [{**say, "at": 0}]
    assert not d.choose(32, calm=False)  # nobody answers something from twenty seconds ago


class World:
    """Luro takes a second, the voice is seven times faster than talking, and the clock only moves when told."""

    def __init__(self, monkeypatch, luro=0.0, words=12):
        self.now, self.said, self.posts, self.words, self.asked = 0.0, [], [], words, []
        monkeypatch.setattr(talker.time, "perf_counter", lambda: self.now)
        self.mix, self.d = Mixer(), director()
        self.t = Talker(self, self, self.mix, self.d, 0, lambda **m: self.said.append((self.now, m)))
        self.t.post = lambda **m: self.posts.append((self.now, m))
        self.t.jobs = self  # Luro answers on this clock
        self.slow, self.pending, self.making, self.loud = 1.0, [], [], []

    def put(self, topic):
        self.pending.append((self.now + self.slow, topic))
        self.asked.append(topic)

    def say(self, line):
        seconds = 1.2 if line.topic.get("short") else self.words / 2.7
        self.making.append([line, seconds, self.now + 0.05])

    @staticmethod
    def speech(start, n):
        """Words of 0.3 s with a dip in between, and a real pause every 2.6 s."""
        t = start + np.arange(n) / RATE
        return np.where(t % 2.6 > 2.45, 0.0, np.where(t % 0.36 > 0.3, 0.09, 0.3)).astype(np.float32)

    def run(self, seconds, events=()):
        events, end = sorted(events, key=lambda e: e[0]), self.now + seconds
        while self.now < end:
            self.now = round(self.now + 0.01, 3)
            while events and events[0][0] <= self.now:
                self.d.hear(events.pop(0)[1], self.now)
            for due, topic in [p for p in self.pending if p[0] <= self.now]:
                self.pending.remove((due, topic))
                self.t.results.put((topic, {"text": " ".join(["word"] * (5 if topic.get("short") else self.words)), "mood": "hype", "speed": "normal"}))
            for job in list(self.making):
                line, left, due = job
                if due <= self.now:
                    piece = min(left, 0.32)
                    line.pieces.put(self.speech(getattr(line, "at", 0.0), int(piece * RATE)))
                    line.at = getattr(line, "at", 0.0) + piece
                    job[1], job[2] = left - piece, self.now + 0.045
                    if job[1] <= 0:
                        line.whole = True
                        self.making.remove(job)
            self.t.finished(self.now)
            self.t.step(self.now)
            self.loud.append(np.abs(self.mix.pull(RATE // 100)).max() > 0.05)

    def gaps(self, least=0.17, since=0.0):
        on, out, n = "".join("1" if v else "0" for v in self.loud[int(since * 100):]).strip("0"), [], 0
        for c in on:
            if c == "1":
                out += [n / 100] if n else []
                n = 0
            else:
                n += 1
        return [g for g in out if g >= least]  # shorter ones are pauses inside a line


def test_busy_talk_has_only_breaths_between_the_lines(monkeypatch):
    w = World(monkeypatch)
    w.run(60, [(k * 3 + 0.5, gift(k, f"viewer{k}", "Speed Up", "help", coins=150)) for k in range(20)])
    gaps = w.gaps()
    assert len(gaps) >= 8 and max(gaps) < 1.5 and min(gaps) > 0.4, gaps  # shorter ones were heard as rushed


def test_a_storm_of_small_gifts_is_not_talked_about_one_by_one(monkeypatch):
    w = World(monkeypatch)
    w.run(60, [(k * 3 + 0.5, gift(k, f"viewer{k}", coins=5)) for k in range(20)])
    about = [s["about"] for s in w.t.stats]
    assert 1 <= about.count("gift") <= 5 and 2 <= about.count("mess") <= 5, about


def test_an_event_is_louder_than_a_comment_however_softly_the_voice_said_it():
    out = {"text": "a b c", "mood": "hype", "speed": "fast"}
    t = np.arange(RATE) / RATE
    def spoken(form, soft):
        line = Line({"moments": []}, out, situations.LOUD[form])
        line.pieces.put((soft * np.sin(2 * np.pi * 200 * t)).astype(np.float32))
        line.take(), line.level()
        line.pieces.put((soft * np.sin(2 * np.pi * 200 * t)).astype(np.float32))
        line.take()
        assert np.abs(line.sound[:RATE]).max() == pytest.approx(np.abs(line.sound[RATE:]).max(), rel=0.01)  # no jump inside the line
        return np.abs(line.sound).max()
    assert spoken("hurt", 0.05) > 1.25 * spoken("chat", 0.2)


def test_the_event_happens_at_once_and_the_voice_follows(monkeypatch):
    w = World(monkeypatch)
    w.run(12, [(6, gift(7, coins=30))])
    freed = next(t for t, m in w.posts if 7 in m.get("release", ()))
    heard = next(t for t, m in w.said if m["said"]["about"] == "gift")
    assert freed - 6 < 0.1 and heard - freed < 5.5
    assert sum(7 in m.get("release", ()) for _, m in w.posts) == 1


@pytest.mark.parametrize("at", [9.0, 11.0, 13.0, 14.0, 15.5, 17.0, 18.3, 20.0])
def test_a_lost_streak_is_shouted_at_once_and_explained_right_after(monkeypatch, at):
    """However inconvenient the moment is: in the middle of a line, between two lines, or while Luro is writing."""
    w = World(monkeypatch, words=16)
    w.run(at + 8, [(0.2, gift(1)), (at, {"what": "streak over", "levels": 12, "level": 1, "streak": 0, "best": 12, "by": {"user": "mia.plays", "event": "Push"}})])
    after = [(round(t - at, 2), m["said"]["about"]) for t, m in w.said if t >= at]
    assert after[0][1] in ("a shout", "streak over") and after[0][0] < 1.6, after
    told = next(t for t, about in after if about == "streak over")
    assert told < 3.4 and max(w.gaps(since=at)[:2], default=0) < 1.6, (after, w.gaps(since=at))


@pytest.mark.parametrize("at", [3.0, 4.0, 5.2, 6.0, 7.5, 9.3, 14.4])
def test_a_huge_gift_is_screamed_at_soon_even_in_the_middle_of_a_long_line(monkeypatch, at):
    """The line was cut short for it, but the scream still waited until that line would have ended: 6.8 seconds, most of it silence."""
    w = World(monkeypatch, words=26)
    w.run(at + 7, [(0.2, gift(1)), (at, gift(2, user="raincheck", event="Restart Game", coins=1000))])
    told = [round(t - at, 2) for t, m in w.said if t >= at and m["said"]["about"] == "gift"]
    assert told and told[0] < 3.2, (told, [(round(t, 1), m["said"]["about"]) for t, m in w.said])


def test_there_is_a_shout_ready_even_on_a_busy_stream(monkeypatch):
    w = World(monkeypatch)
    w.run(25, [(k * 3 + 0.5, gift(k, f"viewer{k}", coins=5)) for k in range(8)])
    assert w.t.spare and w.t.spare.whole


def test_it_can_be_silent_and_comes_back_by_itself(monkeypatch):
    w = World(monkeypatch)
    w.run(150, [(0.1, gift(1, coins=1))])
    gaps = w.gaps(least=0.7)
    assert len(gaps) >= 5 and 3 < sum(gaps) / len(gaps) < 13 and max(gaps) < 15, gaps
    assert 0.15 < sum(w.loud) / len(w.loud) < 0.6


def test_whoever_sends_or_writes_something_hears_their_name():
    from brain import forgot
    from situations import comments, crowd, gifts, hail, moment, named
    one = dict(what="gift", id=1, user="mia.plays", event="Fog Bank", kind="hinder", coins=10, gift="Rosa", does="Fog hides the garden.", count=1, times=1, level=6, streak=5, best=9, goal={"done": 1, "all": 9, "left": 30})
    two, three = {**one, "id": 2, "user": "big.tony"}, {**one, "id": 3, "user": "lena"}
    assert forgot(gifts([one]), "I cannot see a thing!") == ["Mia"] and forgot(gifts([one]), "Mia, I cannot see a thing!") == []
    assert forgot(gifts([one, two]), "Mia, I cannot see a thing!") == ["Big Tony"]  # two people, two names
    one, two, three = ({**m, "kind": "help"} for m in (one, two, three))
    assert forgot(crowd([one, two, three]), "Tony, what is this!") == [] and len(forgot(crowd([one, two, three]), "What is this!")) == 1
    assert forgot(comments([{"user": "jayden_07", "text": "are you tired"}]), "Never.") == ["Jayden"]
    assert forgot(comments([{"user": "jayden_07", "text": "are you tired"}, {"user": "lena", "text": "hi"}]), "Hi Lena!") == ["Jayden"]
    assert forgot(moment({**one, "what": "streak over", "levels": 7, "by": one}), "No way, it is gone!") == ["Mia"]
    assert forgot(moment({**one, "what": "record"}), "Nobody can beat me!") == []
    assert named("big tony, stop", "Big Tony") and not named("tonight is my night", "Big Tony") and not named("Miami is nice", "Mia")
    assert hail("Yo, what is that?", ["Mia"]) == "Yo Mia, what is that?" and hail("My blower is dead.", ["Mia"]) == "Mia, my blower is dead." and hail("Well, here we go!", ["Mia"]) == "Mia, well, here we go!"
    assert hail("I am walking into every single tree in this garden, bro.", ["Mia", "Lena"]) == "Mia and Lena, I am walking into every single tree in this garden, bro."


def test_events_are_a_reflex_and_not_a_report():
    from brain import deaf, ended, miscounts
    from style import flat, once, punch
    assert punch("No! No! No! No! Chat! It's over. It's game over, guys.") == "No! No! No! No! Chat! It's over. It's game over, guys."
    long = "Bro, bro, bro. Oh my gosh. Mods, ban this guy. He seriously needs to be banned. Why would this guy do this, bro? We were so close."
    assert punch(long) == "Bro, bro, bro. Oh my gosh. Mods, ban this guy. He seriously needs to be banned."
    assert len(punch("Oh wow, thank you for the lion, I am totally not grateful for that at all, matter of fact, take it back, I do not want it").split()) <= 18
    assert flat("Big Tony, thank you for the sunglasses, but you put me in a jail...") and not flat("Tony, Tony, why?") and not flat("Chat, look at him.") and not flat("No way!")
    assert once("Bro, bro, bro, stop, stop it") == "bro stop it"
    assert ended("Mia, take it back! But, but, you know") == "Mia, take it back!" and ended("Oh no") == "Oh no"
    assert miscounts("Six events at once!", "4 events hit you") == 1 and miscounts("Four events at once!", "4 events hit you") == 0
    assert deaf("Call for the mods to get rid of them, as a joke.", "Mia, stop!") == 2 and deaf("Call for the mods to get rid of them, as a joke.", "Mods, get Mia out of here!") == 0
    assert deaf("Tell them to take it back, more than once.", "Take it back, take it back!") == 0 and deaf(None, "Hey.") == 0
    d = director()
    d.hear(gift(1), 0)
    assert d.choose(0.1, calm=False)["form"] in situations.EVENTS and "chat" not in situations.EVENTS


def test_luro_is_told_what_an_event_does_to_the_streamer():
    trees = {**gift(1), "event": "Shake Trees", "kind": "hinder", "does": "That share of the trees, nearest first, shakes down extra leaves."}
    told = situations.gifts([trees])
    assert told["user"] == "Mia" and "shook the trees" in told["message"] and "Shake Trees" not in told["message"] and "nearest" not in told["message"]
    assert not {"are", "all", "their"} & told["topic"]
    assert "the sky falls down" in situations.did({"event": "Something New", "does": "The sky falls down."}).lower()
    assert "in a row" not in situations.moment({"what": "level", "level": 1, "streak": 1})["message"]


def test_no_talk_like_an_assistant_and_no_claim_to_be_a_person():
    from limits import CLAIMS, MACHINE
    assert MACHINE.search("Because I don't have a physical body.") and MACHINE.search("I am a digital entity, Sunny.") and CLAIMS.search("I'm just a person, bro.")
    from brain import CAUGHT
    from limits import DENIES
    for lie in ("I'm not AI, bro!", "AI? No I'm not, you're crazy!", "I ain't no bot", "There's no AI here", "I'm human, dude", "That's a real human voice, bro"):
        assert CLAIMS.search(lie) or DENIES.search(lie), lie
    for asked, _, said in CAUGHT:
        assert asks_if_real(asked) and not CLAIMS.search(said) and not DENIES.search(said) and allowed(said), said
    assert asks_if_real("ai voice lol") and asks_if_real("ur a robot") and not asks_if_real("bots in chat") and not asks_if_real("what's your real name")
    assert not MACHINE.search("My body hurts, bro.") and not CLAIMS.search("I'm the goat, chat.")


def test_jokes_stop_before_threats_and_numbers_are_the_right_ones():
    from brain import miscounts
    from limits import allowed
    assert not allowed("Shredder's gone, Big Tony, I'm gonna beat you up!") and not allowed("I will punch you, bro.")
    assert allowed("I'm gonna beat you, Tony, just watch!") and allowed("That hit me right in the middle.") and allowed("You hit me again, Mia!")
    scene = "4 events hit you at the same time, from Mia.\n[You are on level 6 with 5 in a row.]"
    assert miscounts("Five things at once!", scene) == 1 and miscounts("Four things at once!", scene) == 0 and miscounts("I had five in a row!", scene) == 0
    assert situations.gifts([gift(1, event="Leaf Vacuum", kind="help")])["kind"] == "good moment" and situations.gifts([gift(1)])["kind"] == "bad moment"


def test_a_pile_up_names_what_happened_and_shouts_do_not_drag():
    from brain import steady
    assert steady("No... no... Tony... Stop... I had it...", 1) == "No... no. Tony. Stop. I had it." and steady("No... no", 0) == "No, no"
    told = situations.gifts([gift(1, event="Ride Mower", kind="help", coins=100), gift(2, event="Speed Up", kind="help", coins=5), gift(3, event="Tornado", kind="help", coins=300)])
    assert situations.DID["Tornado"] in told["message"] and situations.DID["Ride Mower"] in told["message"] and situations.DID["Speed Up"] not in told["message"] and "every" not in told["topic"]


def test_an_event_is_never_told_by_its_name():
    """Luro took "Slow Player" and "Dog" for viewers, and thanked them."""
    for event, words in situations.DID.items():
        told = situations.gifts([gift(1, event=event)])
        assert told["message"].startswith(words) and told["user"] == "Mia", event
        assert event.count(" ") == 0 or event not in told["message"], event
    two = situations.gifts([gift(1, event="Jail"), gift(2, event="Dog"), gift(3, event="Fog Bank")])["message"]
    assert two.count("Mia") == 1  # somebody who did two things is named once


def test_every_event_of_every_game_has_words():
    import json, re
    from pathlib import Path
    text = (Path(situations.__file__).parents[1] / "games/play/prices.mjs").read_text(encoding="utf-8")
    events = json.loads(re.search(r"/\*json\*/(\{.*?\n\})", text, re.S)[1])["events"]
    assert not {f"{g}: {e}" for g, some in events.items() for e in some if e not in situations.DID}


def test_nothing_that_luro_is_told_can_be_read_out_as_a_hint():
    ms = [gift(1, coins=500), gift(2, event="Dog"), gift(3, event="Jail")]
    for told in (situations.gifts(ms[:1]), situations.gifts(ms[:2]), situations.gifts(ms), situations.comments([{"user": "lena", "text": "hi"}])):
        assert not any(w in told["note"] for w in ("falls by itself", "Name ", "cocky", "whole mess")), told["note"]


def test_lines_that_say_nothing_or_only_repeat_count_against_themselves():
    from brain import habits, hollow, parrot
    assert hollow("Bro, bro, bro, bro, no, no, no, no.") and hollow("Slow chat chat chat chat chat") and not hollow("No, no, no, not the dog! Rosa, I just made that pile.")
    scene = "Something bad happens in the game, and Bento did it: dropped a giant leaf on your garden."
    assert parrot(scene, "Bento dropped a giant leaf on my garden.") > 1 and parrot(scene, "How am I supposed to move that thing, Bento?") == 0
    assert habits("Seriously, my blower died the third time!", [], scene) >= 4 and habits("My blower died the third time!", [], scene + " It is the third time already.") == 0
    assert habits("Mia made the grass huge.", ["Toast sent a dog, bro."], scene) > habits("Look at this grass, Mia!", ["Toast sent a dog, bro."], scene)


def test_a_line_that_makes_no_sense_is_not_said():
    import re
    from types import SimpleNamespace
    from brain import Brain
    from concurrent.futures import ThreadPoolExecutor
    says = ["The slow player hit me yeah, Mia.", "Why am I so slow, Mia?"]
    made = lambda sense: SimpleNamespace(game=None, prepare=lambda game: None, same_talk=Brain.same_talk, alone=set(), moved=[], both=ThreadPoolExecutor(2), answers=[], shown=[], streaming=[], vocabulary=set(), usual=set(), asked=Brain.asked, is_politics=lambda m: False, beside=lambda s, t: 0, style=Style([]), dice=np.random.default_rng(1),
                                         closest=lambda m: [], go_on=lambda recent, now, near, moods, speeds, most, slot, warmth: {"mood": "hype", "speed": "fast", "text": says[slot], "cut": False}, sense=lambda scene, text: sense[says.index(text)])
    told = situations.gifts([gift(1, event="Slow Player")])
    assert Brain.line(made([-4.0, 6.0]), told)["text"] == says[1]
    assert Brain.line(made([-4.0, -2.0]), told) is None  # a short silence is better than nonsense


def test_a_small_gift_or_a_comment_does_not_wait_behind_a_hello_or_talk_about_nothing(monkeypatch):
    now = {"what": "now", "game": "dropper", "level": 5, "streak": 4, "best": 60, "goal": 10, "viewers": 2}
    said = lambda w, about: [t for t, m in w.said if m.get("said", {}).get("about") == about]
    for at in np.arange(14, 34, 1.7):  # at any moment of a silence, with something in hand that waits for its end
        for what, about in ((gift(1, coins=1), "gift"), ({"what": "chat", "user": "kai", "text": "nice run"}, "chat")):
            w = World(monkeypatch)
            w.run(at + 12, [(0.1, now), (at, what)])
            assert said(w, about) and said(w, about)[0] - at < 7.5, (at, about, w.said)
    w = World(monkeypatch)
    w.run(30, [(0.1, now), (6.0, {"what": "join", "user": "Lena", "viewers": 2}), (6.4, gift(1, coins=1))])
    assert said(w, "gift")[0] < said(w, "join")[0] < 25  # and the hello still comes


def test_only_what_belongs_to_the_same_talk_is_in_front_of_a_line():
    from brain import Brain
    at = talker.time.time()
    r = [{"now": "Posty says: watch out", "text": "Out of what?", "at": at - 400}, {"now": "Posty says: games frozen", "text": "It is moving here.", "at": at - 60},
         {"now": "You talk while you play. Dare chat.", "text": "Come on, chat!", "at": at - 5}]
    assert Brain.same_talk({"kind": "chat", "user": "Posty", "message": "ayo?"}, r) == r[1:]  # with them, and what they just heard
    assert Brain.same_talk({"kind": "chat", "user": "Lena", "message": "hi"}, r) == r[2:] and Brain.same_talk({"kind": "chat", "user": "Lena", "message": "hi"}, r[:2]) == []
    assert Brain.same_talk({"kind": "quiet", "message": "Dare chat."}, r) == [] and Brain.same_talk({"kind": "join", "message": "Kai just started watching."}, r) == []
    assert Brain.same_talk({"kind": "bad moment", "message": "fell"}, r) == r[2:] and Brain.same_talk({"kind": "bad moment", "message": "fell"}, r[:2]) == []


def test_an_answer_to_his_own_question_is_heard_as_one():
    from brain import Brain
    at = talker.time.time()
    r = [{"now": "You talk while you play. Posty is watching.", "text": "Posty, you're watching right now. What are you eating?", "at": at - 30}]
    chat = lambda text, who="Posty": {"kind": "chat", "user": who, "message": text}
    assert Brain.asked(chat("nothing"), r) == "What are you eating?" and Brain.same_talk(chat("nothing"), r) == r
    assert Brain.asked(chat("nothing", "Lena"), r) == Brain.asked(chat("what?"), r) == Brain.asked(chat("why do you ask"), r) == ""
    assert Brain.asked(chat("nice"), [*r, {"now": "Posty says: nothing", "text": "Nothing? Go get a snack, Posty.", "at": at - 5}]) == ""  # that was answered already
    assert Brain.asked(chat("nothing"), [{**r[0], "at": at - 400}]) == ""


def test_a_conversation_goes_on_and_ideas_do_not_come_round(monkeypatch):
    import random
    clock = [1000.0]
    monkeypatch.setattr(talker.time, "time", lambda: clock[0])
    m, now = Memory(), dict(streak=4, best=60, level=5, goal=10, name="Candy Rush")
    m.chat("Posty", "i am eating pizza", "Pizza? Save me a slice, Posty.")
    clock[0] += 60
    first = [situations.quiet(now, "dropper", m, random.Random(1), small=True) for _ in range(2)]
    assert "eating pizza" in first[0]["message"] and first[0]["names"] == ["Posty"] and "pizza" not in first[1]["message"]
    m.chat("Posty", "are you a bot", "Beep boop.", open=False)
    clock[0] += 60
    assert "bot" not in situations.quiet(now, "dropper", m, random.Random(1), small=True)["message"]
    m, said, dice = Memory(), [], random.Random(3)
    for k in range(18):  # nine minutes in which nobody writes
        clock[0] += 30
        said.append(situations.quiet({**now, "streak": 4 + k}, "dropper", m, dice, small=True)["message"])
    assert len({"".join(c for c in t if not c.isdigit()) for t in said}) == 18, said
    assert all("right now" in t for t in said if "60" in t), said  # with only the record in front of him, he said that this run is the record


def test_a_number_is_never_read_digit_by_digit():
    from brain import whole_numbers
    told = "Your best ever is 106 levels in a row, and right now you have 27. You are on level 230."
    assert whole_numbers("My record is one zero six levels, and I'm at seven.", told) == "My record is a hundred and six levels, and I'm at seven."
    assert whole_numbers("I hit one-oh-six. One oh six!", told) == "I hit a hundred and six. A hundred and six!"
    assert whole_numbers("I'm not stopping at 106, bro, 106.5 is not a thing.", told) == "I'm not stopping at a hundred and six, bro, 106.5 is not a thing."
    assert whole_numbers("Level two three zero, and two seven in a row.", told).lower() == "level two hundred thirty, and twenty seven in a row."
    for t in ("Call nine one one!", "One two three, go!", "I need one, two more.", "Give me 150 dollars."):
        assert whole_numbers(t, told) == t


def test_a_laugh_is_never_read_out():
    from brain import without_laughs
    assert without_laughs("BWHAHAHAHA! You're trolling me so hard! Posty, you cracked the code!") == "You're trolling me so hard! Posty, you cracked the code!"
    assert without_laughs("Haha, no way, bro.") == "No way, bro." and without_laughs("Ha-ha-ha! ha ha, muahahaha!") == "" == without_laughs("Hehehe.")
    assert without_laughs("You lost, hahaha, and I did not.") == "You lost, and I did not." and without_laughs("I got you! Ahahaha! Try again.") == "I got you! Try again."
    for t in ("Oh my gosh, he has a hat.", "Aha, so that is it!", "Hey, hello, Hannah!", "Lol why? Because I win.", "Who, how, he?", "Alright, uh huh, sure."):
        assert without_laughs(t) == t


def test_a_name_in_a_comment_is_somebody_else():
    from brain import somebody_else
    known = {"nothing", "pizza"}
    assert somebody_else("andres doesnt speak english", known) == "Andres" and somebody_else("Rico is so bad", known) == "Rico"
    assert not any(somebody_else(t, known) for t in ("bro is cooked", "game is frozen", "nothing is real", "you cant win", "music is too loud", "this isnt fun", "what is this"))


def test_nobody_comes_at_the_start_of_a_long_run():
    from brain import untimely
    far, early = "Right now you are on level 91 with 90 levels in a row. Your best is 106.", "Right now you are on level 1 with no levels in a row. Your best is 106."
    assert untimely("You found me right at the start, so you see how I climb back up from nothing.", far) and not untimely("Welcome in! Ninety levels, bro.", far)
    assert not untimely("You came right at the start!", early) and not untimely("right at the start", None)


def test_a_restart_in_the_middle_of_a_stream_forgets_nothing(tmp_path, monkeypatch):
    import random
    m, now = Memory(tmp_path / "viewers.json"), dict(streak=4, best=60, level=5, goal=10)
    first = [situations.quiet(now, "dropper", m, random.Random(i), small=True)["message"] for i in range(6)]
    m.keep([{"now": "a", "mood": "hype", "speed": "fast", "text": "Yo.", "at": 5.0, "sense": np.float32(3)}], {"Lena"}, {"Kai"})
    again = Memory(tmp_path / "viewers.json")
    d = again.back()
    assert d["recent"] == [{"now": "a", "mood": "hype", "speed": "fast", "text": "Yo.", "at": 5.0}] and d["greeted"] == ["Lena"] and d["fans"] == ["Kai"]
    assert not {situations.quiet(now, "dropper", again, random.Random(i), small=True)["message"] for i in range(6)} & set(first)
    later = talker.time.time() + 3600
    monkeypatch.setattr(talker.time, "time", lambda: later)
    assert Memory(tmp_path / "viewers.json").back() == {} == Memory().back()  # another stream starts fresh


def test_a_saying_that_belongs_to_nothing_is_cut_from_the_end():
    from brain import TAIL
    assert TAIL.sub("", "Nobody else touches me. Whatever, whatever, whatever, guys.") == "Nobody else touches me."
    assert TAIL.sub("", "You do you, whatever.") == "You do you, whatever." and TAIL.sub("", "Alright, alright, let's go.") == "Alright, alright, let's go."


def test_phrases_from_ten_minutes_ago_count_as_worn():
    from brain import worn
    before = ["Look at that steering, I'm weaving through those gaps like nobody's business.", *["Nice one."] * 12, "Lena, welcome! Watch me cook this game."]
    assert worn("Bro, I'm weaving through those gaps like nobody's business.", before, "", set()) > 5
    assert worn("Kai, welcome! Now watch me cook this game for you.", before, "", {"welcome", "watch"}) > 2.5 and worn("This tunnel looks like candy.", before, "", {"like", "this"}) == 0


def test_a_memory_is_one_thing_and_comes_up_once():
    import random
    m = Memory()
    m.gift(gift(1, "Posty")), m.gift(gift(2, "Posty")), m.ended("Posty", 106)
    for text in ("watch out", "games frozen"):
        m.chat("Posty", text, "ok")
    assert m.about("Posty", text="ayo?") == m.about("Posty", text="what level is this") == ""
    told = [m.about("Posty", text="we want you to lose") for _ in range(4)]
    assert told[0].count("106") == 1 and "make you lose" in told[1] and told[2:] == ["", ""], told
    assert not any("watch out" in t or "frozen" in t for t in told)  # nobody reads old comments back to somebody
    assert not any(m.somebody(random.Random(i)) and "106" in m.somebody(random.Random(i))[1] for i in range(9))  # and small talk does not start with it again


def test_what_is_in_front_of_every_line_is_read_once_per_game():
    from types import SimpleNamespace
    from brain import Brain
    from concurrent.futures import ThreadPoolExecutor
    asked = []
    b = SimpleNamespace(game=None, ready_for=False, both=ThreadPoolExecutor(2), go_on=lambda recent, now, near, moods, speeds, most, slot: asked.append((b.game, slot, len(near) + len(recent), most)))
    for game in (None, None, "dropper", None, "dropper", "strimmer"):
        Brain.prepare(b, game)
    assert sorted(asked, key=str) == sorted([(g, slot, 0, 1) for g in (None, "dropper", "strimmer") for slot in (0, 1)], key=str)  # at both desks, with nothing that changes behind it


def test_a_disaster_is_yelled_and_not_shrugged_off():
    from brain import limp
    assert limp("It's a nice one, but it's also annoying.") > 4 and limp("Zuzu, no! I just cut all of that, bro!") == 0


def test_things_from_the_other_game_stay_out():
    from brain import mixed_up
    grass = "Something good happens in the game, and Zuzu did it: gave you three strimmers at once."
    assert mixed_up("Three shredders at once, Zuzu!", grass) == 1 and mixed_up("Three strimmers at once, Zuzu!", grass) == 0
    assert mixed_up("I have a shredder at home.", "Lena says: hi") == 0


def test_an_answer_says_what_the_comment_was():
    from brain import picks_up, unanswered
    asked = "would you rather talk to animals or speak every language"
    assert picks_up(asked, "Talk to animals? Animals, Ty Guy, easy.") and not picks_up(asked, "Nah, Ty Guy, I'm winning this.")
    assert unanswered("skill issue", "Skill issue? Lena, be quiet.", "Lena") == 0
    assert unanswered("skill issue", "Lena said skill issue, and she's right.", "Lena") >= 4  # about her instead of to her


def test_a_comment_is_turned_around():
    from brain import turned
    assert turned("you are the best", "You are the best? Thanks, Mo.") and not turned("you are the best", "I'm the best? I know, Mo.")
    assert turned("ur too slow", "Your too slow? Come on.") and not turned("what did i miss", "What did you miss? Everything.")


def test_comments_that_wait_together_are_answered_one_by_one():
    from types import SimpleNamespace
    from brain import Brain
    asked = []
    def line(s, recent, about, tries):
        asked.append((s["user"], s["message"], len(recent), about)); return {"text": f"To {s['user']}.", "mood": "chill", "speed": "fast"}
    two = [dict(what="chat", user="Lena", text="w stream"), dict(what="chat", user="Marcus", text="skill issue")]
    out = Brain.lines(SimpleNamespace(line=line), {**situations.comments(two), "moments": two}, [], lambda u, gift=False, text="": f"knows {u}")
    assert out["text"] == "To Lena. To Marcus." and [a[0] for a in asked] == ["Lena", "Marcus"]
    assert [a[2] for a in asked] == [0, 1] and asked[1][3] == "knows Marcus"  # the second answer knows the first


def test_quiet_moments_use_what_the_owner_thinks_and_not_one_opinion_twice():
    now, memory, dice = dict(streak=3, best=9, level=4, goal=dict(done=10, all=100)), Memory(), random.Random(2)
    mine = [("is water wet", "No, it can't get wet."), ("pc or console", "PC, always.")]
    said = [situations.quiet(now, "strimmer", memory, dice, mine)["message"] for _ in range(25)]
    assert [sum(q in m for m in said) for q, _ in mine] == [1, 1] and not any("from your day" in m for m in said)


def test_a_topic_is_named_and_gets_an_opinion():
    from brain import Brain
    s = situations.quiet(dict(streak=3, best=9, level=4, goal=dict(done=10, all=100)), "strimmer", Memory(), random.Random(0), [("is a hotdog a sandwich", "More like a sub.")] )
    s = s if s["topic"] else {**s, "topic": ["hotdo", "sandw"]}
    assert Brain.beside(s, "Is a hotdog a sandwich?") >= 3 and Brain.beside(s, "Totally fine, I do that all the time, chat, every day.") >= 3
    assert Brain.beside(s, "Is a hotdog a sandwich? No, chat, that's a sub, the bread is connected.") == 0


def test_the_list_of_topics_is_read(tmp_path):
    f = tmp_path / "topics.txt"; f.write_text("# a note | not a topic\nis water wet | no, never\nnothing\n | empty\n", encoding="utf-8")
    assert situations.topics(f) == [("is water wet", "no, never")] and situations.topics(tmp_path / "none.txt") == []


def test_comments_without_content_are_left_alone():
    from situations import says_nothing
    for text in ("yes it is", "Ye it is", "there u go", "i seent it", "no its not", "it was me lol"):
        assert says_nothing(text), text
    for text in ("what is this", "you got this", "you are bad", "are you okay", "i love you", "how are you", "gg", "is this real", "why did you do that", "i just got here", "nice pile", "where are you from"):
        assert not says_nothing(text), text


def test_the_name_comes_after_an_answer_and_before_a_shout():
    from situations import hail
    assert hail("Yes, it is. Matter of fact, I love it.", ["Moth Man"], True) == "Yes, it is, Moth Man. Matter of fact, I love it."
    assert hail("My lawyer? I am in a garden.", ["Mia"], True) == "My lawyer, Mia? I am in a garden."


def test_every_event_has_lines_and_a_big_gift_that_hurts_gets_a_thank_you():
    from demos import LINES
    from limits import allowed
    from situations import BIG, DID
    from brain import THANKS
    for event in DID:
        assert sum(d["about"] == event and not d.get("big") for d in LINES) >= 2, event
    assert all(allowed(d["said"]) and "{" not in d["said"] for d in LINES)
    big = [d for d in LINES if d.get("big")]
    assert len(big) >= 15 and all(THANKS.search(d["said"]) and d["message"].endswith(f"[{BIG}]") for d in big)


def test_the_first_tornado_is_not_another_one():
    from brain import Brain
    from situations import gifts
    first, second = (gifts([dict(user="mia", event="Leaf Tornado", kind="hinder", coins=30, count=1, times=n, gift="Rose", does="")]) for n in (1, 2))
    assert Brain.beside(first, "Oh no, another tornado! Mia, my pile!") > Brain.beside(first, "Oh no, a tornado! Mia, my pile!")
    assert Brain.beside(second, "Oh no, another tornado! Mia, my pile!") == Brain.beside(second, "Oh no, a tornado! Mia, my pile!")


def test_a_bad_username_is_never_read_out():
    from situations import called

    for name in ("big_retard_99", "r3tard", "theretardguy", "RETARD.x", "r.e.t.a.r.d", "kys_now", "k.y.s"):
        assert called(name) == "Mystery Guest", name
    for name, said in (("jayden_07", "Jayden"), ("moth.king", "Moth King"), ("spicyramen", "Spicyramen"), ("grape_soda", "Grape Soda")):
        assert called(name) == said


def test_help_is_told_as_help_and_not_blamed():
    from brain import ungrateful
    help = [gift(1, "ana", "Riding Mower", "help"), gift(2, "rob", "Tornado", "help"), gift(3, "kit", "Speed Up", "help")]
    s = situations.crowd(help)
    assert s["kind"] == "good moment" and s["thanks"] and s["message"].startswith("3 good things happen for you")
    assert ungrateful("good moment", "A tornado and a mower are hitting me at the same time, stop it!") > 0
    assert ungrateful("good moment", "A mower? Ana, you are the goat, look at this grass go!") == 0
    assert ungrateful("bad moment", "Why would you do that, stop it!") == 0


@pytest.mark.parametrize("wide", [2, 3, 4])
def test_how_loud_a_mood_is_comes_out_the_same_for_every_kind_of_recording(tmp_path, wide):
    import wave
    from talker import loudness
    (tmp_path / "lines").mkdir()
    for i in range(10):
        loud, n = i % 2, 48000 + i  # an odd number of samples, too: with 24 bits this once stopped the talker
        x = np.sin(np.arange(n) / 20) * (0.4 if loud else 0.2)
        raw = (x * (2 ** (8 * wide - 1) - 1)).astype("<i8").reshape(-1, 1).view(np.uint8)[:, :wide].tobytes()
        with wave.open(str(tmp_path / f"lines/{i}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(wide), w.setframerate(96000), w.writeframes(raw)
        (tmp_path / f"lines/{i}.json").write_text(json.dumps({"status": "kept", "groups": ["voice-hype" if loud else "voice-chill"]}), encoding="utf-8")
    got = loudness(tmp_path)
    assert 20 * np.log10(got["hype"] / got["chill"]) == pytest.approx(6, abs=0.3)


def test_jokes_for_those_who_say_ai_are_remembered_and_never_deny_it(tmp_path):
    from brain import CAUGHT, IDEAS, Brain, gags
    from types import SimpleNamespace
    b = SimpleNamespace(jokes=[], joke_file=tmp_path / "jokes.json")
    for i in range(70):
        Brain.joked(b, IDEAS[i % len(IDEAS)], f"joke {i}")
    kept = json.loads(b.joke_file.read_text(encoding="utf-8"))
    assert len(kept) == 60 and kept[-1]["said"] == "joke 69"
    assert gags("Beep boop, my circuits hurt") == {"beep", "boop", "circuit"} and not gags("Bro, watch this level.")
    assert len({c[2] for c in CAUGHT}) == len(CAUGHT) and len(set(IDEAS)) == len(IDEAS) >= 12
