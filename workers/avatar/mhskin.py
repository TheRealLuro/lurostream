# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "scipy"]
# ///
"""Moves the owner's scanned skin onto the MetaHuman's own skin layout, so the character wears their real face.
mhskin.py <hero.npz> <skin.png> <have.png> <MetaHuman face.npz> <MetaHuman skin.png> <out.png> [size]
Every spot of the MetaHuman's skin looks up the nearest spot of the scan. Where the photos saw nothing (ears, scalp, neck) the MetaHuman's own skin stays, in the owner's colour."""
import sys
import cv2, numpy as np
from scipy.spatial import cKDTree

def near(p, V, F, tree, k=12):
    """The nearest point on a mesh for each point: triangle, its three weights and the distance."""
    c = tree.query(p, k)[1]; a, b, d = V[F[c]][:, :, 0], V[F[c]][:, :, 1], V[F[c]][:, :, 2]; q = p[:, None]; e0, e1, r = b-a, d-a, q-a
    d00, d01, d11, d20, d21 = [(x*y).sum(-1) for x, y in ((e0, e0), (e0, e1), (e1, e1), (r, e0), (r, e1))]; den = d00*d11-d01*d01+1e-12; v = (d11*d20-d01*d21)/den; w = (d00*d21-d01*d20)/den
    W = np.clip(np.stack([1-v-w, v, w], -1), 0, None); W /= W.sum(-1, keepdims=True); hit = (np.stack([a, b, d], -2)*W[..., None]).sum(-2); far = np.linalg.norm(hit-q, axis=-1); best = far.argmin(1); i = np.arange(len(p)); return c[i, best], W[i, best], far[i, best], hit[i, best]

def raster(uv, F, size, value):
    """Draws a value per corner over the skin layout. uv: triangles x 3 x 2, value: triangles x 3 x n."""
    out = np.zeros((size, size, value.shape[-1]), np.float32); hit = np.zeros((size, size), bool); P = np.stack([uv[..., 0]*size-.5, (1-uv[..., 1])*size-.5], -1)
    for t, val in zip(P, value):
        x0, y0 = np.floor(t.min(0)).astype(int); x1, y1 = np.ceil(t.max(0)).astype(int)+1; x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, size), min(y1, size)
        if x1 <= x0 or y1 <= y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1)); (ax, ay), (bx, by), (cx, cy) = t; den = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(den) < 1e-9: continue
        u = ((by-cy)*(gx-cx)+(cx-bx)*(gy-cy))/den; v = ((cy-ay)*(gx-cx)+(ax-cx)*(gy-cy))/den; w = 1-u-v; k = (u >= -.02) & (v >= -.02) & (w >= -.02)
        out[gy[k], gx[k]] = u[k][:, None]*val[0]+v[k][:, None]*val[1]+w[k][:, None]*val[2]; hit[gy[k], gx[k]] = True
    return out, hit

def settle(p, V, F, tree, turns=25):
    """Small move, turn and size change that lays the points on the mesh."""
    q, S, R, T = p.copy(), 1., np.eye(3), np.zeros(3)
    for _ in range(turns):
        _, _, far, hit = near(q, V, F, tree, 6); k = far < np.quantile(far, .8); a, b = q[k], hit[k]; ma, mb = a.mean(0), b.mean(0); u, s, vt = np.linalg.svd((a-ma).T@(b-mb)); r = (u@vt).T
        if np.linalg.det(r) < 0: vt[2] *= -1; r = (u@vt).T
        z = float(np.clip(s.sum()/((a-ma)**2).sum(), .97, 1.03)); q = (q-ma)@r.T*z+mb; S, R, T = S*z, r@R, None
    return q, far

if __name__ == "__main__":
    hero, skin, have, face, own, out = sys.argv[1:7]; size = int(sys.argv[7]) if len(sys.argv) > 7 else 2048
    d = np.load(hero); V = d["rest"].astype(float)[:, [0, 2, 1]]; F = d["faces"]; U = d["faces_uv"].astype(float); mark = d["mark"].astype(float)[:, [0, 2, 1]]; keep = (V[F][:, :, 2] > 142).all(1); F, U = F[keep], U[keep]; tree = cKDTree(V[F].mean(1))
    m = np.load(face); names = [str(x) for x in m["names"]]; k = m["m"] == names.index("head_shader_shader"); f, uv = m["f"][k], m["uv"][k].astype(float); v = m["v"].astype(float)*[100, -100, 100]
    used = np.unique(f); front = used[(v[used][:, 1] > 4) & (v[used][:, 2] > mark[152][2]-1)]; q, far = settle(v[front], V, F, tree); print("MetaHuman to scan before", np.median(near(v[front], V, F, tree)[2]).round(3), "cm, after", np.median(far).round(3), "cm; 95%", np.quantile(far, .95).round(2)); A = np.c_[v[front], np.ones(len(front))]; M = np.linalg.lstsq(A, q, rcond=None)[0]; g = np.c_[v, np.ones(len(v))]@M
    n = np.cross(g[f[:, 1]]-g[f[:, 0]], g[f[:, 2]]-g[f[:, 0]]); vn = np.zeros_like(g); [np.add.at(vn, f[:, i], n) for i in range(3)]; vn /= np.linalg.norm(vn, axis=1, keepdims=True)+1e-9; N = np.cross(V[F[:, 1]]-V[F[:, 0]], V[F[:, 2]]-V[F[:, 0]]); N /= np.linalg.norm(N, axis=1, keepdims=True)+1e-9
    pos, hit = raster(uv, f, size, np.concatenate([g[f], vn[f]], -1).astype(np.float32)); ys, xs = np.nonzero(hit); p, pn = pos[ys, xs, :3].astype(float), pos[ys, xs, 3:]; t, w, far, _ = near(p, V, F, tree)
    if np.median((N[t]*pn).sum(1)) < 0: N = -N
    s = cv2.imread(skin); hv = cv2.imread(have, 0); H, W_ = s.shape[:2]; st = (U[t]*w[..., None]).sum(1); mx, my = (st[:, 0]*W_-.5).astype(np.float32), ((1-st[:, 1])*H-.5).astype(np.float32); pick = lambda im, a: np.concatenate([cv2.remap(im, mx[i:i+30000, None], my[i:i+30000, None], a) for i in range(0, len(mx), 30000)])[:, 0]
    col = np.zeros((size, size, 3), np.float32); sure = np.zeros((size, size), np.float32); col[ys, xs] = pick(s, cv2.INTER_AREA if False else cv2.INTER_LINEAR); hs = cv2.resize(hv, (W_, H), interpolation=cv2.INTER_LINEAR); sure[ys, xs] = pick(hs, cv2.INTER_LINEAR)/255*np.clip((1.1-far)/.5, 0, 1)*np.clip(((N[t]*pn).sum(1)-.2)/.3, 0, 1)
    base = cv2.resize(cv2.imread(own)[..., :3], (size, size), interpolation=cv2.INTER_CUBIC).astype(np.float32); np.savez_compressed(out+".npz", sure=sure, hit=hit, pos=pos[..., :3].astype(np.float16)); cv2.imwrite(out+".raw.png", col.astype(np.uint8)); cv2.imwrite(out+".sure.png", (sure*255).astype(np.uint8)); cv2.imwrite(out+".own.png", base.astype(np.uint8)); print("seen in the photos:", round(float((sure > .5)[hit].mean()), 2), "of the skin")
