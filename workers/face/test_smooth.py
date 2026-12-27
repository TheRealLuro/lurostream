import pathlib, sys

import numpy as np
import pytest

pytest.importorskip("cv2")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import smooth


def changes(kept, rng):
    """How much each picture of a 60-a-second recording differs from the one before, when only the pictures in kept are new."""
    d = rng.uniform(0.4, 0.7, len(kept))
    d[kept] = rng.uniform(2, 5, kept.sum())
    return d[1:]


def test_repeats_of_a_30_a_second_webcam_are_found():
    rng = np.random.default_rng(1)
    kept = np.arange(600) % 2 == 0
    assert (smooth.fresh(changes(kept, rng)) == kept).mean() > 0.98


def test_a_recording_without_repeats_keeps_every_picture():
    rng = np.random.default_rng(2)
    assert smooth.fresh(rng.uniform(2, 2.4, 300)).mean() > 0.98


def test_a_picture_between_two_others_shows_the_thing_half_way():
    a, b = (np.full((smooth.H, smooth.W, 3), 60, np.uint8) for _ in range(2))
    rng = np.random.default_rng(3)
    patch = np.kron(rng.integers(90, 250, (20, 20, 3)), np.ones((10, 10, 1))).astype(np.uint8)
    a[400:600, 800:1000] = patch
    b[400:600, 816:1016] = patch
    import cv2
    half = smooth.between(a, b, 0.5, lambda: cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM))
    off = lambda x: np.abs(half[420:580, 840:980].astype(int) - np.pad(patch, ((0, 0), (0, 40), (0, 0)))[20:180, 840 - 800 - x:980 - 800 - x]).mean()
    assert min(range(0, 17), key=off) in (7, 8, 9)


def test_the_picture_itself_is_used_when_the_moment_fits():
    a, b = np.zeros((smooth.H, smooth.W, 3), np.uint8), np.full((smooth.H, smooth.W, 3), 9, np.uint8)
    assert smooth.between(a, b, 0.01, None) is a and smooth.between(a, b, 0.99, None) is b


def test_a_slow_and_uneven_recording_keeps_its_real_speed(tmp_path):
    """In a dim room the webcam sends about 21 a second at uneven times. A bar that moves 200 dots a second has to do so afterwards too."""
    import subprocess, cv2
    rng = np.random.default_rng(4); w, h = 480, 270
    t = np.cumsum(rng.choice([31, 48, 64], 64, p=[.3, .5, .2]))+150
    names = []
    for k, v in enumerate(t):
        row = np.exp(-((np.arange(w)-60-.05*v*2)/12.)**2)*200+20
        cv2.imwrite(str(tmp_path/f"{k}.png"), np.tile(row, (h, 1)).astype(np.uint8))
        names.append(f"file {k}.png\noption framerate 1000\nduration {(t[k+1]-v if k+1 < len(t) else 48)/1000:.3f}\n")
    (tmp_path/"list.txt").write_text("".join(names))
    subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp_path/"list.txt"), "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-qp", "5", str(tmp_path/"in.mkv")], check=True)
    got = smooth.moments(str(tmp_path/"in.mkv"))
    assert np.allclose(np.diff(got)*1000, np.diff(t), atol=1.1)
    smooth.main(str(tmp_path/"in.mkv"), str(tmp_path/"out.mp4"), "iw:ih:0:0")
    c = cv2.VideoCapture(str(tmp_path/"out.mp4")); x = []
    while (r := c.read())[0]:
        row = r[1][540, :, 0].astype(float); row = np.clip(row-60, 0, None); x.append((row*np.arange(len(row))).sum()/row.sum()/4)
    step = np.diff(x)[2:-3]
    assert abs(step.mean()-4) < .15 and step.std() < 1.2, (step.mean(), step.std())
