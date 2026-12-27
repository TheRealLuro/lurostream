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
"""Wraps the owner's own photos round the head the way games scan a real person: one sharp photo from the front, one from each side.
Every photo is first pinned to the mesh by its 478 face points, so pores, beard, lids and lips land where the mesh has them. Nothing is averaged.
scan.py <mhr_model.pt> <work> <match.npz> <marks.npz> <out.png> <front photo> <other photo> ...   (photos by their number in fit2.npz)"""
import json, os, sys, time
import cv2, numpy as np, torch
from pictures import fill, join
R = 4096

def bend(at, miss, trust, where, firm=.4):
    """A smooth bend that carries the points `at` by `miss`, read at `where`. Points with little trust pull less."""
    s = at.std(0).mean(); a, w = (at-at.mean(0))/s, (where-at.mean(0))/s
    k = lambda p, q: (lambda r: r*r*torch.log(r.clamp(min=1e-6)))(torch.cdist(p, q))
    n = len(a); P = torch.cat([torch.ones(n, 1, device=a.device), a], 1); K = torch.zeros(n+3, n+3, device=a.device); K[:n, :n] = k(a, a)+torch.diag(firm*.01/trust); K[:n, n:], K[n:, :n] = P, P.T
    c = torch.linalg.solve(K.double(), torch.cat([miss, torch.zeros(3, 2, device=a.device)]).double()).float(); return k(w, a)@c[:n]+torch.cat([torch.ones(len(w), 1, device=a.device), w], 1)@c[n:]
