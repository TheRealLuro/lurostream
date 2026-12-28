"""Run: uv run --no-project --with pytest --with numpy pytest workers/face/test_session.py"""
import json, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import session


def test_measurements_land_on_even_moments_even_when_the_camera_drops_pictures():
    t = np.delete(np.arange(300) / 30, [50, 51, 120, 200])
    Z = session.evened({"a": np.sin(t)[:, None].astype(np.float32), "M": np.stack([t, 2 * t], 1).reshape(-1, 2, 1).astype(np.float32)}, t)
    want = np.arange(len(Z["a"])) / 25
    assert np.abs(Z["a"][:, 0] - np.sin(want)).max() < 0.002
    assert Z["M"].shape == (len(want), 2, 1) and np.allclose(Z["M"][:, 1, 0], 2 * want, atol=1e-3)


def test_uneven_notes_of_an_even_clock_are_straightened():
    true = np.arange(200) / 30
    noted = np.round(true * 60) / 60
    got = session.steady(noted)
    assert np.abs(got - true)[5:-5].max() < 0.006 and (np.diff(got) > 0).all()


def test_the_shirt_comes_from_the_answers_filmed_in_that_session(tmp_path):
    (tmp_path / "lines").mkdir()
    for i, (film, shirt) in enumerate([("a.mkv", "outfit-blacktshirt"), ("a.mkv", "outfit-blacktshirt"), ("b.mkv", "outfit-hoodie"), ("", "outfit-greytshirt")]):
        (tmp_path / f"lines/{i}.json").write_text(json.dumps({"groups": ["voice-chill", shirt], "line": {"filmed": film}}))
    look = lambda n: session.look_of(tmp_path, pathlib.Path(n))
    assert (look("a.mkv"), look("b.mkv"), look("c.mkv")) == ("black", "hoodie", None)
