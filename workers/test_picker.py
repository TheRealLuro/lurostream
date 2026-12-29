"""uv run --no-project --python 3.12 --with numpy --with pytest pytest workers/test_picker.py -s"""
import json
import math
import zlib

import numpy as np
import picker as P

CHAT = {
    "story": ["what was your worst job {n}", "tell us how you lost that bet {n}", "did you ever get caught lying {n}"],
    "praise": ["great stream today {n}", "love the vibes in here {n}", "this is so cozy {n}"],
    "noise": ["LOL OMG {n}!!!", "HAHA NO WAY {n}!!!", "LMAO WTF {n}!!"],
    "troll": ["you are trash at this {n}", "uninstall the game {n}", "worst streamer ever {n}"],
}
# What this made-up audience really enjoys: extra people who write after an answer.
ENJOYS = {"story": 7.0, "praise": 1.0, "noise": 0.5, "troll": 9.0}


def words(texts):
    """A stand-in for MiniLM: hashed words."""
    v = np.full((len(texts), 256), 1e-6)
    for i, t in enumerate(texts):
        for w in P.WORD.findall(t.lower()):
            v[i, zlib.crc32(w.encode()) % 256] += 1
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def stream(seed, answers=240, true_lag=12.0, choose="picker", lag=10.0, fixed=False):
    """A pretend stream. Returns the picker and how much chat enjoyed each answer."""
    rng = np.random.default_rng(seed)
    p = P.Picker(words, P.Settings(lag=lag), seed=seed)
    sort, late, enjoyed, n, now = {}, [], [], 0, 0.0
    for _ in range(answers):
        pause = rng.uniform(8, 20)
        for at in np.sort(now + rng.uniform(0, pause, rng.poisson(0.65 * pause))):
            n += 1
            k = str(rng.choice(list(CHAT), p=[0.2, 0.35, 0.35, 0.1]))
            sort[str(n)] = k
            late.append(P.Event(str(n), float(at), f"u{rng.integers(150)}", str(rng.choice(CHAT[k])).format(n=n),
                                "troll" if k == "troll" else "chat"))
        now += pause
        late.sort(key=lambda e: e.at)
        while late and late[0].at <= now:
            p.event(late.pop(0))
        if fixed:
            p.settings.lag = lag
        if choose == "picker":
            got = p.pick(now)["id"]
        else:
            batch = p.allowed(now)
            for e in batch:
                e.vec = words([e.text])[0]
            i = int(rng.integers(len(batch))) if choose == "random" else int(P.describe(batch, None)[:, -2].argmax())
            got = batch[i].id
            del p.waiting[got]
            p.answers.append(P.Answer(got, batch[i].user, batch[i].kind, [], 1.0))
        if got is None:
            continue
        p.answered(got, now)
        enjoyed.append(ENJOYS[sort[got]])
        for _ in range(rng.poisson(ENJOYS[sort[got]])):
            n += 1
            sort[str(n)] = "noise"
            late.append(P.Event(str(n), now + true_lag + rng.exponential(3), f"r{n}", f"LOL {n}!"))
    return p, np.array(enjoyed)


def test_it_learns_what_chat_enjoys_and_the_delay_matters():
    late_half = lambda **k: np.mean([stream(s, **k)[1][120:].mean() for s in range(8)])  # noqa: E731
    plain = {"random": late_half(choose="random"), "rule only": late_half(choose="rule")}
    print({k: round(float(v), 2) for k, v in plain.items()})
    for true in (8.0, 14.0, 20.0):
        got, ignored = late_half(true_lag=true), late_half(true_lag=true, lag=0.0, fixed=True)
        print(f"reactions {true:.0f} s late: picker {got:.2f}, picker that ignores the delay {ignored:.2f}")
        assert got > 1.3 * max(plain.values())
        assert got > ignored


def test_the_delay_is_measured():
    for true in (7.0, 12.0, 20.0):
        for seed in range(4):
            p, _ = stream(seed, true_lag=true)
            print(f"true {true:.0f}, measured {p.settings.lag:.0f}")
            assert abs(p.settings.lag - true) <= 2, (true, p.settings.lag)


def test_a_steady_rhythm_does_not_fool_the_measurement():
    rng = np.random.default_rng(0)
    answers = [14.0 * i for i in range(120)]
    chat = list(rng.uniform(0, 1700, 700)) + [a + 7 + rng.exponential(3) for a in answers for _ in range(5)]
    assert abs(P.measure_lag(answers, chat) - 7) <= 2


def test_no_reaction_means_no_measurement():
    rng = np.random.default_rng(0)
    assert P.measure_lag(sorted(rng.uniform(0, 3000, 200)), list(rng.uniform(0, 3000, 3000))) is None


