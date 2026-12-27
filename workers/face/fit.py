# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2"]
# ///
"""Learns the owner's own mouth from their clips, and their moods from their expression photos.
fit.py <lips.npz> <photo dir with one .npz per expression> <out.npz> [clip to leave out, for a fair test]"""
import pathlib, sys
import numpy as np
LIP, EYE = [6, 12, 14, 17, 19, 20], [11, 13, 15, 16, 18]
at = lambda ks: np.array([[j*3+k for k in range(3)] for j in ks]).ravel()
I, E = at(LIP), at(EYE); O = np.setdiff1d(np.arange(63), np.r_[I, E])
SMOOTH, GAIN = 10, 3.6                      # the fit is cautious; the gain brings the movement back to the owner's own size

def win(x, a, b):
    i = np.arange(len(x)); return np.concatenate([x[np.clip(i+k, 0, len(x)-1)] for k in range(a, b+1)], 1)
def ridge(X, Y, l):
    m, s, y = X.mean(0), X.std(0)+1e-6, Y.mean(0); Z = (X-m)/s; return m, s, np.linalg.solve(Z.T@Z+l*len(Z)*np.eye(Z.shape[1]), Z.T@(Y-y)), y
def use(f, X): m, s, B, y = f; return ((X-m)/s@B+y).astype(np.float32)
def read(path):
    R = np.load(path); names = sorted({k.split("_")[0] for k in R}); D, ok = {}, {}
    for n in names:
        L = min(len(R[f"{n}_{x}"]) for x in ("hear", "real", "gap")); D[n] = {x: R[f"{n}_{x}"][:L] for x in ("hear", "real", "gap")}
        k = np.ones(L, bool); k[1:] = np.abs(np.diff(D[n]["gap"])) > 1e-9; ok[n] = np.convolve(~k, np.ones(9), "same") < 1        # the reading repeats while the face is hidden
    return D, ok
def learn(D, ok, names):
    H = np.concatenate([D[n]["hear"][ok[n]] for n in names]); mu = H.mean(0); V = np.linalg.svd(H-mu, full_matrices=False)[2][:128].T
    X = np.concatenate([inputs(D[n]["hear"], mu, V)[ok[n]] for n in names]); real = np.concatenate([D[n]["real"][ok[n]] for n in names]); gap = np.concatenate([D[n]["gap"][ok[n]] for n in names])
    lo, hi = np.percentile(real[:, I], [.5, 99.5], axis=0)
    return dict(mu=mu, V=V, speak=ridge(X, real[:, I], SMOOTH), follow=ridge(real[:, I], real[:, O], .03), open=ridge(real[:, I], gap[:, None], 1e-3),
                rest=real[gap < np.percentile(gap, 6)][:, I].mean(0), mid=real[:, I].mean(0), lo=lo-.15*(hi-lo), hi=hi+.15*(hi-lo))
LATER = 3                                   # a mouth shape depends on this many pictures of sound after it
def inputs(hear, mu, V): return win((hear-mu)@V, -6, LATER)
def say(M, hear): y = use(M["speak"], inputs(hear, M["mu"], M["V"])); return np.clip(M["mid"]+(y-M["mid"])*GAIN, M["lo"], M["hi"]).astype(np.float32)

def corr(a, b): a, b = a-a.mean(), b-b.mean(); return float((a*b).sum()/np.sqrt((a*a).sum()*(b*b).sum()+1e-12))
if __name__ == "__main__":
    lips, photos, out = sys.argv[1:4]; D, ok = read(lips); names = [n for n in D if n not in sys.argv[4:]]; r = []
    for t in names:                          # every score is on a clip that was left out
        M = learn(D, ok, [n for n in names if n != t]); q = use(M["open"], say(M, D[t]["hear"]))[ok[t]][:, 0]; g = D[t]["gap"][ok[t]]; r.append((corr(q, g), q.std()/g.std()))
    print("lips on left-out clips: follow the real mouth", np.round([a for a, _ in r], 2), "mean", round(np.mean([a for a, _ in r]), 2), "| size beside the real mouth", np.round([b for _, b in r], 2))
    M = learn(D, ok, names); flat = {}
    for k, v in M.items():
        if isinstance(v, tuple): flat |= {f"{k}_{i}": x for i, x in enumerate(v)}
        else: flat[k] = v
    P = {}
    for f in sorted(pathlib.Path(photos).glob("*.npz")):
        z = np.load(f); idx = np.arange(66); deg = lambda a: (np.exp(a-a.max(1, keepdims=True))/np.exp(a-a.max(1, keepdims=True)).sum(1, keepdims=True)@idx)*3-97.5
        k = np.abs(deg(z["yaw"])) < 22; P[f.stem] = z["exp"][k].mean(0) if k.sum() >= 2 else z["exp"].mean(0); print(f"  {f.stem}: {int(k.sum())} of {len(k)} photos face the camera")
    for k, v in P.items():
        if k != "neu": flat["mood_"+k] = (v-P["neu"]).astype(np.float32)
    np.savez(out, **{k: np.asarray(v, np.float32) for k, v in flat.items()}); print("saved", out)
