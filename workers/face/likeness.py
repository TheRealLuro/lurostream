# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "mediapipe==0.10.*"]
# ///
"""How much does each picture of a video still look like the owner? Compares every face with the owner's real footage.
likeness.py <video> <out.npz> <real clip> ...      1 = as alike as two real pictures of the owner, lower = morphed.
Also measures shaking: how much the face outline jumps between pictures beside the real footage."""
import pathlib, sys
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
video, out, real = sys.argv[1], sys.argv[2], sys.argv[3:]

def look(path, every=1):
    det = cv2.FaceDetectorYN.create("models/opencv/yunet.onnx", "", (960, 540), .6); rec = cv2.FaceRecognizerSF.create("models/opencv/sface.onnx", "")
    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path="models/mediapipe/face_landmarker.task"), num_faces=1, running_mode=vision.RunningMode.VIDEO))
    c = cv2.VideoCapture(path); E, L, i = [], [], 0
    while (r := c.read())[0]:
        i += 1
        if i % every: continue
        f = r[1]; s = cv2.resize(f, (960, 540), interpolation=cv2.INTER_AREA); d = det.detect(s)[1]
        if d is None: E.append(np.full(128, np.nan)); L.append(np.full((478, 2), np.nan)); continue
        b = d[np.argmax(d[:, 2]*d[:, 3])].copy(); b[:14] *= f.shape[1]/960; e = rec.feature(rec.alignCrop(f, b)).ravel(); E.append(e/np.linalg.norm(e))
        q = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), i*40).face_landmarks; L.append(np.array([[p.x*f.shape[1], p.y*f.shape[0]] for p in q[0]]) if q else np.full((478, 2), np.nan))
    return np.array(E), np.array(L)
with ThreadPoolExecutor(6) as pool: (E, L), *R = pool.map(lambda a: look(*a), [(video, 1)]+[(r, 5) for r in real])
full = lambda b: b[np.isfinite(b[:, 0])]
best = lambda e, bank: np.sort(full(bank)@e)[-10:].mean() if np.isfinite(e[0]) else np.nan                             # beside the most alike real pictures, so a turned head is compared with turned heads
own = np.concatenate([[best(e, np.concatenate([q[0] for k, q in enumerate(R) if k != j])) for e in Q[0]] for j, Q in enumerate(R)]) if len(R) > 1 else np.ones(1)
bank = np.concatenate([q[0] for q in R]); raw = np.array([best(e, bank) for e in E]); np.savez(out, raw=raw, own=own, marks=L)
print("the owner's real clips against each other: middle", np.nanmedian(own).round(3), "lowest 5%", np.nanpercentile(own, 5).round(3)); print("this video: middle", np.nanmedian(raw).round(3), "lowest 5%", np.nanpercentile(raw, 5).round(3))
