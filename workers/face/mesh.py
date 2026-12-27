# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2"]
# ///
"""Fits the owner's 3D mesh to every picture of their clips and photos, by the 478 face points that are pinned to it.
mesh.py <mhr_model.pt> <match.npz> <body fit .npz> <out.npz> <name>=<measurements.npz> ...
Saves the pinned points at rest (base), how each of the 72 face controls moves them (B), and per clip the controls (face) and head (turn, size, move)."""
import sys
import numpy as np

def rigid(P, Q, w):
    """Turn, size and move that lay the mesh points P (n,3) on the measured points Q (frames,n,3)."""
    w = w/w.sum(); p, q = (P*w[:, None]).sum(-2, keepdims=True), (Q*w[:, None]).sum(-2, keepdims=True); A, C = P-p, Q-q
    U, D, Vt = np.linalg.svd(np.swapaxes(C*w[:, None], -1, -2)@A); s = np.sign(np.linalg.det(U@Vt)); F = np.ones((len(U), 3)); F[:, 2] = s
    R = (U*F[:, None])@Vt; size = (D*F).sum(1)/((A*A).sum(-1)*w).sum(-1); return R, size, (q[:, 0]-size[:, None]*np.einsum("nij,...j->ni", R, p[..., 0, :]) if p.ndim == 2 else q[:, 0]-size[:, None]*np.einsum("nij,nj->ni", R, p[:, 0]))
def back(Q, R, size, move): return np.einsum("nji,nkj->nki", R, Q-move[:, None])/size[:, None, None]
def controls(Q, base, B, w, firm, rounds=6):
    """The face controls and head of every picture. Q: measured points, y up and z towards the camera."""
    n = len(base); f = np.zeros((len(Q), len(B))); W = np.repeat(w, 3); X = B.reshape(len(B), -1).T; S = np.linalg.solve(X.T@(X*W[:, None])+firm*np.eye(len(B)), X.T*W); stiff = w*np.exp(-np.linalg.norm(B, axis=2).max(0)/np.linalg.norm(B, axis=2).max(0).mean())
    for _ in range(rounds):
        P = base+np.einsum("nk,kij->nij", f, B); R, s, t = zip(*(tuple(a[0] for a in rigid(P[i], Q[i:i+1], stiff)) for i in range(len(Q)))); R, s, t = map(np.array, (R, s, t))
        f = (back(Q, R, s, t)-base).reshape(len(Q), -1)@S.T
    return f, R, s, t
def points(mp): return np.stack([mp[..., 0], -mp[..., 1], -mp[..., 2]], -1).astype(np.float64)

if __name__ == "__main__":
    import torch
    model, match, body, out, clips = *sys.argv[1:5], [a.split("=", 1) for a in sys.argv[5:]]
    net = torch.jit.load(model, map_location="cpu"); m = np.load(match); F2 = np.load(body); me = torch.from_numpy(F2["ident"]).float()[None]
    with torch.no_grad():
        faces = torch.cat([torch.zeros(1, 72), torch.eye(72)]); v = torch.cat([net(me.repeat(len(f), 1), torch.zeros(len(f), 204), f, True)[0] for f in faces.split(16)]).numpy()
        two = net(me, torch.zeros(1, 204), 2*faces[5:6], True)[0].numpy()[0]; print("controls add up in a straight line, error:", float(np.abs(two-v[0]-2*(v[5]-v[0])).max()/np.abs(v[5]-v[0]).max()))
    pin = lambda x: (x[:, m["tri"]]*m["bary"][None, :, :, None]).sum(2); p = pin(v); base, B = p[0], p[1:]-p[0]; middle = base.mean(0); tall = np.linalg.norm(base[10]-base[152]); base, B = (base-middle)/tall, B/tall
    w = np.exp(-m["spread"]/np.median(m["spread"])); w[468:] = 0; w /= w.sum(); Q = {n: points(np.load(f)["mp"]) for n, f in clips}
    off = np.zeros_like(base)                                                  # the face finder and the mesh do not agree exactly on where a point sits, so the owner's average difference is learned
    some = np.concatenate([q[::9] for q in Q.values() if len(q) > 100])
    for _ in range(4): f, R, s, t = controls(some, base+off, B, w, 3e-3, 3); r = back(some, R, s, t)-(base+off)-np.einsum("nk,kij->nij", f, B); off += np.median(r, 0)
    base = base+off; save = {}
    for n, q in Q.items():
        f, R, s, t = controls(q, base, B, w, 3e-3); r = np.linalg.norm(back(q, R, s, t)-base-np.einsum("nk,kij->nij", f, B), axis=2)[:, :468]; print(f"{n}: {len(q)} pictures, points miss by {np.median(r)*100:.2f}% of the face height, worst tenth {np.percentile(r, 90)*100:.2f}%")
        save |= {f"{n}_face": f, f"{n}_turn": R, f"{n}_size": s, f"{n}_move": t}
    np.savez(out, base=base, B=B, w=w, off=off, **{k: v.astype(np.float32) for k, v in save.items()}); print("saved", out)
