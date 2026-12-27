# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "opencv-python-headless", "scipy"]
# ///
"""Body, shirt, hair and headset anchors for every frame. dress.py <mhr_model.pt> <work> <frames.npz: params, face, r6, move> <out.npz>
Shirt and hair are layers over the body with the same bones, so any pose and any outfit works."""
import json, sys, time, cv2, numpy as np, torch; from scipy.sparse import coo_matrix, diags; from scipy.sparse.csgraph import dijkstra
t0 = time.time(); torch.set_num_threads(10); W = sys.argv[2]; net = torch.jit.load(sys.argv[1], map_location="cpu"); N = json.load(open(W + "/names.json")); J = {n: i for i, n in enumerate(N["joints"])}; mesh = net.character_torch.mesh; F, uv, UF = mesh.faces.numpy(), mesh.texcoords.numpy(), mesh.texcoord_faces.numpy(); b = np.load(W + "/build.npz"); fr = np.load(sys.argv[3]); part = b["part"]; ident = torch.tensor(b["ident"]); base = torch.zeros(1, 204); base[0, b["scale_at"]] = torch.tensor(b["scales"])
with torch.no_grad(): v0, s0 = net(ident[None], base, torch.zeros(1, 72), False)
v0, s0 = v0[0].numpy(), s0[0].numpy(); at = lambda n: s0[J[n], :3]
def normals(v): n = np.zeros_like(v); f = np.cross(v[F[:, 1]] - v[F[:, 0]], v[F[:, 2]] - v[F[:, 0]]); [np.add.at(n, F[:, k], f) for k in range(3)]; return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
n0 = normals(v0)
# ---- the shirt: cut from the body along a collar line, two sleeve ends and a hem, each corner kept as (triangle, weights)
notch, back = np.array([0, 144.4, 7.2]), np.array([0, 151.7, -4.3]); d = (notch - back) / np.linalg.norm(notch - back); up = np.cross([1., 0, 0], d); up *= np.sign(up[1]); planes = [(notch, up)]
for s in "lr": A, B = at(s + "_uparm"), at(s + "_lowarm"); planes.append((A + .66 * (B - A), (B - A) / np.linalg.norm(B - A)))
wear = np.array([any(k in p for k in ("spine", "clavicle", "uparm", "root", "neck", "upleg")) for p in part]); arm = np.array([p[0] if "uparm" in p else "-" for p in part]); face_ok = wear[F].all(1) & (v0[F][:, :, 1].min(1) > at("l_upleg")[1] - 3); poly = [(f, np.eye(3)) for f in np.flatnonzero(face_ok)]
for k, (o, nrm) in enumerate(planes):
    out = []
    for f, q in poly:
        if k and not (arm[F[f]] == "-lr"[k]).any(): out.append((f, q)); continue
        pq = q @ v0[F[f]]; h = (pq - o) @ nrm - (0 if k else .034 * pq[:, 0] ** 2)
        if (h <= 0).all(): out.append((f, q)); continue
        if (h > 0).all(): continue
        r = []
        for a in range(len(q)):
            c = (a + 1) % len(q)
            if h[a] <= 0: r.append(q[a])
            if (h[a] <= 0) != (h[c] <= 0): t = h[a] / (h[a] - h[c]); r.append(q[a] + t * (q[c] - q[a]))
        out += [(f, np.array([r[0], r[j], r[j + 1]])) for j in range(1, len(r) - 1)]
    poly = out
key, rows, tri, cuv = {}, [], [], []
for f, q in poly:
    t = []
    for w in q: g = tuple(sorted((int(i), round(float(x), 5)) for i, x in zip(F[f], w) if x > 1e-5)); t.append(key.setdefault(g, len(key)))
    if len(set(t)) == 3: tri.append(t); cuv.append(q @ uv[UF[f]])
