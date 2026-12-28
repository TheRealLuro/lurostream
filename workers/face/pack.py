# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless"]
# ///
"""Packs a look for the live picture: the longest good take, every frame as a JPEG in one file, plus what is known about it.
pack.py <out dir> <mesh.npz> <name> <video or png>=<measurements.npz> ..."""
import pathlib, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
KEYS = ("pitch", "yaw", "roll", "t", "exp", "scale", "kp", "M", "mp")
def frames(path):
    import cv2
    if path.endswith(".png"): yield cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR); return
    c = cv2.VideoCapture(path)
    while (r := c.read())[0]: yield r[1]
def usable(P):
    """The longest stretch without hidden faces, leaning away or turning to the side, where a redrawn mouth breaks, and a second from the ends, where the owner reaches for the camera."""
    m = P["mp"]; L = len(m)
    if L == 1: return 0, 1
    bad = np.zeros(L, bool); bad[1:] = np.abs(np.diff(m[:, 13, 1])) < 1e-9; bad = np.convolve(bad, np.ones(9), "same") > 0; bad[:25] = bad[-25:] = True
    tall = np.linalg.norm(m[:, 10, :2]-m[:, 152, :2], axis=1)*np.hypot(P["M"][:, 0, 0], P["M"][:, 1, 0]); tall = np.convolve(np.pad(tall, 12, "edge"), np.ones(25)/25, "valid")/np.median(tall); bad |= (tall < .86) | (tall > 1.22)
    s = np.exp(P["yaw"]-P["yaw"].max(1, keepdims=True)); yaw = s@np.arange(66)/s.sum(1)*3-97.5; bad |= np.convolve(np.abs(yaw-np.median(yaw)) > 16, np.ones(13), "same") > 0
    e = np.flatnonzero(np.diff(np.r_[True, bad, True].astype(int))); a, b = max(zip(e[::2], e[1::2]), key=lambda q: q[1]-q[0]); return int(a), int(b)
if __name__ == "__main__":
    import cv2
    out, mesh, name = pathlib.Path(sys.argv[1]), np.load(sys.argv[2]), sys.argv[3]; out.mkdir(parents=True, exist_ok=True)
    info = {k: [] for k in (*KEYS, "face", "head")}; at, size, run, cuts = [], [], 0, []
    with open(out/f"{name}.frames", "wb") as f, ThreadPoolExecutor(8) as pool:
        jpg = lambda im: cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 95, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])[1].tobytes()
        takes = [(*item.rsplit("=", 1), *usable(np.load(item.rsplit("=", 1)[1]))) for item in sys.argv[4:]]
        for path, npz, a, b in [max(takes, key=lambda q: q[3]-q[2])]:
            P = np.load(npz); print(f"  {pathlib.Path(path).name}: frames {a} to {b} of {len(P['exp'])}")
            for i, im in enumerate(pool.map(jpg, (im for i, im in enumerate(frames(path)) if a <= i < b))): at.append(run); size.append(len(im)); f.write(im); run += len(im)
            cuts.append(b-a)
            for k in KEYS: info[k].append(P[k][a:b])
            n = pathlib.Path(npz).stem; info["face"].append(mesh[n+"_face"][a:b]); T = mesh[n+"_turn"][a:b]; T = np.stack([T[:, 1, 2], T[:, 0, 2], T[:, 0, 1], np.ones(b-a)], 1)
            deg = lambda q: np.exp(q-q.max(1, keepdims=True))@np.arange(66)/np.exp(q-q.max(1, keepdims=True)).sum(1)*3-97.5; Y = np.stack([deg(P[k][a:b]) for k in ("pitch", "yaw", "roll")], 1)
            info["head"].append(T@np.linalg.lstsq(T, Y, rcond=None)[0] if b-a > 50 else Y)                # the mesh's head, in the degrees the drawing understands
    (out/f"{name}.jpg").write_bytes(open(out/f"{name}.frames", "rb").read(size[0]))                # shown before the live picture starts
    np.savez(out/f"{name}.npz", at=np.array(at), size=np.array(size), cuts=np.array(cuts), **{k: np.concatenate(v).astype(np.float32) for k, v in info.items()}); print(name, len(at), "frames,", round(run/1e6), "MB")
