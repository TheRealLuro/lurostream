# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==0.10.*", "numpy", "opencv-contrib-python"]
# ///
"""Runs the face tracker on renders of the plain body model, so each of its points gets a fixed spot on the model's skin."""
import sys, numpy as np, mediapipe as mp, cv2
from mediapipe.tasks.python import BaseOptions as O, vision as v
d = sys.argv[2]; net = v.FaceLandmarker.create_from_options(v.FaceLandmarkerOptions(base_options=O(model_asset_buffer=open(sys.argv[1], "rb").read()), min_face_detection_confidence=.2)); F = np.load(d + "/faces.npy"); hits = {}
for k in range(4):
    r = net.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.imread(f"{d}/r{k}.png")[..., ::-1].copy())); print("view", k, "face found" if r.face_landmarks else "NO FACE")
    if not r.face_landmarks: continue
    p = np.array([(q.x, q.y) for q in r.face_landmarks[0]]); x = np.stack([(p[:, 0] - .5) * 40, (.5 - p[:, 1]) * 40], 1); V = np.load(f"{d}/v{k}.npy"); a, b, c = (V[F[:, i]] for i in range(3)); n = np.cross(b - a, c - a); area = n[:, 2]
    for i, q in enumerate(x):
        e = lambda s, t: (t[:, 0] - s[:, 0]) * (q[1] - s[:, 1]) - (t[:, 1] - s[:, 1]) * (q[0] - s[:, 0])
        w = np.stack([e(b, c), e(c, a), e(a, b)], 1) / (area[:, None] + 1e-12); ok = np.flatnonzero((area > 1e-6) & (w.min(1) > -1e-4))
        if len(ok): z = (w[ok] * np.stack([a[ok, 2], b[ok, 2], c[ok, 2]], 1)).sum(1); j = ok[z.argmax()]; f = n[j, 2] / np.linalg.norm(n[j]); hits.setdefault(i, []).append((f, F[j], w[j]))
V = np.load(d + "/v0.npy"); tri, bary, spread = np.zeros((478, 3), int), np.zeros((478, 3)), np.full(478, 99.)
for i, h in hits.items():
    P = np.array([(V[t] * w[:, None]).sum(0) for _, t, w in h]); f = np.array([x[0] for x in h]); mean = (P * f[:, None]).sum(0) / f.sum(); j = np.linalg.norm(P - mean, axis=1).argmin(); tri[i], bary[i] = h[j][1], h[j][2]; spread[i] = np.linalg.norm(P - mean, axis=1).mean() if len(h) > 1 else 9
print("points placed", len(hits), "| views agree within mm:", (10 * np.percentile(spread[spread < 9], [50, 90])).round(1)); np.savez(d + "/match.npz", tri=tri, bary=bary, spread=spread)
