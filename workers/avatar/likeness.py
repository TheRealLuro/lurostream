# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless"]
# ///
"""How much a picture of the 3D twin looks like the owner.
likeness.py learn <out.npz> <clip.mp4> ...        the owner's own face, from calm sharp pictures, half kept back as the yardstick
likeness.py score <owner.npz> <side.jpg> <still> ...  cosine to the owner, 0-1 where 1 is as alike as two real pictures of them; and a side by side picture"""
import sys
import cv2, numpy as np
FIND, KNOW = "models/opencv/yunet.onnx", "models/opencv/sface.onnx"

def eyes(im, find):
    find.setInputSize(im.shape[1::-1]); f = find.detect(im)[1]; return None if f is None else max(f, key=lambda x: x[2]*x[3])
def crop(im, f, size=700):
    """The face straightened, with the eyes always in the same place, so two pictures can be laid side by side."""
    a, b = f[4:6], f[6:8]; m = (a+b)/2; s = size*.2/np.linalg.norm(b-a); r = np.degrees(np.arctan2(*(b-a)[::-1])); M = cv2.getRotationMatrix2D(tuple(map(float, m)), float(r), float(s)); M[:, 2] += [size/2-m[0], size*.42-m[1]]; return cv2.warpAffine(im, M, (size, size), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)

if __name__ == "__main__":
    find, know = cv2.FaceDetectorYN.create(FIND, "", (320, 320), .6), cv2.FaceRecognizerSF.create(KNOW, ""); vec = lambda im, f: (lambda v: v/np.linalg.norm(v))(know.feature(know.alignCrop(im, f)).ravel())
    if sys.argv[1] == "learn":
        V, S, P = [], [], []
        for p in sys.argv[3:]:
            c = cv2.VideoCapture(p); n = int(c.get(7))
            for k in np.linspace(20, n-20, 40).astype(int):
                c.set(1, int(k)); ok, im = c.read()
                if not ok: continue
                f = eyes(im, find)
                if f is None: continue
                turn = abs((f[8]-f[4])-(f[6]-f[8]))/abs(f[6]-f[4]); q = crop(im, f); V.append(vec(im, f)); S.append(cv2.Laplacian(cv2.cvtColor(q[150:500, 200:500], cv2.COLOR_BGR2GRAY), cv2.CV_32F).var()*(1-min(turn, .9))); P.append(q)
        V, S = np.array(V), np.array(S); k = np.argsort(-S)[:len(S)*2//3]; a, b = V[k[::2]], V[k[1::2]]; m = a.mean(0); m /= np.linalg.norm(m); own = float(np.median(b@m)); np.savez(sys.argv[2], mean=m, own=own, best=np.array([P[i] for i in np.argsort(-S)[:6]])); print(len(V), "pictures; two real pictures of the owner agree at", round(own, 3))
    else:
        d = np.load(sys.argv[2]); rows = [d["best"][0]]
        for p in sys.argv[4:]:
            im = cv2.imread(p); f = eyes(im, find)
            if f is None: print(p, "no face found"); continue
            v = float(vec(im, f)@d["mean"]); q = crop(im, f); rows.append(q); print(p.replace("\\", "/").split("/")[-1], "cosine", round(v, 3), "likeness", round(max(0, min(1, (v-.1)/(float(d["own"])-.1))), 2))
        cv2.imwrite(sys.argv[3], np.hstack(rows))
