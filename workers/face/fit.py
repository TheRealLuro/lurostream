# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2"]
# ///
"""Learns how the owner's voice and moods move their 3D mesh, and how the mesh steers the drawing of their real face.
Everything is said in the mesh's 72 face controls: the voice moves the mouth controls (I), moods and the clip move the others (O).
fit.py <lips.npz> <mesh.npz> <out.npz> [clip to leave out, for a fair test]"""
import sys
import numpy as np
SMOOTH, GAIN = 10, 3.6                      # the fit is cautious; the gain brings the movement back to the owner's own size

def win(x, a, b):
    i = np.arange(len(x)); return np.concatenate([x[np.clip(i+k, 0, len(x)-1)] for k in range(a, b+1)], 1)
def ridge(X, Y, l):
    m, s, y = X.mean(0), X.std(0)+1e-6, Y.mean(0); Z = (X-m)/s; return m, s, np.linalg.solve(Z.T@Z+l*len(Z)*np.eye(Z.shape[1]), Z.T@(Y-y)), y
def use(f, X): m, s, B, y = f; return ((X-m)/s@B+y).astype(np.float32)
def mouth(base, B, w):
    """The controls that mostly move what is below the nose."""
    e = (B**2).sum(2)*w; return np.flatnonzero(e[:, base[:, 1] < base[2, 1]].sum(1) > .6*e.sum(1))
def angles(turn): return np.stack([turn[..., 1, 2], turn[..., 0, 2], turn[..., 0, 1]], -1).astype(np.float32)      # nod, turn and tilt of the mesh's head
BEHIND = 3                                  # in the owner's clips the picture comes this many pictures (0.12 s) after the sound; without this the lips learn to be late
def read(path, mesh, behind=BEHIND):
    R, Z = np.load(path), np.load(mesh); names = sorted({k.split("_")[0] for k in R}); D, ok = {}, {}
    for n in names:
        L = min(len(R[f"{n}_{x}"]) for x in ("hear", "real", "gap")); L = min(L, len(Z[n+"_face"])); b = behind; D[n] = {"hear": R[n+"_hear"][:L-b], "gap": R[n+"_gap"][b:L], "exp": R[n+"_real"][b:L], "real": Z[n+"_face"][b:L]}
        k = np.ones(L-b, bool); k[1:] = np.abs(np.diff(D[n]["gap"])) > 1e-9; ok[n] = np.convolve(~k, np.ones(9), "same") < 1        # the reading repeats while the face is hidden
    return D, ok
def learn(D, ok, names, I):
    O = np.setdiff1d(np.arange(D[names[0]]["real"].shape[1]), I); exp = np.concatenate([D[n]["exp"][ok[n]] for n in names])
    H = np.concatenate([D[n]["hear"][ok[n]] for n in names]); mu = H.mean(0); V = np.linalg.svd(H-mu, full_matrices=False)[2][:128].T
    X = np.concatenate([inputs(D[n]["hear"], mu, V)[ok[n]] for n in names]); real = np.concatenate([D[n]["real"][ok[n]] for n in names]); gap = np.concatenate([D[n]["gap"][ok[n]] for n in names])
    lo, hi = np.percentile(real[:, I], [.5, 99.5], axis=0); C = np.cov(real[:, I].T); C += np.eye(len(I))*np.trace(C)/len(I)*.01
    M = dict(I=I, O=O, mu=mu, V=V, link=ridge(real, exp, .003), speak=ridge(X, real[:, I], SMOOTH), follow=ridge(real[:, I], real[:, O], .03), open=ridge(real[:, I], gap[:, None], 1e-3),
                rest=real[gap < np.percentile(gap, 6)][:, I].mean(0), mid=real[:, I].mean(0), lo=lo-.05*(hi-lo), hi=hi+.05*(hi-lo), way=C.astype(np.float32))
    # how wide the mouth opens is told from stretches the model has not heard, then set beside how wide it really opened
    said, e = np.zeros(len(X), np.float32), np.linspace(0, len(X), FOLDS+1).astype(int)
    for a, b in zip(e[:-1], e[1:]): k = np.ones(len(X), bool); k[max(0, a-12):b+12] = False; said[a:b] = use(M["open"], loud(M, use(ridge(X[k], real[k][:, I], SMOOTH), X[a:b])))[:, 0]
    p = np.linspace(1, 99, 25); M["wide_said"], M["wide_real"] = np.percentile(said, p)+np.arange(25)*1e-7, np.percentile(gap, p); return M
FOLDS = 4
LATER = 5                                   # a mouth shape depends on this many pictures of sound after it
def inputs(hear, mu, V): return win((hear-mu)@V, -6, LATER)
def loud(M, y): return np.clip(M["mid"]+(y-M["mid"])*GAIN, M["lo"], M["hi"]).astype(np.float32)
def widen(M, y):
    """Opens and shuts the mouth as wide as the owner does. The fit alone hangs in the middle and never quite shuts on an m, b or p."""
    _, s, B, _ = M["open"]; d = B[:, 0]/s; way = M["way"]@d; q = use(M["open"], y)[:, 0]; more = np.interp(q, M["wide_said"], M["wide_real"])-q
    return np.clip(y+(more/(d@way))[:, None]*way, M["lo"], M["hi"]).astype(np.float32)
