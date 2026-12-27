# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "mediapipe==0.10.*"]
# ///
"""Compares the shape of the 3D face with the owner's real face, point by point, at the same angle and with the mouth shut.
shape.py real <out.npz> <clip.mp4> ...          the owner's own face, averaged over calm pictures
shape.py model <real.npz> <out.npz> <still> ... how far each of the 478 points of the drawn face is off, in cm
shape.py learn <out.npz> <warp.npz>              adds most of that to the correction export.py gives the mesh"""
import sys
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
FIRM = [33, 133, 263, 362, 168, 6, 197, 195, 5, 4, 1, 2, 98, 327, 10, 151, 9, 8]              # points that hardly move when talking
NAMES = {"eye gap": (133, 362), "right eye width": (33, 133), "right eye open": (159, 145), "left eye open": (386, 374), "brow to eye": (105, 159), "nose width": (129, 358), "nose length": (168, 2), "nose to lip": (2, 0), "mouth width": (61, 291), "lips height": (0, 17), "lip to chin": (17, 152), "cheekbones": (234, 454), "jaw": (172, 397), "chin": (150, 379), "face height": (10, 152)}

def finder():
    import mediapipe as mp; from mediapipe.tasks.python import BaseOptions, vision
    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path="models/mediapipe/face_landmarker.task"), num_faces=1, output_facial_transformation_matrixes=True, output_face_blendshapes=True))
    def go(f):
        r = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)))
        if not r.face_landmarks: return None
        q = np.array([[p.x*f.shape[1], -p.y*f.shape[0]] for p in r.face_landmarks[0]]); M = np.array(r.facial_transformation_matrixes[0])[:3, :3]; b = {c.category_name: c.score for c in r.face_blendshapes[0]}
        return q, np.degrees([np.arctan2(M[0, 2], M[2, 2]), np.arcsin(-np.clip(M[1, 2], -1, 1))]), b
    return go
def lay(q, ref):
    """Turns, scales and moves a face so its firm points lie on those of ref."""
    a, b = q[FIRM], ref[FIRM]; A, B = a-a.mean(0), b-b.mean(0); U, S, Vt = np.linalg.svd(A.T@B); R = U@np.diag([1, np.sign(np.linalg.det(U@Vt))])@Vt; return (q-a.mean(0))@R*(S@[1, np.sign(np.linalg.det(U@Vt))])/(A**2).sum()+b.mean(0)
def clip(path):
    c, go, out, i = cv2.VideoCapture(path), finder(), [], 0
    while c.grab():
        i += 1
        if i % 6 == 0:
            r = go(c.retrieve()[1])
            if r: out.append(r)
    return out

if __name__ == "__main__":
    if sys.argv[1] == "real":
        with ThreadPoolExecutor(3) as p: A = sum(p.map(clip, sys.argv[3:]), [])
        Q, turn = np.array([a[0] for a in A]), np.array([a[1] for a in A]); g = lambda n: np.array([a[2][n] for a in A]); calm = (g("jawOpen") < .06) & (g("eyeBlinkLeft") < .35) & (g("eyeBlinkRight") < .35) & (g("mouthSmileLeft") < .3) & (g("browInnerUp") < .5); print(len(A), "pictures, calm:", calm.sum(), "| turn of the head there", np.percentile(turn[calm], [10, 50, 90], axis=0).round(0).tolist())
        ref = Q[calm][np.abs(turn[calm][:, 0]).argmin()].copy(); ref = (ref-ref.mean(0))/np.linalg.norm(ref[33]-ref[263])*9.0; L = np.array([lay(q, ref) for q in Q[calm]]); np.savez(sys.argv[2], q=L, turn=turn[calm])
    elif sys.argv[1] == "learn":
        import os
        d = np.load(sys.argv[2]); m = (d["miss"]*d["w"][:, None, None]).sum(0)/d["w"].sum(); old = np.load(sys.argv[3])["warp"] if os.path.exists(sys.argv[3]) else np.zeros((478, 2)); new = np.clip(old+.8*np.clip(m, -.4, .4), -.6, .6)
        np.savez(sys.argv[3], warp=new); print(f"correction: middle {np.median(np.linalg.norm(new, axis=1))*10:.1f} mm, most {np.linalg.norm(new, axis=1).max()*10:.1f} mm")
    else:
        d, go = np.load(sys.argv[2]), finder(); miss, w = [], []
        for f in sys.argv[4:]:
            q, t, b = go(cv2.imread(f)); far = np.abs(d["turn"]-t); near = np.argsort((far*[1, .8]).sum(1))[:25]; real = np.median(d["q"][near], 0); m = lay(q, real); miss.append(real-m); w.append(1/(1+far[near].mean())); print(f"{f[-14:]} turned {t.round(0)}, beside {len(near)} real pictures turned {d['turn'][near].mean(0).round(0)}; points off by {np.linalg.norm(real-m, axis=1).mean()*10:.1f} mm")
            print("   real/model:", {n: round(float(np.linalg.norm(real[a]-real[c])/np.linalg.norm(m[a]-m[c])), 2) for n, (a, c) in NAMES.items()})
        np.savez(sys.argv[3], miss=np.array(miss), w=np.array(w))
