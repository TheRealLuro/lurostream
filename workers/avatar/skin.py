# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "opencv-python-headless"]
# [tool.uv.sources]
# torch = { index = "cu130" }
# [[tool.uv.index]]
# name = "cu130"
# url = "https://download.pytorch.org/whl/cu130"
# explicit = true
# ///
"""Paints the model from the photos, one picture for each outfit: every spot takes its colour from the photos that see it best.
Headset, room and other people are left out. skin.py <mhr_model.pt> <work> <outfit> <size>"""
import glob, json, sys, time, cv2, numpy as np, torch; t0 = time.time()
torch._C._jit_set_profiling_executor(False); torch._C._jit_set_profiling_mode(False); D = "cuda"; W, outfit, R = sys.argv[2], sys.argv[3], int(sys.argv[4]); net = torch.jit.load(sys.argv[1], map_location=D); N = json.load(open(W + "/names.json")); J = {n: i for i, n in enumerate(N["joints"])}; mesh = net.character_torch.mesh
F, uv, UF = mesh.faces.cpu().numpy(), mesh.texcoords.cpu().numpy(), mesh.texcoord_faces.cpu().numpy(); ten = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=D)
G = {f.replace("\\", "/")[:-5] + ".png": json.load(open(f, encoding="utf-8"))["groups"] for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../data/photos/*.json"))}; a = np.load(W + "/fit2.npz"); parts = {}
for n in ("body", "outfit", "neutral"):
    p, d = np.load(f"{W}/{n}_parts.npz")["parts"], np.load(f"{W}/{n}.npz")["name"]; parts.update({k: q for k, q in zip(d, p)})
mine = [i for i, f in enumerate(a["name"]) if "outfit-" + outfit in G[str(f)] or (outfit == "greytshirt" and a["kind"][i] == "neutral")]; mine = [i for i in mine if a["good"][i] and a["score"][i, 1] > .75 and not a["score"][i, 2] > 2.5]
# ---- which triangle each dot of the picture belongs to
ids = np.full((R, R), -1, np.int32); T = np.c_[uv[:, 0], 1 - uv[:, 1]] * R - .5 if len(sys.argv) < 6 else uv * R - .5
for t, tri in enumerate((T[UF] * 16).round().astype(np.int32)): cv2.fillConvexPoly(ids, tri, t, shift=4)
yy, xx = np.nonzero(ids >= 0); t = ids[yy, xx]; A, B, C = (T[UF[t, k]] for k in range(3)); den = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1]); den = np.where(np.abs(den) < 1e-9, 1e-9, den); w1 = ((xx - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (yy - A[:, 1])) / den; w2 = ((B[:, 0] - A[:, 0]) * (yy - A[:, 1]) - (xx - A[:, 0]) * (B[:, 1] - A[:, 1])) / den
bary, tri = ten(np.stack([1 - w1 - w2, w1, w2], 1)).clamp(-.2, 1.2), torch.as_tensor(F[t].astype(np.int64), device=D); print(outfit, len(mine), "photos,", len(t) // 1000, "thousand dots", round(time.time() - t0), "s")
shots = []
for i in mine:
    r = ten(a["r6"][i]); x = r[:3] / r[:3].norm(); y = r[3:] - (x * r[3:]).sum() * x; y = y / y.norm(); Rm = torch.stack([x, y, torch.linalg.cross(x, y)], 1)
    with torch.no_grad(): v, s = net(ten(a["ident"])[None], ten(a["params"][i])[None], ten(a["face"][i])[None], True)
    v = ((v[0] - s[0, J["root"], :3]) / 100) @ Rm.T + ten(a["move"][i]); n = torch.zeros_like(v); fn = torch.linalg.cross(v[mesh.faces[:, 1].long()] - v[mesh.faces[:, 0].long()], v[mesh.faces[:, 2].long()] - v[mesh.faces[:, 0].long()])
    for k in range(3): n.index_add_(0, mesh.faces[:, k].long(), fn)
    n = torch.nn.functional.normalize(n, dim=1); img = cv2.imdecode(np.fromfile(str(a["name"][i]), np.uint8), cv2.IMREAD_COLOR); h, w = a["size"][i]; k = img.shape[1] / w; p = (v[tri] * bary[..., None]).sum(1); q = p[:, :2] / p[:, 2:] * float(a["focal"][i]) + ten([w / 2, h / 2]); face = -((n[tri] * bary[..., None]).sum(1) * torch.nn.functional.normalize(p, dim=1)).sum(1)
    inside = (q[:, 0] > 2) & (q[:, 1] > 2) & (q[:, 0] < w - 3) & (q[:, 1] < h - 3); g = (q[:, 1].clamp(0, h - 1) // 2).long() * (int(w) // 2) + (q[:, 0].clamp(0, w - 1) // 2).long(); z = torch.full(((int(h) // 2 + 1) * (int(w) // 2),), 99., device=D).scatter_reduce(0, g[inside], p[inside, 2], "amin").view(int(h) // 2 + 1, -1); z = -torch.nn.functional.max_pool2d(-z[None, None], 3, 1, 1)[0, 0]; seen = inside & (p[:, 2] < z.reshape(-1)[g] + .008)
    c = ten(a["crop"][i]) * 2; pm = parts[str(a["name"][i])]; ok = np.isin(pm, (1, 2, 3, 4)).astype(np.float32); ok = cv2.erode(ok, np.ones((5, 5))); u = q * torch.stack([c[0, 0], c[1, 1]]) + c[:, 2]; gr = (u / 512 * 2 - 1)[None, None]; use = torch.nn.functional.grid_sample(ten(ok)[None, None], gr, align_corners=False)[0, 0, 0] > .9; cls = torch.nn.functional.grid_sample(ten(pm)[None, None], gr, mode="nearest", align_corners=False)[0, 0, 0].round().byte()
    im = torch.as_tensor(img[..., ::-1].copy(), device=D).permute(2, 0, 1)[None].float() / 255; col = torch.nn.functional.grid_sample(im, (torch.stack([(q[:, 0] + .5) / w, (q[:, 1] + .5) / h], 1) * 2 - 1)[None, None], mode="bilinear", align_corners=False)[0, :, 0].T; near = float(a["focal"][i]) * k / float(v[:, 2].median()) / 2000
    wt = torch.where(seen & use & (face > .15), face.clamp(min=0) ** 4 * near, torch.zeros_like(face)); shots.append((i, (col * 255).byte(), wt.half(), cls))
front = [(float(a["score"][i, 2]) + .06 * abs(np.degrees(np.arctan2(*(lambda r: (np.cross(r[:3], r[3:])[0], -np.cross(r[:3], r[3:])[2]))(a["r6"][i]))))) if a["kind"][i] != "body" else 99 for i in mine]; order = np.argsort(front); shots = [shots[k] for k in order]
print("best front photo:", str(a["name"][mine[order[0]]]).split("/")[-1]); mean, total = torch.zeros(len(t), 3, device=D), torch.zeros(len(t), device=D)
# ---- same light everywhere, then blend; whatever disagrees with the rest (mic, cable, fingers) loses its vote
for rnd in range(3):
    num, den = torch.zeros(len(t), 3, device=D), torch.zeros(len(t), device=D)
    for k, (i, c, w, cl) in enumerate(shots):
        c, w = c.float() / 255, w.float(); have = (w > .05) & ((total if rnd else den) > .05); ref = mean if rnd else num / den.clamp(min=1e-6)[:, None]
        if have.sum() > 3000:
            for z in ((2, 3), (1,), (4,)):
                m = torch.isin(cl, torch.tensor(z, device=D, dtype=torch.uint8)); g = have & m
                if g.sum() > 1500: s = torch.randint(0, int(g.sum()), (20000,), device=D); e = torch.nonzero(g)[s, 0]; c = torch.where(m[:, None], c * (ref[e].median(0).values / c[e].median(0).values.clamp(min=.02)).clamp(.6, 1.7), c)
        if rnd: w = w * torch.exp(-((c - mean).abs().mean(1) / .1) ** 2)
        w = w ** (1 if rnd < 2 else 2.5); num += c * w[:, None]; den += w
    mean, total = num / den.clamp(min=1e-6)[:, None], den
votes = torch.zeros(len(t), 6, device=D)
for i, c, w, cl in shots: votes.scatter_add_(1, cl.long()[:, None], w.float()[:, None])
im = np.zeros((R, R, 4), np.float32); im[yy, xx, :3] = mean.cpu().numpy(); im[yy, xx, 3] = (total > (.02 if True else 0)).float().cpu().numpy(); part = np.zeros((R, R), np.uint8); part[yy, xx] = torch.where(total > .02, votes.argmax(1), 0).byte().cpu().numpy()
print("painted from photos:", round(float((total > .02).float().mean()) * 100), "%"); lev = [np.dstack([im[..., :3] * im[..., 3:], im[..., 3]])]
while lev[-1].shape[0] > 8: lev.append(cv2.resize(lev[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
x = lev[-1]
for q in lev[-2::-1]: x = cv2.resize(x, q.shape[1::-1], interpolation=cv2.INTER_LINEAR); al = np.clip(q[..., 3:] * 1.0, 0, 1); x = np.where(al > .999, q, q + (1 - al) * x / np.maximum(x[..., 3:], 1e-6))
cv2.imwrite(f"{W}/{outfit}.png", (np.clip(x[..., 2::-1], 0, 1) * 255).astype(np.uint8)); vote = np.zeros((len(mesh.rest_vertices), 6)); np.add.at(vote, F[t].reshape(-1), np.repeat(votes.cpu().numpy(), 3, 0)); np.savez_compressed(f"{W}/{outfit}_votes.npz", vote=vote); cv2.imwrite(f"{W}/{outfit}_small.jpg", cv2.resize((np.clip(x[..., 2::-1], 0, 1) * 255).astype(np.uint8), (900, 900), interpolation=cv2.INTER_AREA)); print(round(time.time() - t0), "s", round(torch.cuda.max_memory_allocated() / 1e9, 1), "GB")