def test_trolls_stay_rare_however_well_they_do():
    p, _ = stream(1)
    kinds = [a.kind for a in p.answers]
    assert all(sum(k in P.RISKY for k in kinds[i:i + 10]) <= 1 for i in range(len(kinds) - 9))
    assert "troll" in kinds


def test_one_person_cannot_take_over():
    p = P.Picker(words, seed=0)
    for i in range(30):
        p.event(P.Event(f"a{i}", float(i) / 10, "spammer", f"answer me {i}"))
    p.event(P.Event("b", 3.0, "other", "hello there"))
    picks = [p.pick(4.0)["id"] for _ in range(5)]
    assert sum(x is not None and x.startswith("a") for x in picks) == 2 and "b" in picks


def test_old_comments_gifts_and_empty_ones_are_not_picked():
    p = P.Picker(words, seed=0)
    p.event(P.Event("old", 0.0, "a", "hello"))
    p.event(P.Event("gift", 50.0, "b", "sent a Galaxy", "gift", 1000))
    p.event(P.Event("emoji", 50.0, "c", "\U0001F525\U0001F525"))
    assert p.pick(60.0) == {"id": None}


def test_reward_counts_people_at_the_right_time_and_caps_gifts():
    s = P.Settings(lag=10, window=20, earnings=0.0)
    chat = [P.Event(str(i), 112 + i / 10, f"u{i}") for i in range(8)]
    one_person = [P.Event(str(i), 112 + i / 10, "same") for i in range(8)]
    assert P.reward(100, None, chat, s) == math.log(9)
    assert P.reward(100, None, one_person, s) == math.log(2)
    assert P.reward(70, None, chat, s) == 0.0                      # it all came after this answer's window
    assert P.reward(100, 103, chat, s) is None                     # the next answer came too soon to tell
    s.earnings = 1.0
    gift = lambda c: P.reward(100, None, [P.Event("g", 115, "u", kind="gift", coins=c)], s)  # noqa: E731
    assert gift(0) == 0
    assert 0 < gift(10) < gift(500) < gift(5000) == 3.0


def test_results_are_remembered(tmp_path):
    log = tmp_path / "picks.jsonl"
    p = P.Picker(words, P.Settings(lag=5), log=log, seed=0)
    for i in range(40):
        p.event(P.Event(str(i), i * 1.0, f"u{i}", f"question number {i}?"))
    got = p.pick(40.0)["id"]
    p.answered(got, 41.0)
    p.pick(80.0)
    assert len(log.read_text().splitlines()) == 1 and json.loads(log.read_text())["lag"] == 5
    again = P.Picker(words, log=log)
    assert again.y == p.y and np.allclose(again.learned().m, p.learned().m)


def judged(rows, least, now=100.0, p=None):
    p = p or P.Picker(words, P.Settings(max_age=30), seed=1)
    for i, (user, text, worth) in enumerate(rows):
        p.event(P.Event(id=f"{now}-{i}", at=now - 1, user=user, text=text, worth=worth))
    return p, p.pick(now, least=least)


def test_only_comments_that_matter_are_answered():
    p, got = judged([("a", "it is", -2.0), ("b", "nice one there", -1.0)], least=0.0)
    assert got["id"] is None and len(p.waiting) == 2  # they stay until they are too old, in case others say the same
    p, got = judged([("a", "it is", -2.0), ("b", "bet you crash before level five", 3.0), ("c", "how tall are you", 0.8)], least=0.0)
    assert got["id"] == "100.0-1"


def test_the_same_question_from_many_people_counts_more_and_is_answered_once():
    many = [(u, "what game is this", -0.4) for u in "abcd"]
    assert judged(many[:1], least=0.5)[1]["id"] is None
    p, got = judged(many, least=0.5)
    assert got["id"] and not p.waiting
    assert judged([("e", "what game is this", 2.0)], 0.5, now=130.0, p=p)[1]["id"] is None  # just answered
    assert judged([("f", "what game is this", 2.0)], 0.5, now=400.0, p=p)[1]["id"]  # minutes later there are new people


def test_a_quiet_chat_gets_more_answers_than_a_busy_one():
    assert P.bar(1) < 0 < P.bar(15) < P.bar(100)
    assert judged([("a", "hi", -4.0)], least=P.bar(1))[1]["id"]  # a small live: nobody is ignored


def test_one_person_alone_in_a_small_live_is_not_ignored_after_a_while():
    from dataclasses import replace
    for patient in (True, False):
        p = None
        got = []
        for i, text in enumerate(("hi", "what game is this", "how old are you", "do you like pizza", "nice shirt", "where are you from", "what is your record")):
            if p is not None:
                p.settings = replace(p.settings, patient=patient, same_person=(5, 8))
            p, g = judged([("a", text, 0.0)], P.bar(1), now=100.0 + 40 * i, p=p)
            got.append(bool(g["id"]))
        assert all(got) == patient, got
