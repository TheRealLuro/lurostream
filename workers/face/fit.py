# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2"]
# [tool.uv.sources]
# torch = { index = "pytorch" }
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# ///
"""Learns how the owner's voice and moods move their 3D mesh, and how the mesh steers the drawing of their real face.
Everything is said in the mesh's 72 face controls: the voice moves the mouth controls (I), moods and the clip move the others (O).
fit.py <lips.npz> <mesh.npz> <out.npz> [clip to leave out]"""
import sys
import numpy as np
GAIN = 1.2                                  # what is learned is a little cautious; the gain brings the movement back to the owner's own size

def ridge(X, Y, l):
    m, s, y = X.mean(0), X.std(0)+1e-6, Y.mean(0); Z = (X-m)/s; return m, s, np.linalg.solve(Z.T@Z+l*len(Z)*np.eye(Z.shape[1]), Z.T@(Y-y)), y
def use(f, X): m, s, B, y = f; return ((X-m)/s@B+y).astype(np.float32)
def mouth(base, B, w):
    """The controls that mostly move what is below the nose."""
    e = (B**2).sum(2)*w; return np.flatnonzero(e[:, base[:, 1] < base[2, 1]].sum(1) > .6*e.sum(1))
def angles(turn): return np.stack([turn[..., 1, 2], turn[..., 0, 2], turn[..., 0, 1]], -1).astype(np.float32)      # nod, turn and tilt of the mesh's head
BEHIND = 3                                  # in the owner's first clips the picture comes this many pictures (0.12 s) after the sound; without this the lips learn to be late
def delay(clips):
    """How many pictures the mouth comes after the sound in recordings made the same way. clips: (loudness in dB, mouth opening), each 100 times a second."""
    k, L = 60, range(-20, 41); slow = lambda v: np.convolve(np.pad(v, k, "edge"), np.ones(2*k+1)/(2*k+1), "valid"); both = [0, 0]
    for e, g in clips:
        e = np.convolve(np.maximum(e, np.percentile(e, 95)-35), np.ones(5)/5, "same"); e, g = e-slow(e), g-slow(g)
        for i, (p, q) in enumerate(((e, g), (np.gradient(e), np.gradient(g)))): both[i] = both[i]+np.array([(p[max(0, -l):len(p)-max(0, l)]*q[max(0, l):len(q)-max(0, -l)]).sum() for l in L])/np.sqrt((p*p).sum()*(q*q).sum()+1e-12)
    return int(np.clip(round(np.mean([int(np.argmax(c))-20 for c in both])/4), 0, 6))
def read(path, mesh):
    R, Z = np.load(path), np.load(mesh); names = sorted({k.split("_")[0] for k in R}); D, ok = {}, {}
    for n in names:
        L = min(len(R[f"{n}_{x}"]) for x in ("hear", "real", "gap")); L = min(L, len(Z[n+"_face"])); b = int(R[n+"_late"]) if n+"_late" in R.files else BEHIND; D[n] = {"hear": R[n+"_hear"][:L-b], "gap": R[n+"_gap"][b:L], "exp": R[n+"_real"][b:L], "real": Z[n+"_face"][b:L]}
        k = np.ones(L-b, bool); k[1:] = np.abs(np.diff(D[n]["gap"])) > 1e-9; ok[n] = np.convolve(~k, np.ones(9), "same") < 1        # the reading repeats while the face is hidden
    return D, ok