M = coo_matrix(([w for g in key for _, w in g], ([i for i, g in enumerate(key) for _ in g], [j for g in key for j, _ in g])), (len(key), len(v0))).tocsr(); tri, cuv = np.array(tri), np.array(cuv); r0 = M @ v0
e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]); L = coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (len(key),) * 2).tocsr(); L.data[:] = 1; L = diags(1 / np.maximum(np.asarray(L.sum(1))[:, 0], 1)) @ L; cnt = {}
for a, c in e: g = (min(a, c), max(a, c)); cnt[g] = cnt.get(g, 0) + 1
rim = np.zeros(len(key), bool); rim[[i for g, c in cnt.items() if c == 1 for i in g]] = True
collar = .034 * r0[:, 0] ** 2 - (r0 - notch) @ up; el = np.linalg.norm(r0[e[:, 0]] - r0[e[:, 1]], axis=1); neckrim = np.flatnonzero(rim & (np.abs(collar) < .5) & (r0[:, 1] > 140)); collar = dijkstra(coo_matrix((el, (e[:, 0], e[:, 1])), (len(key),) * 2).tocsr(), directed=False, indices=neckrim, min_only=True)
loop = neckrim[np.argsort(np.arctan2(r0[neckrim, 0], r0[neckrim, 2] - r0[neckrim, 2].mean()))]; band = np.flatnonzero((collar > 1.6) & (collar < 3.2)); loop_in = band[[np.linalg.norm(r0[band] - r0[i], axis=1).argmin() for i in loop]]
along = np.full(len(key), -1.)
for s in "lr": A, B = at(s + "_uparm"), at(s + "_lowarm"); g = (M @ (arm == s).astype(float)) > .5; along[g] = ((r0[g] - A) @ (B - A) / ((B - A) @ (B - A)))
loose = np.interp(r0[:, 1], [88, 100, 112, 124, 134, 142], [2.4, 2.3, 1.7, 1.0, .6, .45]); loose = np.where(along >= 0, np.interp(along, [0, .3, .66], [.6, 1.2, 2.0]), loose); loose = np.where(collar < 2, .55, loose)
for _ in range(12): loose = np.where(rim, loose, L @ loose)
def cloth(v):
    x = M @ v + (M @ normals(v)) * loose[:, None]; keep = np.where(rim, 0, np.clip(collar / 6, .1, .75))[:, None]
    for _ in range(14): x = x + keep * (L @ x - x)
    return x
cov = np.full(len(v0), -1.)
for g, i in key.items():
    if len(g) == 1 and along[i] < .645: cov[g[0][0]] = collar[i]
