# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "opencv-python-headless", "scipy"]
# [tool.uv.sources]
# torch = { index = "cu130" }
# [[tool.uv.index]]
# name = "cu130"
# url = "https://download.pytorch.org/whl/cu130"
# explicit = true
# ///
"""One body and head for all photos. The body must stay inside the clothes, touches the outline where skin shows or cloth rests on the
shoulders, and the head follows 478 face points. Every 4th photo is held back from the shape.
fit2.py <mhr_model.pt> <work folder> <height in m> <out.npz>"""
import json, sys, time; from pathlib import Path; import cv2, numpy as np, torch; sys.path.insert(0, str(Path(__file__).parent)); from bones import FINGERS, turns
torch._C._jit_set_profiling_executor(False); torch._C._jit_set_profiling_mode(False); torch.manual_seed(0); t0 = time.time(); D = "cuda"; ten = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=D); W = sys.argv[2]
net = torch.jit.load(sys.argv[1], map_location=D); N = json.load(open(W + "/names.json")); P, J = {n: i for i, n in enumerate(N["params"][:204])}, {n: i for i, n in enumerate(N["joints"])}; tall = float(sys.argv[3]); S = 256
# ---- photos
sets, count = [], {"body": 60, "outfit": 48, "neutral": 40}
for name, most in count.items():
    d, c, p = np.load(f"{W}/{name}.npz"), np.load(f"{W}/{name}_cut.npz" if name != "body" else f"{W}/cut.npz", allow_pickle=True), np.load(f"{W}/{name}_parts.npz"); ok = np.arange(len(d["root"])) if name == "body" else np.flatnonzero(~np.isnan(p["marks"][:, 0, 0])); ok = ok[np.linspace(0, len(ok) - 1, min(most, len(ok))).astype(int)]
    q = {k: d[k][ok] for k in ("root", "body", "left", "right", "points", "sure", "crop", "size", "name")}; q.update(marks=p["marks"][ok], parts=p["parts"][ok], mask=c["masks"][ok], kind=np.array([name] * len(ok)), held=np.arange(len(ok)) % 4 == 3); sets.append(q)
d = {k: np.concatenate([s[k] for s in sets]) for k in sets[0]}; n = len(d["root"]); size = d["size"].astype(float); G, H = turns(d); held, near = d["held"], d["kind"] != "body"
dist, edge, ew, clean, share = [], [], [], [], []
for i in range(n):
    h, w = d["size"][i]; c = d["crop"][i]; m = np.unpackbits(np.asarray(d["mask"][i], np.uint8))[:h * w].reshape(h, w); there = cv2.warpAffine(np.ones((h, w), np.uint8), c, (S, S)); k = cv2.warpAffine(m * 255, c, (S, S), flags=cv2.INTER_AREA) > 127
    part = d["parts"][i][::2, ::2]; person = cv2.morphologyEx(((part > 0) & (part < 5)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5))); k = k & (cv2.dilate(person, np.ones((7, 7))) > 0); k = cv2.morphologyEx(k.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))); k = cv2.morphologyEx(k, cv2.MORPH_CLOSE, np.ones((7, 7)))
    q, lab, st, _ = cv2.connectedComponentsWithStats(k); k = (lab == 1 + st[1:, 4].argmax()).astype(np.uint8) if q > 1 else k; clean.append(k); share.append((k & person).sum() / max(1, (k | (person & there)).sum()))
    dist.append(cv2.distanceTransform(1 - k, cv2.DIST_L2, 5) * there); deep = cv2.distanceTransform(k, cv2.DIST_L2, 5); cs, _ = cv2.findContours(k, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); e = max(cs, key=len)[:, 0] if cs else np.zeros((0, 2), int); inner = cv2.erode(there, np.ones((7, 7)), borderValue=0); e = e[inner[e[:, 1], e[:, 0]] > 0]
    if len(e) < 30: edge.append(np.zeros((200, 2))); ew.append(np.zeros(200)); continue
    e = e[np.linspace(0, len(e) - 1, 200).astype(int)]; x = np.zeros(200)
    for a, (u, v) in enumerate(e):
        y0, x0 = max(0, v - 5), max(0, u - 5); z = deep[y0:v + 6, x0:u + 6]; b = np.unravel_index(z.argmax(), z.shape); y1, x1 = y0 + b[0], x0 + b[1]; t = part[y1, x1]; up = (y1 - v) / (np.hypot(y1 - v, x1 - u) + 1e-6); x[a] = 1 if t in (2, 3) else (.7 if up > .75 else .1) if t == 4 else 0
    edge.append(e); ew.append(x)