FOLDS, STEPS, SEEDS, WIDE = 4, 1500, 3, 192
PAST, NEXT, REACH = (1, 2, 6), (1, 2, 2), ((3, 1), (3, 2), (5, 2))      # how far each layer looks back and ahead, and its size and spacing
LATER = sum(NEXT)                           # a mouth shape depends on this many pictures of sound after it
def gelu(x): return .5*x*(1+np.tanh(np.sqrt(2/np.pi)*(x+.044715*x**3)))
def think(M, hear):
    """The network of teach(), worked out with numpy: what is heard to mouth controls. The average of a few networks."""
    x0 = (((hear-M["mu"])@M["V"])/M["sd"]).astype(np.float32); at, y = np.arange(len(x0)), 0
    for s in range(len(M["net_in"])):
        x = gelu(x0@M["net_in"][s].T+M["net_in_b"][s])
        for c, (past, (size, gap)) in enumerate(zip(PAST, REACH)): x = x+gelu(sum(x[np.clip(at+k*gap-past, 0, len(x)-1)]@M[f"net_{c}"][s][..., k].T for k in range(size))+M[f"net_{c}_b"][s])
        y = y+(x@M["net_out"][s].T+M["net_out_b"][s])/len(M["net_in"])
    return (y+M["net_mid"]).astype(np.float32)
def teach(X, Y, ok, skin, steps, seeds, drop=.35):
    """Learns mouth controls Y from what is heard X, lists of clips. skin: how far each control moves the skin, so that what can be seen counts most."""
    import torch, torch.nn as nn, torch.nn.functional as F
    dev = "cuda" if torch.cuda.is_available() else "cpu"; H = np.concatenate([x[k] for x, k in zip(X, ok)]); mu = H.mean(0); V = np.linalg.svd((H-mu)[::3], full_matrices=False)[2][:256].T; sd = ((H-mu)@V).std(0)+1e-6; mid = np.concatenate([y[k] for y, k in zip(Y, ok)]).mean(0)
    put = lambda v: torch.from_numpy(np.asarray(v, np.float32)).to(dev); x, t, good = [put(((q-mu)@V/sd).T) for q in X], [put(((q-mid)@skin).T) for q in Y], [put(k) for k in ok]; size = torch.cat(t, 1).std(); long = min(128, min(map(len, X))-1); p = np.array([len(q) for q in X], float); p /= p.sum(); r = np.random.default_rng(0); nets = []
    for seed in range(seeds):
        torch.manual_seed(seed); a, mids, o = nn.Conv1d(V.shape[1], WIDE, 1), nn.ModuleList([nn.Conv1d(WIDE, WIDE, k, dilation=q) for k, q in REACH]), nn.Conv1d(WIDE, skin.shape[1], 1); m = nn.ModuleList([a, mids, o]).to(dev)
        opt = torch.optim.AdamW(m.parameters(), 2e-3, weight_decay=.05); plan = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, steps)
        for _ in range(steps):
            q = [(n, int(r.integers(0, len(X[n])-long))) for n in r.choice(len(X), 24, p=p)]; h, want, k = (torch.stack([v[n][..., i:i+long] for n, i in q]) for v in (x, t, good)); k = k[:, None]
            h = F.dropout(F.gelu(a(F.dropout(h+torch.randn_like(h)*.1, .2)), approximate="tanh"), drop)
            for c, back, ahead in zip(mids, PAST, NEXT): h = h+F.dropout(F.gelu(c(F.pad(h, (back, ahead), mode="replicate")), approximate="tanh"), drop)
            y, want = o(h), want/size; loss = ((y-want)**2*k)[..., 8:-8].mean()+2*(((y.diff(dim=-1)-want.diff(dim=-1))**2)*k[..., 1:])[..., 8:-8].mean(); opt.zero_grad(); loss.backward(); opt.step(); plan.step()
        nets.append((a, mids, o))
    back = np.linalg.pinv(skin); get = lambda f: np.stack([f(n).detach().float().cpu().numpy() for n in nets]); s = float(size); M = dict(mu=mu, V=V, sd=sd, net_mid=mid, net_in=get(lambda n: n[0].weight[..., 0]), net_in_b=get(lambda n: n[0].bias), net_out=np.einsum("sod,oc->scd", get(lambda n: n[2].weight[..., 0])*s, back), net_out_b=get(lambda n: n[2].bias)*s@back)
    for c in range(3): M |= {f"net_{c}": get(lambda n: n[1][c].weight), f"net_{c}_b": get(lambda n: n[1][c].bias)}
    return {k: np.asarray(v, np.float32) for k, v in M.items()}
