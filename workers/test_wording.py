"""Run: uv run --no-project --with pytest --with numpy pytest workers/test_wording.py"""
import numpy as np
import json

from brain import Brain
from corpus import UNSAFE, build, situation
from wording_score import alike, copied, scores

ME = [f"Yo, yo, {a}? Nah, chat. {b}, that ladder hates me, plain and simple, {c}." for a in ("really", "seriously", "again", "right now")
      for b in ("Look", "Listen", "Oh boy") for c in ("I blame the fish", "what a mess", "new plan, no")]
PLAIN = [f"That is an interesting question about {x}. Thank you for sharing your thoughts with everyone here today!" for x in
         ("games", "food", "music", "sleep", "work", "school", "movies", "sports")]


def test_the_owner_gets_one_and_plain_luro_nothing():
    owner = scores(ME[:8], PLAIN, ME, ME[:8], rounds=40)[0]
    assert owner["all"] > 0.8, owner
    assert scores(PLAIN, PLAIN, ME, ME[:8], rounds=40)[0]["all"] == 0


def test_copying_is_counted_in_words():
    assert copied("Yo, the ladder hates me right now", ["No. The ladder hates me, chat", "right"]) == 4
    assert copied("something else", ["No. The ladder hates me"]) == 0


def test_all_parts_are_shares():
    assert all(0 <= v <= 1 for v in alike(ME[:5], ME[5:]).values())


def test_threats_are_never_examples():
    for bad in ("Find out where she lives", "we take care of her tonight", "I will kill you", "go hurt yourself"):
        assert UNSAFE.search(bad), bad
    for fine in ("I'm dead bro", "that killed me", "you live here now", "take care everyone", "I'd kill for a pizza"):
        assert not UNSAFE.search(fine), fine


def test_the_corpus_uses_the_timed_text_only_while_it_still_fits(tmp_path):
    (tmp_path / "lines").mkdir()
    (tmp_path / "voices/made/v").mkdir(parents=True)
    def line(id, text, groups, status="kept"):
        (tmp_path / f"lines/{id}.json").write_text(json.dumps({"id": id, "status": status, "groups": groups, "line": {
            "text": text, "chat_user": "lunaa", "chat_message": "sent a Rose"}}))
    line("1", "Mind the ladder. One second.", ["voice-hype", "reaction-bad-game-moments"])
    line("2", "I fixed this text.", ["voice-whisper", "reaction-gifts-and-follows"])
    line("3", "Rejected.", ["voice-hype"], "rejected")
    line("4", "Find out where she lives.", ["voice-hype"])
    (tmp_path / "voices/made/v/clips.json").write_text(json.dumps([
        {"id": "1", "text": "Mind the ladder. One second.", "said": "Mind the ladder... One second.", "speed": "fast"},
        {"id": "2", "text": "An older text.", "said": "An older... Text.", "speed": "slow"}]))
    one, two = build(tmp_path)
    assert (one["said"], one["speed"], one["kind"]) == ("Mind the ladder... One second.", "fast", "bad moment")
    assert (two["said"], two["speed"], two["mood"], two["kind"]) == ("I fixed this text.", "normal", "chill", "gift")


class Script(Brain):
    """Luro with its answers written down, to test what is done with them."""

    def __init__(self, answers, says):
        self.answers, self.says, self.prompts = answers, list(says), []

    def always(self, without=()):
        return self.answers

    def similar(self, kind, message, without=(), shown=8, about=None):
        return []

    def is_politics(self, message, without=None):
        return "vote" in message

    def ask(self, messages, seed=None):
        self.prompts.append(json.dumps(messages))
        return {"mood": "hype", "speed": "normal", "text": self.says.pop(0)}


OLD = {"id": "a", "kind": "chat", "user": "x", "message": "timer?", "mood": "annoyed", "speed": "normal", "about": "trolls",
       "said": "Which timer, which timer, there is no timer here, somebody check the clock"}


def test_an_old_answer_is_not_repeated():
    luro = Script([OLD], [OLD["said"], "Boring? You are still watching."])
    assert luro.reply("chat", "sleepyhead", "boring")["text"] == "Boring? You are still watching."
    assert "timer" in luro.prompts[0] and "timer" not in luro.prompts[1]
    assert Script([OLD], [OLD["said"]] * 3).reply("chat", "sleepyhead", "boring")["text"] == "Alright... Moving on."


def test_dodging_politics_may_repeat_and_gifts_get_thanks():
    assert Script([OLD], [OLD["said"]]).reply("chat", "x", "who do you vote for")["text"] == OLD["said"]
    assert Script([OLD], ["A lion? Wow.", "Thank you, mothman!"]).reply("gift", "mothman", "sent a Lion")["text"] == "Thank you, mothman!"
    assert Script([OLD], ["A lion? Wow."] * 3).reply("gift", "mothman", "sent a Lion")["text"] == "A lion? Wow."


def test_threats_are_never_said():
    assert Script([OLD], ["Find out where she lives.", "Mods, a timeout please."]).reply("chat", "x", "you suck")["text"] == "Mods, a timeout please."


def test_luro_reads_what_happened():
    assert situation("chat", "lunaa", "hi") == "lunaa says: hi"
    assert situation("gift", "lunaa", "sent a Rose") == "lunaa sent a Rose"
    assert situation("bad moment", "", "You fell") == "Something bad happens in the game: You fell"
    assert situation("good moment", "lunaa", "healed you") == "Something good happens in the game, and lunaa did it: healed you"


def test_streamer_words_fit_the_moment():
    import streamer as w
    dice = np.random.default_rng(3)
    for word, d in w.WORDS.items():
        assert d["find"].search(d["example"]), word
    bad = [w.offer("bad moment", "Mia made your blade tiny.", [], dice) for _ in range(60)]
    assert any('"nerfed"' in b for b in bad) and not any('"buffed"' in b or '"MVP"' in b for b in bad)  # nobody who hurts you is the MVP
    assert not any('"glazing"' in w.offer("chat", "best game ending ever", [], dice) for _ in range(60))
    assert any('"glazing"' in w.offer("chat", "you are the best", [], dice) for _ in range(60))
    assert not any('"cooked"' in w.offer("bad moment", "It rains.", ["I'm so cooked right now."], dice) for _ in range(60))  # not the same word again and again
    assert w.offer("chat", "hi", [d["example"] for d in list(w.WORDS.values())[-8:]], dice)


def test_streamer_words_are_not_piled_up_or_used_wrong():
    import streamer as w
    assert w.used("They got locked in jail") == set() and w.used("Mia is the best") == set()
    assert w.overdone("bad moment", "I'm so cooked right now.", []) < 0 < w.overdone("bad moment", "I'm cooked, that's rage bait, clip that!", [])
    assert w.overdone("chat", "That's a cap.", []) > 1 and w.overdone("bad moment", "I'm cooked!", ["I'm so cooked."]) > 1


def test_what_is_meant_is_said_twice_in_chat():
    import random
    from types import SimpleNamespace
    from style import Style
    me, always = SimpleNamespace(twice={"chat": 1.0, "bad moment": 1.0}, sayings=set()), random.Random(1)
    assert Style.twice_over(me, "chat", "Summer or winter, Kai? I don't like winter. It's just cold.", [], always, ["Kai"]) == "Summer or winter, Kai? I don't like winter. I don't like winter. It's just cold."
    assert Style.twice_over(me, "bad moment", "Kai took my shield. I don't like that.", [], always, ["Kai"]) == "Kai took my shield. I don't like that."
    me.twice = {}
    assert Style.twice_over(me, "chat", "Winter? I don't like winter.", [], always) == "Winter? I don't like winter."