def say(M, hear): return widen(M, loud(M, use(M["speak"], inputs(hear, M["mu"], M["V"]))))

def known(real, moods, I):
    """What the owner's face really does: every picture of their clips, and every expression photo. Beyond that a drawn face stops looking like them."""
    X = np.concatenate([real, *[np.repeat(real.mean(0)[None]+m, len(real)//100+1, 0) for m in moods]]); mu = X.mean(0); C = np.cov((X-mu).T); C += np.eye(len(C))*np.trace(C)/len(C)*.05
    W = np.linalg.cholesky(np.linalg.inv(C)); r = np.sqrt((((real-mu)@W)**2).mean(1)); return dict(face_mu=mu, face_W=W, face_far=np.percentile(r, 97), face_C=C[np.ix_(I, I)])
def talking(M, mood, keep=.25):
    """The same mood without most of its open mouth: while talking, the voice opens the mouth and the mood only shapes it. Both at once bare all teeth."""
    _, s, B, _ = M["open"]; d = B[:, 0]/s; Cd = M["face_C"]@d; I = M["I"].astype(int); m = mood.copy(); m[I] -= ((1-keep)*(d@mood[I])/(d@Cd)*Cd).astype(m.dtype); return m
def far(M, e): return float(np.sqrt((((e-M["face_mu"])@M["face_W"])**2).mean()))
def room(M, e, mood):
    """How much of a mood (0 to 1) fits on this face before it is an expression the owner never makes."""
    a, b = (e-M["face_mu"])@M["face_W"], mood@M["face_W"]; A, B, C = (b*b).mean(), (a*b).mean(), (a*a).mean()-float(M["face_far"])**2
    if A < 1e-12 or A+2*B+C <= 0: return 1.
    return float(np.clip((-B+np.sqrt(B*B-A*C))/A, 0, 1)) if C < 0 else float(np.clip(-B/A, 0, 1))

def corr(a, b): a, b = a-a.mean(), b-b.mean(); return float((a*b).sum()/np.sqrt((a*a).sum()*(b*b).sum()+1e-12))
if __name__ == "__main__":
    lips, mesh, out = sys.argv[1:4]; D, ok = read(lips, mesh); Z = np.load(mesh); I = mouth(Z["base"], Z["B"], Z["w"]); names = [n for n in D if n not in sys.argv[4:]]; r = []
    for t in names:                          # every score is on a clip that was left out
        M = learn(D, ok, [n for n in names if n != t], I); q = use(M["open"], say(M, D[t]["hear"]))[ok[t]][:, 0]; g = D[t]["gap"][ok[t]]; e = use(M["link"], D[t]["real"])[ok[t]]; x = D[t]["exp"][ok[t]]; r.append((corr(q, g), q.std()/g.std(), np.mean([corr(e[:, k], x[:, k]) for k in range(63) if x[:, k].std() > 1e-3])))
    print(len(I), "of 72 controls belong to the mouth"); print("on left-out clips: voice moves the mesh's mouth like the real one", np.round([a for a, *_ in r], 2), "mean", round(np.mean([a for a, *_ in r]), 2), "| size beside the real mouth", np.round([b for _, b, _ in r], 2), "| mesh steers the drawn face", np.round([c for *_, c in r], 2))
    M = learn(D, ok, names, I); flat = {}
    for k, v in M.items():
        if isinstance(v, tuple): flat |= {f"{k}_{i}": x for i, x in enumerate(v)}
        else: flat[k] = v
    P = {}
    for k in Z.files:
        if k.startswith("photo-") and k.endswith("_face"):
            n = k[6:-5]; s = np.abs(np.degrees(np.arcsin(np.clip(Z[k[:-5]+"_turn"][:, 0, 2], -1, 1)))) < 22; P[n] = np.median(Z[k][s] if s.sum() >= 2 else Z[k], 0); print(f"  {n}: {int(s.sum())} of {len(s)} photos face the camera")
    for k, v in P.items():
        if k != "neu": flat["mood_"+k] = (v-P["neu"]).astype(np.float32)
    flat |= known(np.concatenate([D[n]["real"][ok[n]] for n in names]), [v for k, v in flat.items() if k.startswith("mood_")], I)
    for k, v in flat.items():
        if k.startswith("mood_"): print(f"  {k[5:]}: {far(flat, flat['face_mu']+v)/flat['face_far']:.2f} of the way to the edge")
    np.savez(out, **{k: np.asarray(v, np.float32) for k, v in flat.items()}); print("saved", out)