if __name__ == "__main__":
    t0 = time.time(); model, W, match, marks, out = sys.argv[1:6]; use = [int(x) for x in sys.argv[6:]]; D = "cuda" if torch.cuda.is_available() else "cpu"; ten = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=D)
    torch._C._jit_set_profiling_executor(False); torch._C._jit_set_profiling_mode(False); net = torch.jit.load(model, map_location=D); J = {n: i for i, n in enumerate(json.load(open(W+"/names.json"))["joints"])}; mesh = net.character_torch.mesh
    F, uv, UF = mesh.faces.cpu().numpy(), mesh.texcoords.cpu().numpy(), mesh.texcoord_faces.cpu().numpy(); a, m, k = np.load(W+"/fit2.npz"), np.load(match), np.load(marks); row = {int(i): n for n, i in enumerate(k["i"])}; parts = {}
    for n in ("outfit", "neutral"): parts.update(dict(zip(np.load(f"{W}/{n}.npz")["name"], np.load(f"{W}/{n}_parts.npz")["parts"])))
    ids = np.full((R, R), -1, np.int32); T = np.c_[uv[:, 0], 1-uv[:, 1]]*R-.5
    for t, q in enumerate((T[UF]*16).round().astype(np.int32)): cv2.fillConvexPoly(ids, q, t, shift=4)
    yy, xx = np.nonzero(ids >= 0); t = ids[yy, xx]; A, B, C = (T[UF[t, i]] for i in range(3)); den = (B[:, 0]-A[:, 0])*(C[:, 1]-A[:, 1])-(C[:, 0]-A[:, 0])*(B[:, 1]-A[:, 1]); den = np.where(np.abs(den) < 1e-9, 1e-9, den)
    w1 = ((xx-A[:, 0])*(C[:, 1]-A[:, 1])-(C[:, 0]-A[:, 0])*(yy-A[:, 1]))/den; w2 = ((B[:, 0]-A[:, 0])*(yy-A[:, 1])-(xx-A[:, 0])*(B[:, 1]-A[:, 1]))/den; bary, tri = ten(np.stack([1-w1-w2, w1, w2], 1)).clamp(-.2, 1.2), torch.as_tensor(F[t].astype(np.int64), device=D); pics, votes = [], []
    for i in use:
        r = ten(a["r6"][i]); x = r[:3]/r[:3].norm(); y = r[3:]-(x*r[3:]).sum()*x; y = y/y.norm(); Rm = torch.stack([x, y, torch.linalg.cross(x, y)], 1)
        with torch.no_grad(): v, s = net(ten(a["ident"])[None], ten(a["params"][i])[None], ten(a["face"][i])[None], True)
        v = ((v[0]-s[0, J["root"], :3])/100)@Rm.T+ten(a["move"][i]); n = torch.zeros_like(v); f = mesh.faces.long(); fn = torch.linalg.cross(v[f[:, 1]]-v[f[:, 0]], v[f[:, 2]]-v[f[:, 0]])
        for c in range(3): n.index_add_(0, f[:, c], fn)
        n = torch.nn.functional.normalize(n, dim=1); img = cv2.imdecode(np.fromfile(str(a["name"][i]), np.uint8), cv2.IMREAD_COLOR); H, Wd = img.shape[:2]; big = Wd/a["size"][i][1]; focal = float(a["focal"][i])*big
        q = v[:, :2]/v[:, 2:]*focal+ten([Wd/2, H/2]); toward = -(n*torch.nn.functional.normalize(v, dim=1)).sum(1)
        pin = lambda z: (z[torch.as_tensor(m["tri"].astype(np.int64), device=D)]*ten(m["bary"])[..., None]).sum(1); p, see = pin(q), pin(toward[:, None])[:, 0]; miss = ten(k["q"][row[i]][:, :2])-p
        trust = (see.clamp(min=0)**2+1e-3)*torch.exp(-ten(m["spread"]/np.median(m["spread"]))*.5); far = (torch.cdist(q, p).min(1).values/(120*big/2.4)).clamp(0, 1); q2 = q+bend(p, miss, trust, q)*(1-far*far*(3-2*far))[:, None]; left = pin(q2)-ten(k["q"][row[i]][:, :2])
        print(f"photo {i}: face points off by {miss.norm(dim=1).median():.1f} dots before pinning, {left[see > .4].norm(dim=1).median():.1f} after")
        dot = lambda z: (z[tri]*bary[..., None]).sum(1); P, Q, face = dot(v), dot(q2), dot(toward[:, None])[:, 0]; inside = (Q[:, 0] > 2) & (Q[:, 1] > 2) & (Q[:, 0] < Wd-3) & (Q[:, 1] < H-3); st = 4; gw, gh = Wd//st+1, H//st+1; g = (Q[:, 1].clamp(0, H-1)//st).long()*gw+(Q[:, 0].clamp(0, Wd-1)//st).long()
        z = torch.full((gh*gw,), 99., device=D).scatter_reduce(0, g[inside], P[inside, 2], "amin").view(gh, gw); z = -torch.nn.functional.max_pool2d(-z[None, None], 3, 1, 1)[0, 0]; seen = inside & (P[:, 2] < z.reshape(-1)[g]+.006)
        c = ten(a["crop"][i])*2; pm = parts[str(a["name"][i])]; ok = cv2.erode(np.isin(pm, (1, 2, 3)).astype(np.float32), np.ones((5, 5))); u = Q/big*torch.stack([c[0, 0], c[1, 1]])+c[:, 2]; use_ = torch.nn.functional.grid_sample(ten(ok)[None, None], (u/512*2-1)[None, None], align_corners=False)[0, 0, 0]
        im = ten(img[..., ::-1].copy()).permute(2, 0, 1)[None]/255; col = torch.nn.functional.grid_sample(im, (torch.stack([(Q[:, 0]+.5)/Wd, (Q[:, 1]+.5)/H], 1)*2-1)[None, None], mode="bicubic", align_corners=False)[0, :, 0].T.clamp(0, 1)
        vote = torch.where(seen & (use_ > .9), ((face-.12)/.5).clamp(0, 1), torch.zeros_like(face)); pic, vt = np.zeros((R, R, 3), np.float32), np.zeros((R, R), np.float32); pic[yy, xx], vt[yy, xx] = col.cpu().numpy(), vote.cpu().numpy(); pics.append(pic); votes.append(vt)
    # ---- the side photos take on the light of the front one, and give way wherever the front one sees well
    base, sure = pics[0], votes[0]; clean = [sure*(cv2.erode((sure > 0).astype(np.uint8), np.ones((15, 15))) > 0)]
    for n in range(1, len(pics)):
        both = ((sure > .25) & (votes[n] > .25)).astype(np.float32); sm = lambda z: cv2.resize(z, (512, 512), interpolation=cv2.INTER_AREA); b = sm(both); lp = lambda z: cv2.GaussianBlur(z, (0, 0), 14); r = lp(sm(base*both[..., None]))/np.maximum(lp(sm(pics[n]*both[..., None])), 1e-4); okr = (lp(b) > .12).astype(np.float32); r = cv2.GaussianBlur(fill(np.clip(r, .45, 2.2), okr, 6), (0, 0), 10); pics[n] = np.clip(pics[n]*cv2.resize(r, (R, R), interpolation=cv2.INTER_CUBIC), 0, 1)
        diff = cv2.GaussianBlur(np.abs(pics[n]-base).mean(2)*both, (0, 0), 6)/np.maximum(cv2.GaussianBlur(both, (0, 0), 6), .05); w = votes[n]*(cv2.erode((votes[n] > 0).astype(np.uint8), np.ones((15, 15))) > 0)*np.where(both > 0, np.exp(-(diff/.12)**2), 1); clean.append(w)
        print(f"photo {use[n]}: light evened on {both.sum()/1e6:.2f} million dots, differs by {float((np.abs(pics[n]-base).mean(2)*both).sum()/max(both.sum(), 1)):.3f}"); base = np.where((sure > 0)[..., None], base, pics[n]); sure = np.maximum(sure, w)
    lead = np.clip((clean[0]-.45)/.25, 0, 1); lead = lead*lead*(3-2*lead); share = [np.maximum(lead, 1e-4*(clean[0] > 0))]
    rest = np.maximum(sum(w**4 for w in clean[1:]), 1e-9) if len(clean) > 1 else 1
    share += [(1-lead)*w**4/rest*(w > 0) for w in clean[1:]]; have = (sum(share) > 1e-5).astype(np.float32); pics = [fill(p, (w > 0).astype(np.float32)) for p, w in zip(pics, clean)]; full = join(pics, [s+1e-7 for s in share]); full = fill(np.clip(full, 0, 1), have)
    cv2.imwrite(out, (full[..., ::-1]*255).round().astype(np.uint8)); cv2.imwrite(out.replace(".png", "_have.png"), (have*255).astype(np.uint8)); print(f"painted {have[ids >= 0].mean()*100:.0f}% of the whole body's skin in {time.time()-t0:.0f} s", flush=True)
    # everything is saved. The graphics libraries can crash while they are unloaded (0xc0000409), and rebuild.sh would then stop here
    if os.name == "nt": import ctypes; k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), 0)