def learn(D, ok, names, I, skin=None, steps=None, seeds=None, held=None):
    skin = np.eye(len(I)) if skin is None else skin; how = (steps or STEPS, seeds or SEEDS); O = np.setdiff1d(np.arange(D[names[0]]["real"].shape[1]), I); join = lambda k: np.concatenate([D[n][k][ok[n]] for n in names]); exp, real, gap = map(join, ("exp", "real", "gap"))
    lo, hi = np.percentile(real[:, I], [.5, 99.5], axis=0); C = np.cov(real[:, I].T); C += np.eye(len(I))*np.trace(C)/len(I)*.01; take = lambda who: ([D[n]["hear"] for n in who], [D[n]["real"][:, I] for n in who], [ok[n] for n in who])
    M = dict(I=I, O=O, link=ridge(real, exp, .003), follow=ridge(real[:, I], real[:, O], .03), open=ridge(real[:, I], gap[:, None], 1e-3), rest=real[gap <= np.percentile(gap, 6)][:, I].mean(0), mid=real[:, I].mean(0), lo=lo-.05*(hi-lo), hi=hi+.05*(hi-lo), way=C.astype(np.float32)) | teach(*take(names), skin, *how)
    # how wide the mouth opens is told from clips the network has not heard, then set beside how wide it really opened
    F = min(FOLDS, len(names)); said, wide = [], []
    for f in range(F):
        out = names[f::F]; part = M | teach(*take([n for n in names if n not in out]), skin, *how) if F > 1 else M
        for n in out:
            y = loud(M, think(part, D[n]["hear"])); said.append(use(M["open"], y)[ok[n]][:, 0]); wide.append(D[n]["gap"][ok[n]])
            if held is not None: held[n] = y
    p = np.linspace(1, 99, 25); M["wide_said"], M["wide_real"] = np.percentile(np.concatenate(said), p)+np.arange(25)*1e-7, np.percentile(np.concatenate(wide), p); return M
def loud(M, y): return np.clip(M["mid"]+(y-M["mid"])*GAIN, M["lo"], M["hi"]).astype(np.float32)
def widen(M, y):
    """Opens and shuts the mouth as wide as the owner does. The fit alone hangs in the middle and never quite shuts on an m, b or p."""
    _, s, B, _ = M["open"]; d = B[:, 0]/s; way = M["way"]@d; q = use(M["open"], y)[:, 0]; more = np.interp(q, M["wide_said"], M["wide_real"])-q
    return np.clip(y+(more/(d@way))[:, None]*way, M["lo"], M["hi"]).astype(np.float32)
def say(M, hear): return widen(M, loud(M, think(M, hear)))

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
    lips, mesh, out = sys.argv[1:4]; D, ok = read(lips, mesh); Z = np.load(mesh); I = mouth(Z["base"], Z["B"], Z["w"]); names = [n for n in D if n not in sys.argv[4:]]; r, held = [], {}
    below = Z["base"][:, 1] < Z["base"][2, 1]; U, S, _ = np.linalg.svd((Z["B"][I]*np.sqrt(Z["w"])[None, :, None])[:, below].reshape(len(I), -1), full_matrices=False); M = learn(D, ok, names, I, U*S, held=held)
    for t in names:                          # every score is on a clip that was left out
        q = use(M["open"], widen(M, held[t]))[ok[t]][:, 0]; g = D[t]["gap"][ok[t]]; e = use(M["link"], D[t]["real"])[ok[t]]; x = D[t]["exp"][ok[t]]; r.append((corr(q, g), q.std()/g.std(), np.mean([corr(e[:, k], x[:, k]) for k in range(63) if x[:, k].std() > 1e-3]))); print(f"  {t}: mouth opens with the voice {r[-1][0]:.2f}, size {r[-1][1]:.2f}, mesh steers the drawn face {r[-1][2]:.2f}")
    print(len(I), "of 72 controls belong to the mouth; on clips left out, mean", np.mean(r, 0).round(2)); flat = {}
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
