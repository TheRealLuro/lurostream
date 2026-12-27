# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==0.10.*", "numpy", "opencv-contrib-python"]
# ///
"""For each photo: where hair, skin, face and clothes are (MediaPipe, Apache-2.0), and 478 face points. parts.py <models> <look.npz> <out.npz>"""
import sys, cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import BaseOptions as O, vision as v
b = lambda f: O(model_asset_buffer=open(sys.argv[1] + "/" + f, "rb").read())
seg = v.ImageSegmenter.create_from_options(v.ImageSegmenterOptions(base_options=b("selfie_multiclass.tflite"), output_category_mask=True)); face = v.FaceLandmarker.create_from_options(v.FaceLandmarkerOptions(base_options=b("face_landmarker.task"), output_face_blendshapes=True, output_facial_transformation_matrixes=True, min_face_detection_confidence=.3))
d = np.load(sys.argv[2]); S = 512; K, L, M, E = [], [], [], []
for f, (h, w), c in zip(d["name"], d["size"], d["crop"]):
    img = cv2.resize(cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR), (int(w), int(h)), interpolation=cv2.INTER_AREA)[..., ::-1]; c = c * 2; p = cv2.warpAffine(img, c, (S, S), flags=cv2.INTER_AREA)
    K.append(seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=p.copy())).category_mask.numpy_view().reshape(S, S).astype(np.uint8).copy())
    r = face.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=img.copy())); ok = bool(r.face_landmarks); L.append([(q.x * w, q.y * h, q.z * w) for q in r.face_landmarks[0]] if ok else np.full((478, 3), np.nan)); M.append(r.facial_transformation_matrixes[0] if ok else np.full((4, 4), np.nan)); E.append([q.score for q in r.face_blendshapes[0]] if ok else [np.nan] * 52)
K = np.array(K); np.savez_compressed(sys.argv[3], parts=K, marks=np.array(L, np.float32), matrix=np.array(M), shapes=np.array(E, np.float32)); print(len(K), "photos, faces in", int((~np.isnan(np.array(M)[:, 0, 0])).sum()), "| share of picture: hair, skin, face, clothes, other", [round(float((K == i).mean()), 3) for i in range(1, 6)])
