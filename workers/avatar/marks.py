# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "mediapipe==0.10.*"]
# ///
"""Finds the 478 face points in every kept photo, so scan.py can pin the photos to the mesh.
marks.py <work> <face_landmarker.task> <marks.npz>"""
import sys, glob, cv2, numpy as np, mediapipe as mp
from concurrent.futures import ThreadPoolExecutor
W, task, out = sys.argv[1:4]; a = np.load(W + "/fit2.npz"); idx = [i for i in range(len(a["name"])) if a["kind"][i] in ("neutral", "outfit") and a["good"][i]]
V = mp.tasks.vision; opt = lambda: V.FaceLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=open(task, "rb").read()), output_face_blendshapes=True, output_facial_transformation_matrixes=True)
def run(ch):
    r = []
    with V.FaceLandmarker.create_from_options(opt()) as L:
        for i in ch:
            im = cv2.imdecode(np.fromfile(str(a["name"][i]), np.uint8), cv2.IMREAD_COLOR); h, w = im.shape[:2]; k = 0 if h > w else w // 5; sub = np.ascontiguousarray(im[:, k:][:, :, ::-1]); f = L.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=sub))
            if not f.face_landmarks: continue
            q = np.array([[p.x * sub.shape[1] + k, p.y * h, p.z * sub.shape[1]] for p in f.face_landmarks[0]]); M = f.facial_transformation_matrixes[0]; b = {c.category_name: c.score for c in f.face_blendshapes[0]}
            x0, y0 = q[:, :2].min(0); x1, y1 = q[:, :2].max(0); g = cv2.cvtColor(im[int(y0):int(y1), int(x0):int(x1)], cv2.COLOR_BGR2GRAY).astype(np.float32); sharp = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.2), cv2.CV_32F)).mean()
            c = im[max(int(y0 - .35 * (y1 - y0)), 0):int(y1 + .15 * (y1 - y0)), max(int(x0 - .15 * (x1 - x0)), 0):int(x1 + .15 * (x1 - x0))]
            r.append((i, q, np.degrees([np.arctan2(M[0, 2], M[2, 2]), np.arcsin(-M[1, 2])]), sharp, b, cv2.resize(c, (240, 320), interpolation=cv2.INTER_AREA)))
    return r
with ThreadPoolExecutor(6) as p: R = [x for r in p.map(run, [idx[k::6] for k in range(6)]) for x in r]
R.sort(key=lambda r: r[2][0]); tiles = []
for i, q, ang, s, b, c in R:
    cv2.putText(c, f"{i} y{ang[0]:.0f} p{ang[1]:.0f} s{s:.1f}", (4, 16), 0, .5, (255, 255, 255), 3); cv2.putText(c, f"{i} y{ang[0]:.0f} p{ang[1]:.0f} s{s:.1f}", (4, 16), 0, .5, (0, 0, 0), 1); tiles.append(c)
    if a["kind"][i] == "neutral": print(i, str(a["name"][i])[-23:], ang.round(), "sharp", s.round(2), "blink", round(b["eyeBlinkLeft"], 2), round(b["eyeBlinkRight"], 2), "jaw", round(b["jawOpen"], 2), "smile", round(b["mouthSmileLeft"], 2))
np.savez(out + "/marks.npz", i=[r[0] for r in R], q=np.array([r[1] for r in R]), ang=np.array([r[2] for r in R]), sharp=[r[3] for r in R])
while len(tiles) % 10: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out + "/faces.jpg", np.vstack([np.hstack(tiles[k:k + 10]) for k in range(0, len(tiles), 10)]))