hide = (cov[F] > .7).all(1)
# the scan is sealed between the lips; the skin that only stretches when the jaw opens is taken out so there is a real mouth behind it
jaw_open = torch.zeros(1, 72); jaw_open[0, 24] = 1
with torch.no_grad(): vj = net(ident[None], base, jaw_open, False)[0][0].numpy()
area = lambda x: np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1); lips = np.load(W + "/match/match.npz"); lp = (v0[lips["tri"][13]] * lips["bary"][13][:, None]).sum(0); fc = v0[F].mean(1); seal = (np.abs(fc[:, 0]) < 2.6) & (np.abs(fc[:, 1] - lp[1]) < .6) & (fc[:, 2] > lp[2] - 2) & (area(vj) > 3.0 * area(v0)); print("sealed lip faces", int(seal.sum())); hide |= seal
hide |= np.array([p.startswith(("l_upleg", "r_upleg", "l_low", "l_foot", "r_foot", "l_ball", "r_ball", "root")) and "arm" not in p for p in part])[F].all(1)
# ---- hair: grows where the photos show hair, short at the sides and longer on top
vote = np.load(W + "/greytshirt_votes.npz")["vote"]; seen = vote.sum(1) > 1; h = np.where(seen, vote[:, 1] / np.maximum(vote.sum(1), 1e-6), np.nan); eye = (at("l_eye") + at("r_eye")) / 2; head = np.isin(b["own"], [J["c_head"]]); head_all = np.isin(part, ["c_head", "c_jaw"]); z = v0 - eye
ax, up_ = np.abs(v0[:, 0]), z[:, 1]; wob = .18 * np.sin(v0[:, 0] * 2.1 + up_ * 1.3) + .15 * np.sin(v0[:, 2] * 3.1 + up_ * 2.3)
front = up_ - np.interp(ax, [0, 2.5, 4.5, 6, 7], [6.2, 6.6, 6.7, 5.0, 3.0]); side = np.interp(up_, [-9, -4, -2.5, 1, 4.5, 7], [-4, 1.5, 3.4, 4.0, 5.2, 8]) - v0[:, 2]; low = up_ - np.interp(v0[:, 2], [-12, -6, -1, 1.5, 3.5], [-8, -7, -5, -3, -3]); hair = np.clip(np.maximum(front, np.minimum(side, low)) + wob + .3, 0, 1) * head; ear = np.minimum(*[np.linalg.norm((v0 - v0[np.where(head & (np.abs(z[:, 1] + 1) < 3), q * v0[:, 0], -99).argmax()]) * [.4, 1, 1], axis=1) for q in (1, -1)]); hair = hair * np.clip((ear - 2.8) / 1.0, 0, 1); length = hair * np.interp(z[:, 1], [-6, 2, 6, 9.5], [.12, .28, .65, 1.05])
soft_in = lambda x, w: np.clip(x / w + .5, 0, 1); jawline = soft_in(np.interp(ax, [0, 2.6, 4.5, 6.5, 7.6], [-8.4, -6.6, -5.4, -3.6, -1.2]) - up_ + wob * 2, 1.0) * soft_in(up_ + 12.4 + .25 * (v0[:, 2] - 12), 1.5); tache = soft_in(2.9 - ax, .8) * soft_in(-5.0 - up_, .4) * soft_in(up_ + 6.05, .3); beard = np.maximum(jawline, tache) * soft_in(v0[:, 2] - 2.6, 1.5) * head_all; length = np.maximum(length, .17 * beard)
hf = np.flatnonzero((hair[F] > .02).any(1)); lms = np.load(W + "/match/match.npz"); mark = (v0[lms["tri"]] * lms["bary"][..., None]).sum(1)
V, H, C, mats = [], [], [], []; T = len(fr["params"]); r6 = fr["r6"] if "r6" in fr else None
for c in np.array_split(np.arange(T), max(1, T // 24)):
    q = torch.tensor(fr["params"][c]).float(); q[:, b["scale_at"]] = torch.tensor(b["scales"])
    with torch.no_grad(): v, s = net(ident.expand(len(c), -1), q, torch.tensor(fr["face"][c]).float(), True)
    for k, i in enumerate(c):
        vv, ss = v[k].numpy().astype(np.float64), s[k].numpy(); V.append(vv.astype(np.float32)); C.append(cloth(vv).astype(np.float32)); H.append(normals(vv).astype(np.float32))
        x, y, zq, w = ss[J["c_head"], 3:7]; Q = np.array([[1 - 2 * (y * y + zq * zq), 2 * (x * y - zq * w), 2 * (x * zq + y * w)], [2 * (x * y + zq * w), 1 - 2 * (x * x + zq * zq), 2 * (y * zq - x * w)], [2 * (x * zq - y * w), 2 * (y * zq + x * w), 1 - 2 * (x * x + y * y)]]); x, y, zq, w = s0[J["c_head"], 3:7]; Q0 = np.array([[1 - 2 * (y * y + zq * zq), 2 * (x * y - zq * w), 2 * (x * zq + y * w)], [2 * (x * y + zq * w), 1 - 2 * (x * x + zq * zq), 2 * (y * zq - x * w)], [2 * (x * zq - y * w), 2 * (y * zq + x * w), 1 - 2 * (x * x + y * y)]])
        m = np.eye(4); m[:3, :3] = Q @ Q0.T; m[:3, 3] = ss[J["c_head"], :3] - m[:3, :3] @ s0[J["c_head"], :3]; mats.append(m)
    root = s[:, J["root"], :3].numpy()
ears = np.array([v0[np.where(head & (np.abs(z[:, 1] + 1) < 3), q * v0[:, 0], -99).argmax()] for q in (1, -1)])
chin = int(np.linalg.norm(v0 - mark[152], axis=1).argmin()); np.savez(sys.argv[4], cloth0=cloth(v0.astype(np.float64)), cloth_w=M.toarray().astype(np.float32) if T == 1 else 0, chin=chin, body=np.array(V), normal=np.array(H), cloth=np.array(C), head=np.array(mats), faces=F[~hide], faces_uv=uv[UF[~hide]], hair_faces=F[hf], hair_uv=uv[UF[hf]], length=length.astype(np.float32), hair=hair, beard=beard, clothvote=np.where(seen, vote[:, 4] / np.maximum(vote.sum(1), 1e-6), 0), loop=loop, loop_in=loop_in, cloth_faces=tri, cloth_uv=cuv, cloth_rest=r0, along=along, collar=collar, ears=ears, eye=eye, top=v0[head][:, 1].max(), mark=mark, rest=v0, r6=fr["r6"] if "r6" in fr else np.zeros((T, 6)), move=fr["move"] if "move" in fr else np.zeros((T, 3)), root=at("root")); print("frames", T, "| shirt points", len(key), "| hidden skin", int(hide.sum()), "| hair spots", int((hair > .5).sum()), "| ears", ears.round(1).tolist(), "top", v0[head][:, 1].max().round(1), round(time.time() - t0), "s")