share = np.array(share); good = share > .75; print("clean cut-outs", {k: f"{int((good & (d['kind'] == k)).sum())}/{int((d['kind'] == k).sum())}" for k in count}); dist, edge, ew = ten(np.array(dist))[:, None], ten(np.array(edge)), ten(np.array(ew)) * ten(good)[:, None]
# ---- the plain body
with torch.no_grad(): v0, s0 = net(torch.zeros(1, 45, device=D), torch.zeros(1, 204, device=D), torch.zeros(1, 72, device=D))
v0, s0 = v0[0].cpu().numpy(), s0[0].cpu().numpy(); some = np.arange(0, len(v0), 4); some = ten(some[(np.abs(v0[some, 0]) < 50) & (v0[some, 1] > 80)]).long()
mt = np.load(W + "/match/match.npz"); tri, bary = torch.as_tensor(mt["tri"], device=D), ten(mt["bary"])[None, :, :, None]; mw = ten(1 / (1 + (mt["spread"] / .2) ** 2)); mw = mw / mw.sum()
nose = int(np.where((v0[:, 1] > 152) & (np.abs(v0[:, 0]) < .6), v0[:, 2], -99).argmax()); bones17 = ["l_eye", "r_eye", "l_uparm", "r_uparm", "l_lowarm", "r_lowarm", "l_wrist", "r_wrist", "l_upleg", "r_upleg", "l_lowleg", "r_lowleg"]; col = [0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]; weight = ten([1, 1, 1, 1, 1, 1, 1, 1, 1, .25, .25, 1, 1])
def spots(v, s): return torch.cat([v[:, [nose]], s[:, [J[b] for b in bones17], :3]], 1)
rest = lambda a, b: s0[J[b], :3] - s0[J[a], :3]; want = []
def ask(a, b, R, v, w): v = np.asarray(v, float); want.append((J[a], J[b], R @ (v / np.linalg.norm(v)), w * np.ones(n)))
low = np.where(near, .15, 1.)      # sitting close to the camera, hips and arms are out of view and PEAR only guesses them
for a, b, j, w in (("r_upleg", "l_upleg", 0, 2 * low), ("c_spine0", "c_spine2", 3, low), ("c_spine2", "c_spine3", 9, 1), ("c_neck", "c_head", 12, .3), ("r_eye", "l_eye", 15, 2), ("c_head", "l_eye", 15, 1), ("c_head", "r_eye", 15, 1), ("r_uparm", "l_uparm", 9, 1)): ask(a, b, G[:, j], rest(a, b), w)
for s, q, i in (("l", 1, 0), ("r", -1, 1)):
    T = lambda j: G[:, j + i]; ask(f"{s}_uparm", f"{s}_lowarm", T(16), (q * .97, -.2, -.13), 2 * low); ask(f"{s}_lowarm", f"{s}_wrist", T(18), (q * .99, .03, -.03), 2 * low); ask(f"{s}_wrist", f"{s}_middle1", T(20), (q, 0, 0), low); ask(f"{s}_index1", f"{s}_pinky1", T(20), (0, 0, -1), low); ask(f"{s}_upleg", f"{s}_lowleg", T(1), (q * .13, -.99, -.03), low); ask(f"{s}_lowleg", f"{s}_foot", T(4), (-q * .07, -.99, -.06), .3 * low)
