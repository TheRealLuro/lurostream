import functools, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fit

fit.WIDE = 48  # quick to learn, and enough for a made-up owner

rng = np.random.default_rng(3)
HOW = rng.normal(size=(20, 18)) * 0.02


I, O = np.arange(18), np.arange(18, 63)
more = np.random.default_rng(4)
LINK = more.normal(size=(63, 63)) * 0.1


def clip(n):
    """A made-up owner whose mesh controls follow what is heard, two pictures later, and whose mouth opens with the first lip number."""
    hear = np.repeat(rng.normal(size=(n // 4 + 1, 20)), 4, 0)[:n]
    real = np.zeros((n, 63))
    real[:, I] = np.roll(hear, 2, 0) @ HOW
    real[:, O] = real[:, I[:1]] * 0.5 + more.normal(size=(n, 45)) * 0.01
    return {"hear": hear, "real": real, "exp": real @ LINK + 0.2, "gap": np.maximum(0, 0.05 + real[:, 0])}


@functools.cache
def learnt():
    D = {n: clip(900) for n in "abc"}
    return D, fit.learn(D, {n: np.ones(900, bool) for n in D}, ["a", "b"], I, steps=400, seeds=1)


def test_the_mouth_follows_a_clip_it_never_saw():
    D, M = learnt()
    got = fit.use(M["open"], fit.say(M, D["c"]["hear"]))[:, 0]
    assert fit.corr(got, D["c"]["gap"]) > 0.85  # the true controls reach 0.92; without fit.widen it is 0.83


def test_the_mouth_shuts_when_the_owners_does():
    D, M = learnt()
    shut = D["c"]["gap"] < 0.005
    got = fit.use(M["open"], fit.say(M, D["c"]["hear"]))[:, 0]
    assert shut.mean() > 0.1
    assert (got[shut] < 0.02).mean() > 0.8
    assert abs((got < 0.02).mean() - (D["c"]["gap"] < 0.02).mean()) < 0.1


def test_the_late_picture_of_the_clips_is_moved_back_to_its_sound(tmp_path):
    n, late = 200, fit.BEHIND
    hear, mouth = rng.normal(size=(n, 20)), np.zeros((n, 4))
    mouth[late:] = hear[:-late, :4]
    np.savez(tmp_path / "lips.npz", a_hear=hear, a_real=mouth, a_gap=mouth[:, 0])
    np.savez(tmp_path / "mesh.npz", a_face=mouth)
    D, ok = fit.read(tmp_path / "lips.npz", tmp_path / "mesh.npz")
    assert np.allclose(D["a"]["hear"][:, :4], D["a"]["real"])
    assert len(ok["a"]) == len(D["a"]["gap"]) == n - late


def test_how_late_a_camera_is_shows_in_the_sound():
    talk = np.convolve(rng.random(3000) < 0.03, np.hanning(24), "same")
    for pictures in (1, 3):
        late = np.r_[np.zeros(4 * pictures), talk][:3000]
        assert fit.delay([(20 * np.log10(talk + 0.01), late)]) == pictures


def test_the_mouth_never_goes_far_beyond_the_owners_own():
    D, M = learnt()
    got = fit.say(M, D["c"]["hear"] * 50)
    assert (got >= M["lo"] - 1e-6).all() and (got <= M["hi"] + 1e-6).all()


def test_later_sound_does_not_change_what_was_already_certain():
    D, M = learnt()
    hear = D["c"]["hear"]
    early, late = fit.say(M, hear[:100]), fit.say(M, hear[:200])
    assert np.allclose(early[: 100 - fit.LATER], late[: 100 - fit.LATER], atol=1e-5)


def test_a_mood_stops_where_the_owners_own_face_stops():
    real = rng.normal(size=(500, 63)) * 0.01
    M = fit.known(real, [real[0]], I)
    calm, huge = real.mean(0), np.ones(63) * 0.5
    a = fit.room(M, calm, huge)
    assert 0 < a < 0.2 and abs(fit.far(M, calm + a * huge) / M["face_far"] - 1) < 1e-3
    assert fit.room(M, calm, huge * 1e-4) == 1
    assert fit.room(M, calm + huge, huge) == 0


def test_a_mood_leaves_the_opening_of_the_mouth_to_the_voice():
    D, M = learnt()
    real = np.concatenate([D[n]["real"] for n in "abc"])
    M = M | fit.known(real, [real[0]], I)
    mood = (real[real[:, 0].argmax()] - real.mean(0)).astype(np.float32)
    opens = lambda m: (fit.use(M["open"], m[None, I]) - fit.use(M["open"], 0 * m[None, I]))[0, 0]
    assert abs(opens(fit.talking(M, mood)) / opens(mood) - 0.25) < 0.02
    assert (fit.talking(M, mood)[O] == mood[O]).all()


def test_the_mesh_steers_the_drawn_face():
    D, M = learnt()
    assert np.allclose(fit.use(M["link"], D["c"]["real"]), D["c"]["exp"], atol=0.02)
