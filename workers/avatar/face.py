# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==0.10.*", "numpy", "opencv-contrib-python"]
# ///
"""Face tracker (MediaPipe, Apache-2.0): head turn and 52 face controls for every n-th video frame. face.py <model> <video> <n> <out.npz>"""
import sys, time, cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision as v
net = v.FaceLandmarker.create_from_options(v.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_buffer=open(sys.argv[1], "rb").read()), running_mode=v.RunningMode.VIDEO, output_face_blendshapes=True, output_facial_transformation_matrixes=True))
c, step, i, T, M, B, L, spent, names = cv2.VideoCapture(sys.argv[2]), int(sys.argv[3]), 0, [], [], [], [], [], None
while c.grab():
    if i % step == 0:
        f = cv2.resize(c.retrieve()[1], (1280, 720), interpolation=cv2.INTER_AREA); t = i / c.get(cv2.CAP_PROP_FPS); a = time.time(); r = net.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=f[..., ::-1].copy()), int(t * 1000)); spent.append(time.time() - a)
        if r.face_landmarks: T.append(t); M.append(r.facial_transformation_matrixes[0]); B.append([b.score for b in r.face_blendshapes[0]]); names = [b.category_name for b in r.face_blendshapes[0]]; L.append([(p.x, p.y, p.z) for p in r.face_landmarks[0]])
    i += 1
np.savez(sys.argv[4], t=np.array(T), matrix=np.array(M), shapes=np.array(B, np.float32), names=np.array(names), marks=np.array(L, np.float32)); print(len(T), "of", (i + step - 1) // step, "frames with a face,", round(1000 * np.mean(spent), 1), "ms each on the processor")