wa, wb = torch.tensor([x[0] for x in want], device=D), torch.tensor([x[1] for x in want], device=D); wd, ww = ten(np.stack([x[2] for x in want], 1)), ten(np.stack([x[3] for x in want], 1))
# ---- what is learned
scale_at = [i for k, i in P.items() if k.startswith("scale_") and not any(f in k for f in FINGERS + ("eye",))]; pose_at = [i for k, i in P.items() if not k.startswith("scale_") and "flexible" not in k and not k.startswith("root_")]
lim = net.character_torch.parameter_limits; keep = lim.minmax_parameter_index < 204; lo, hi, at = lim.minmax_min[keep], lim.minmax_max[keep], lim.minmax_parameter_index[keep]
pts, sure = d["points"][:, col, :2], d["sure"][:, col]; inside = (sure > 4) & (pts[..., 1] < size[:, :1] * .985) & (pts[..., 1] > 8) & (pts[..., 0] > 4) & (pts[..., 0] < size[:, 1:] - 4); xy, seen = ten(pts), ten(inside) * weight; side = ten(256 / d["crop"][:, 0, 0]); mid = ten(size[:, ::-1] / 2); marks, has = ten(np.nan_to_num(d["marks"][:, :, :2])), ten(~np.isnan(d["marks"][:, 0, 0])); eye = (marks[:, 468] - marks[:, 473]).norm(dim=1).clamp(min=20)
f0 = ten(np.full(n, 1240.)); lf = torch.nn.Parameter(torch.zeros(1, device=D)); r6 = torch.nn.Parameter(ten(G[:, 0][:, :, :2].transpose(0, 2, 1).reshape(n, 6))); ident, scales = torch.nn.Parameter(torch.zeros(45, device=D)), torch.nn.Parameter(torch.full((len(scale_at),), 0., device=D)); pose, face = torch.nn.Parameter(torch.zeros(n, len(pose_at), device=D)), torch.nn.Parameter(torch.zeros(n, 72, device=D))
def turn6(r): a = torch.nn.functional.normalize(r[:, :3], dim=1); b = torch.nn.functional.normalize(r[:, 3:] - (a * r[:, 3:]).sum(1, True) * a, dim=1); return torch.stack([a, b, torch.linalg.cross(a, b)], 2)
o0, k0 = s0[J["root"], :3], np.concatenate([v0[[nose]], s0[[J[b] for b in bones17], :3]]); start = np.zeros((n, 3))
for i in range(n):                 # where the person stands: solved from the body points in view
    X = (k0 - o0) / 100 @ G[i, 0].T; u = (pts[i] - size[i, ::-1] / 2) / 1240; g = inside[i]; A = np.concatenate([np.c_[np.ones(g.sum()), np.zeros(g.sum()), -u[g, 0]], np.c_[np.zeros(g.sum()), np.ones(g.sum()), -u[g, 1]]]); start[i] = np.linalg.lstsq(A, np.r_[u[g, 0] * X[g, 2] - X[g, 0], u[g, 1] * X[g, 2] - X[g, 1]], rcond=None)[0] if g.sum() > 2 else (0, 0, 1.5)
start[:, 2] = np.clip(start[:, 2], .4, 3); move = torch.nn.Parameter(ten(start))
def body(i, fine):
    q = torch.zeros(len(i), 204, device=D); q[:, pose_at] = pose[i]; q[:, scale_at] = scales.expand(len(i), -1); v, s = net(ident.expand(len(i), -1), q, face[i], fine); R = turn6(r6[i]); o = s[:, [J["root"]], :3]; t = move[i][:, None]; return ((v - o) / 100) @ R.mT + t, ((s[..., :3] - o) / 100) @ R.mT + t, q
def see(x, i): return x[..., :2] / x[..., 2:].clamp(min=.1) * (f0[i] * lf.exp())[:, None, None] + mid[i][:, None]
robust = lambda e, s: e ** 2 / (e ** 2 + s ** 2)
def onface(v): c = v[:, tri]; nrm = torch.nn.functional.normalize(torch.linalg.cross(c[:, :, 1] - c[:, :, 0], c[:, :, 2] - c[:, :, 0]), dim=2); p = (c * bary).sum(2); return p, (-(nrm * torch.nn.functional.normalize(p, dim=2)).sum(2)).detach()
def loss(i, shape):
    v, s, q = body(i, shape); p = see(spots(v, s), i); parts = dict(points=(robust((p - xy[i]).norm(dim=2) / side[i][:, None], .05) * seen[i]).sum(1).mean() * 3); b = torch.nn.functional.normalize(s[:, wb] - s[:, wa], dim=2); parts["angles"] = ((1 - (b * wd[i]).sum(2)) * ww[i]).sum(1).mean() * (1.5 if not shape else .6)
    m, facing = onface(v); e = (see(m, i) - marks[i]).norm(dim=2) / eye[i][:, None]; g = mw * (facing > .25); parts["face"] = ((robust(e, .08) * g).sum(1) / (g.sum(1) + 1e-6) * has[i]).mean() * 25
    x = q[:, at]; parts["easy"] = (torch.relu(lo - x) ** 2 + torch.relu(x - hi) ** 2).sum(1).mean() * 10 + (pose[i] ** 2).sum(1).mean() * .01 + (face[i] ** 2).sum(1).mean() * .15 + torch.relu(-face[i]).sum(1).mean() * .3 + (lf ** 2).sum() * 20
    if shape:
        c = crop[i]; g = see(v[:, some], i) * c[:, None, [0, 1], [0, 1]] + c[:, None, :, 2]; o = torch.nn.functional.grid_sample(dist[i], (g / S * 2 - 1)[:, :, None], align_corners=False)[:, 0, :, 0] / S; ok = ten(good)[i]
        parts["outside"] = (robust(o, .03).mean(1) * ok).mean() * 150; f = torch.cdist(edge[i], g).min(2).values / S; parts["touch"] = ((robust(f, .03) * ew[i]).sum(1) / 200).mean() * 25
    return sum(parts.values()), parts
