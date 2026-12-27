# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless"]
# ///
"""Cuts a webcam recording to 25 even pictures a second.

The webcam films about 30 pictures a second, uneven, inside a recording of 60. Taking every so-many-th picture of that makes the
picture stand still and then jump. This finds the pictures that are really new, and moves each one to the moment it is needed.

Usage: uv run --script workers/face/smooth.py <recording> <out.mp4> <crop w:h:x:y> [seconds]
"""
import subprocess, sys, json
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
W, H, OUT = 1920, 1080, 25


def fresh(D):
    """D: how much each picture differs from the one before. Repeats differ only by the noise of the recording; new pictures come at least every third time."""
    new = np.zeros(len(D)+1, bool); new[0] = True
    for i in range(1, len(D)+1):
        a = D[max(0, i-8):i+8]; lo, hi = np.percentile(a, 15), np.percentile(a, 85); new[i] = D[i-1] > lo+.35*(hi-lo) if hi > 1.6*lo else True
        if not new[max(0, i-2):i+1].any(): new[i] = True
    for i in range(1, len(new)):                                              # two in a row: one of them is the repeat
        if new[i] and new[i-1] and i+1 < len(new) and not new[i+1] and i > 1 and D[i-1] < .6*D[i-2]: new[i] = False
    return new


def between(a, b, t, dis):
    """The picture at part t of the way from a to b, by moving both along the motion between them."""
    if t < .04: return a
    if t > .96: return b
    small = lambda f: cv2.cvtColor(cv2.resize(f, (W//2, H//2), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY); x, y = small(a), small(b)
    fw, bw = (cv2.resize(cv2.GaussianBlur(dis().calc(p, q, None), (0, 0), 2), (W, H))*2 for p, q in ((x, y), (y, x))); gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    p = cv2.remap(a, gx-t*fw[..., 0], gy-t*fw[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE); q = cv2.remap(b, gx-(1-t)*bw[..., 0], gy-(1-t)*bw[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    near, far = (p, q) if t < .5 else (q, p); k = min(t, 1-t); off = cv2.GaussianBlur(np.abs(p.astype(np.float32)-q).max(2), (0, 0), 3); w = np.clip(1-(off-10)/20, 0, 1)*k      # where the two do not agree, only the nearer one is used: no ghosts
    return np.clip(near*(1-w[..., None])+far*w[..., None], 0, 255).astype(np.uint8)


def moments(src, seconds=None):
    """When each picture was taken, in seconds. The hub's recordings carry the real times, which are not even."""
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time:format=start_time", "-of", "json", src], capture_output=True).stdout)
    t = np.sort([float(p["pts_time"]) for p in d["packets"]])-float(d["format"].get("start_time", 0))
    return t if seconds is None else t[t < seconds]


def main(src, out, crop, seconds=None):
    P = moments(src, seconds); fps = (len(P)-1)/(P[-1]-P[0]); cut = ["-t", str(seconds)] if seconds else []
    small = subprocess.run(["ffmpeg", "-v", "error", *cut, "-i", src, "-vf", f"crop={crop},scale=384:216,format=gray", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True).stdout; g = np.frombuffer(small, np.uint8).reshape(-1, 216, 384)
    D = np.array([np.abs(p.astype(np.int16)-q).mean() for p, q in zip(g[1:], g[:-1])]); new = (fresh(D) if fps > 40 else np.r_[True, D > 0])[:len(P)]; at = np.flatnonzero(new)      # the hub films at the webcam's own speed, where only a lost picture is a repeat
    # the webcam's own clock is even; the recording only noted it to the nearest sixtieth of a second
    K = np.ones(9)/9; true = np.convolve(np.pad(P[at], 4, "reflect", reflect_type="odd"), K, "valid"); true = np.clip(true, P[at]-1/60, P[at]+1/60); true = np.maximum.accumulate(true+np.arange(len(at))*2e-6)
    print(f"{len(new)} pictures at {fps:.0f} a second, {len(at)} really new = {len(at)/len(new)*fps:.1f} a second", flush=True)
    n = int((P[-1]+1/fps)*OUT); need = np.arange(n)/OUT; i = np.clip(np.searchsorted(true, need, "right")-1, 0, len(at)-2); t = np.clip((need-true[i])/(true[i+1]-true[i]), 0, 1)
    r = subprocess.Popen(["ffmpeg", "-v", "error", *cut, "-i", src, "-vf", f"crop={crop},scale={W}:{H}:flags=lanczos", "-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=W*H*3)
    w = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(OUT), "-i", "-", *cut, "-i", src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", out], stdin=subprocess.PIPE)
    dis = lambda: cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); keep, seen, k, jobs = {}, -1, 0, deque(); cv2.setNumThreads(2)
    with ThreadPoolExecutor(6) as pool:
        for m in range(n):
            while seen < at[i[m]+1]:
                b = r.stdout.read(W*H*3); seen += 1
                if len(b) < W*H*3: break
                if new[seen]: keep[seen] = np.frombuffer(b, np.uint8).reshape(H, W, 3)
            for old in [q for q in keep if q < at[i[m]]]: del keep[old]
            a, b = keep[at[i[m]]], keep.get(at[i[m]+1]); jobs.append(pool.submit(between, a, a if b is None else b, float(t[m]), dis))
            if len(jobs) > 12: w.stdin.write(jobs.popleft().result().tobytes())
        for j in jobs: w.stdin.write(j.result().tobytes())
    w.stdin.close(); w.wait(); r.kill(); print("wrote", n, "pictures to", out)


if __name__ == "__main__": main(*sys.argv[1:4], *([float(sys.argv[4])] if len(sys.argv) > 4 else []))
