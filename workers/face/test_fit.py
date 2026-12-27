import pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fit

rng = np.random.default_rng(3)
HOW = rng.normal(size=(20, 18)) * 0.02


def clip(n):
    """A made-up owner whose lips follow what is heard, two pictures later, and whose mouth opens with the first lip number."""
    hear = np.repeat(rng.normal(size=(n // 4 + 1, 20)), 4, 0)[:n]
    real = np.zeros((n, 63))
    real[:, fit.I] = np.roll(hear, 2, 0) @ HOW
    real[:, fit.O] = real[:, fit.I[:1]] * 0.5
    return {"hear": hear, "real": real, "gap": np.maximum(0, 0.05 + real[:, fit.I[0]])}


def learnt():
    D = {n: clip(600) for n in "abc"}
    return D, fit.learn(D, {n: np.ones(600, bool) for n in D}, ["a", "b"])


def test_the_mouth_follows_a_clip_it_never_saw():
    D, M = learnt()
    got = fit.say(M, D["c"]["hear"])[:, 0]
    assert fit.corr(got, D["c"]["real"][:, fit.I[0]]) > 0.9


def test_the_mouth_never_goes_far_beyond_the_owners_own():
    D, M = learnt()
    got = fit.say(M, D["c"]["hear"] * 50)
    assert (got >= M["lo"] - 1e-6).all() and (got <= M["hi"] + 1e-6).all()


def test_later_sound_does_not_change_what_was_already_certain():
    D, M = learnt()
    hear = D["c"]["hear"]
    early, late = fit.say(M, hear[:100]), fit.say(M, hear[:200])
    assert np.allclose(early[: 100 - fit.LATER], late[: 100 - fit.LATER], atol=1e-5)