crop = ten(d["crop"]); FA = net.character_torch.mesh.faces.long()
def standing():
    q = torch.zeros(1, 204, device=D); q[:, scale_at] = scales; v, _ = net(ident[None], q, torch.zeros(1, 72, device=D), False); v = v[0] / 100; t = v[FA]; return v[:, 1].max() - v[:, 1].min(), (t[:, 0] * torch.linalg.cross(t[:, 1], t[:, 2])).sum() / 6
def run(which, steps, shape, rates, note):
    opt = torch.optim.Adam([dict(params=[p], lr=r) for p, r in rates]); base = [r for _, r in rates]; learn = any(p is ident for p, _ in rates)
    for k in range(steps):
        for g, r in zip(opt.param_groups, base): g["lr"] = r * min(1, 3 * (1 - k / steps))
        opt.zero_grad(); parts = {}
        for c in which.split(20):
            l, q = loss(c, shape); (l * len(c) / len(which)).backward()
            for a, b in q.items(): parts[a] = parts.get(a, 0) + b.item() * len(c) / len(which)
        if learn: h, _ = standing(); ((h - tall) ** 2 * 3000 + (ident ** 2).sum() * .02 + ((scales - scales.mean()) ** 2).sum() * 8 + (scales ** 2).sum() * .5).backward()
        opt.step()
        if k % 50 == 49 or k == steps - 1: print(note, k + 1, {a: round(b, 3) for a, b in parts.items()}, "lens", round((1240 * lf.exp()).item()), round(time.time() - t0), "s", flush=True)
every, use, other = torch.arange(n, device=D), torch.tensor(np.flatnonzero(~held), device=D), torch.tensor(np.flatnonzero(held), device=D); P1 = [(move, .02), (r6, .01), (pose, .03), (face, .01)]
run(every, 100, False, P1, "pose"); run(use, 170, True, [(move, .008), (r6, .005), (pose, .01), (face, .02), (ident, .05), (scales, .008), (lf, .004)], "shape"); run(other, 60, True, [(move, .008), (r6, .005), (pose, .01), (face, .02)], "held")
# ---- how well it fits, on a common grid
F = FA.cpu().numpy(); C = np.array(clean); rows = []
with torch.no_grad():
    h, vol = standing()
    for c in every.split(20):
        v, s, q = body(c, True); g = (see(v, c) * crop[c][:, None, [0, 1], [0, 1]] + crop[c][:, None, :, 2]).cpu().numpy(); m, facing = onface(v); e = (see(m, c) - marks[c]).norm(dim=2) / (f0[c] * lf.exp())[:, None] * m[..., 2] * 1000; e = torch.where(facing > .25, e, torch.nan).cpu().numpy()
        for a, i in enumerate(c.tolist()):
            im = np.zeros((S, S), np.uint8)
            for t in (g[a][F] * 16).round().astype(np.int32): cv2.fillConvexPoly(im, t, 1, shift=4)
            there = cv2.warpAffine(np.ones(tuple(d["size"][i]), np.uint8), d["crop"][i], (S, S)); k = C[i]; im = im & there; rows.append((((im & (1 - k)).sum()) / max(1, im.sum()), (im & k).sum() / max(1, (im | k).sum()), np.nanmedian(e[a]) if near[i] else np.nan))
    Q = torch.cat([body(c, False)[2] for c in every.split(20)]).cpu().numpy()
r = np.array(rows)
for k in count:
    for w, t in ((~held, "used"), (held, "held back")): w = w & good & (d["kind"] == k); print(f"{k:8}{t:10}{int(w.sum()):4} photos | body outside your outline {100 * np.median(r[w, 0]):4.1f}% | overlap {np.median(r[w, 1]):.2f}" + (f" | face points off {np.nanmedian(r[w, 2]):.1f} mm" if k != "body" else ""))
print("height", round(h.item(), 3), "volume", round(vol.item() * 1000, 1), "litres"); np.savez(sys.argv[4], ident=ident.detach().cpu().numpy(), scale_at=np.array(scale_at), scales=scales.detach().cpu().numpy(), params=Q, face=face.detach().cpu().numpy(), r6=r6.detach().cpu().numpy(), move=move.detach().cpu().numpy(), focal=(f0 * lf.exp()).detach().cpu().numpy(), kind=d["kind"], held=held, good=good, name=d["name"], clean=C, crop=d["crop"], size=d["size"], score=r); print(round(time.time() - t0), "s")
