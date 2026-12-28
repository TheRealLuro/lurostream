import json

import pytest

import friend
import lingo
import style


@pytest.fixture(autouse=True)
def same_sayings():
    before = dict(style.SAYINGS)
    yield
    style.SAYINGS.clear()
    style.SAYINGS.update(before)


def test_topics_bring_out_every_mood_and_ask_nothing_private():
    all = friend.topics()
    assert len(all) >= 60 and len({t for _, t in all}) == len(all)
    assert {m for m, _ in all} == {"chill", "hype", "laughing", "annoyed", "sarcastic", "shocked", "serious"}
    assert not [t for _, t in all if friend.PRIVATE.search(t) or not friend.allowed(t)]
    assert not [t for _, t in all if set(style.words(t)) & (style.SLANG - {"crazy", "man", "guys", "dog", "laughing", "drive", "dope"})]  # the words have to come from the owner


def test_a_talk_follows_up_and_then_moves_on():
    f = friend.Friend(["ana", "rob"], [], lambda m, most: "wait, a taco did that? how", 1)
    first = f.open()
    long = "So this one time I was driving home and there was a goat on the road, bro."
    said = [f.answer(long) for _ in range(9)]
    assert said[0]["say"] == "wait, a taco did that? how" and said[0]["user"] == first["user"]
    assert any(s["user"] != first["user"] for s in said)  # another topic with somebody else
    assert len({s["mood"] for s in said}) > 1


def test_it_goes_on_without_a_language_model_and_never_says_the_same_twice_in_a_talk():
    f = friend.Friend(["ana"], [], None, 2)
    f.open()
    f.until = 99
    said = [f.answer("yes that is what happened to me on that day")["say"] for _ in range(8)]
    assert len(set(said)) == 8 and set(said) <= set(friend.PLAIN)


def test_topics_that_were_answered_do_not_come_back():
    had = [t for _, t in friend.topics()][:-3]
    f = friend.Friend(["ana"], had, None, 3)
    assert not {f.open()["say"] for _ in range(3)} & set(had)
    assert f.open()["say"]  # all are used up, so it starts over


def test_bad_replies_are_thrown_away():
    replies = iter(["what is your real name", "you're rambling again", "where do you live", "okay but who paid for the goat"])
    f = friend.Friend(["ana"], [], lambda m, most: next(replies), 4)
    f.open()
    assert f.answer("I bought a goat once and it ate my shoes")["say"] == "okay but who paid for the goat"
    assert friend.tidy('*laughs* "wait, what?" 😂 [tease them]\nmore') == "wait, what?"


def test_again_takes_the_answer_back():
    f = friend.Friend(["ana"], [], lambda m, most: "and then what did the goat do", 5)
    first = f.open()
    f.answer("There was a goat on the road and it looked at me")
    assert f.again()["say"] == first["say"] and f.answers() == 0
    f.until = 1
    assert f.answer("There was a goat on the road and it looked at me")["user"] == first["user"]  # with only one friend
    assert f.again()["say"] == first["say"]  # also when it had moved on to another topic


def test_new_sayings_are_found_and_used(tmp_path):
    said = ["Bro, that's on my mama, I saw it.", "On my mama, it was huge.", "No, on my mama, bro, listen.", "I went to the store and it was closed.", "I went to the store again.", "I went to the store, you know what?"]
    asked = []
    ask = lambda before, q: asked.append(q) or (3 if "mama" in q else -3)
    got = lingo.update(tmp_path, said, ask)
    assert got == {"on my mama": 3}
    assert not any("you know" in q for q in asked)  # known already
    n = len(asked)
    assert lingo.update(tmp_path, said, ask) == got and len(asked) == n  # nothing is asked twice
    assert lingo.counted(said, got) == {"on my mama": 3, "you know what": 1}
    lingo.learn(got)
    assert "on my mama" in style.said_in("That is crazy, on my mama.", style.SAYINGS)
    s = style.Style([dict(said=t, kind="chat") for t in said])
    assert "on my mama" in s.rates["chat"]


def test_pieces_of_a_sentence_are_no_sayings():
    texts = ["you know what I went for the", "you know what I said for the", "you know what I did for the", "you know what I saw for the"]
    assert not {"for the", "know what", "what i", "know what i"} & set(lingo.candidates(texts))
    assert lingo.trimmed({"all that matters": 3, "that's all that matters": 3, "matters": 9}) == {"that's all that matters": 3, "matters": 9}


def test_answers_of_a_talk_reach_luro(tmp_path):
    from corpus import build, situation
    (tmp_path / "lines").mkdir()
    (tmp_path / "lines/a.json").write_text(json.dumps(dict(id="a", status="kept", groups=["voice-laughing", "reaction-just-talking"], line=dict(text="Bro, no way.", chat_user="ana", chat_message="what happened"))), encoding="utf-8")
    row = build(tmp_path)[0]
    assert (row["kind"], row["mood"], row["said"]) == ("chat", "laughing", "Bro, no way.")


def test_what_was_told_to_a_friend_never_reaches_the_stream():
    import numpy as np
    told = [dict(said="On my mama, my cousin Gary crashed the car.", kind="chat", about="just-talking") for _ in range(4)]
    style.SAYINGS["on my mama"] = r"\bon my mama\b"
    s = style.Style(told)
    hints = {s.flavour("chat", [], np.random.default_rng(k)) for k in range(40)}
    assert any("on my mama" in h for h in hints) and not any("Gary" in h or "cousin" in h for h in hints)
    # Nor does it get into the prompt as an example.
    import inspect

    import brain
    assert 'if a["about"] != PRIVATE' in inspect.getsource(brain.Brain.__init__)


def test_the_friend_drops_a_topic_when_the_owner_has_had_enough():
    for enough in ("I feel like you're not listening, so, next topic, next topic.", "I don't have anything crazy, ask the next question.", "It was annoying. That's it.", "I have no clue, ask me something else."):
        f = friend.Friend(["ana", "rob"], [], lambda m, most: "wait, a taco did that? how", 1)
        first, f.until = f.open(), 99
        assert f.answer(enough)["say"] != "wait, a taco did that? how" and f.answers() == 0, enough
    f = friend.Friend(["ana"], [], lambda m, most: "wait, a taco did that? how", 1)
    f.open(); f.until = 99
    assert f.answer("I got the taco, and that's all that matters to me, bro.")["say"] == "wait, a taco did that? how"
    assert friend.PRIVATE.search("tell me one funny thing you two did") and friend.PRIVATE.search("how is your fiance")


def test_calm_talk_gets_the_owners_ums_and_only_as_often_as_theirs():
    import numpy as np
    calm = "I mean, pizza is better than tacos, because you can share it with everybody."
    never, often = style.Style([dict(said="I like pizza a lot, bro.", kind="chat")] * 5), style.Style([dict(said="Um, I like pizza, um, a lot, so, yeah.", kind="chat")] * 5)
    dice = np.random.default_rng(1)
    assert all(never.loose(calm, [], dice) == calm for _ in range(50))
    trails = style.Style([dict(said="I like pizza a lot, so, yeah.", kind="chat")] * 5)
    made = {of.loose(calm, [], dice) for of in (often, trails) for _ in range(40)}
    assert any("um, " in t.lower() for t in made) and any(t.endswith("So, yeah.") for t in made)
    for t in made:  # nothing else changes
        assert style.UM.sub("", t).lower().replace(", ,", ",").replace("  ", " ").replace("so, yeah.", "").replace(" ", "").replace(",", "") == calm.lower().replace(" ", "").replace(",", ""), t
    assert often.loose(calm, ["Well, um, no."], dice) == calm  # not in every line
