# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "mediapipe==0.10.*"]
# ///
"""Compares the mouth in a finished video with the owner's real mouth saying the same thing.
score.py <video> <first picture of the line> <real clip measurements .npz> <first real picture> <pictures>; also counts broken pictures."""
import sys, cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
video, a, real, b, n = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
d = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path="models/mediapipe/face_landmarker.task"), num_faces=1, running_mode=vision.RunningMode.VIDEO))
c = cv2.VideoCapture(video); G, i, broken = [], 0, 0
gap = lambda m: np.linalg.norm(m[13]-m[14])/np.linalg.norm(m[10]-m[152])
while (r := c.read())[0]:
    f = cv2.cvtColor(r[1], cv2.COLOR_BGR2RGB); h, w = f.shape[:2]; q = d.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=f), i*40).face_landmarks; i += 1
    if not q: broken += 1; G.append(G[-1] if G else 0); continue
    G.append(gap(np.array([[p.x*w, p.y*h] for p in q[0]])))
print(f"{i} pictures, {broken} without a face")
if n:
    P = np.load(real)["mp"][:, :, :2]; g = np.array([gap(m) for m in P[b:b+n]]); x = np.array(G[a:a+n]); cc = lambda u, v: float(np.corrcoef(u, v)[0, 1])
    lag = {L: round(cc(x[8+L:n-8+L], g[8:n-8]), 2) for L in range(-6, 7)}; best = max(lag, key=lag.get); print("follows the real mouth, by pictures of delay:", lag, "| best at", best, "| size", round(float(x.std()/g.std()), 2), "| wide open 95%:", round(float(np.percentile(x, 95)), 3), "real", round(float(np.percentile(g, 95)), 3))
