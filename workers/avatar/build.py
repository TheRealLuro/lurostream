# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "scipy"]
# ///
"""Athletic body under the owner's own head: searches MHR's body shapes for the wanted girths, keeps face, shoulders and height."""
import json, sys, numpy as np, torch; from scipy.spatial import ConvexHull
W = sys.argv[1]; torch.manual_seed(0); net = torch.jit.load(sys.argv[2], map_location="cpu"); N = json.load(open(W + "/names.json")); J = {n: i for i, n in enumerate(N["joints"])}; names = N["joints"]; sk = net.character_torch.linear_blend_skinning; F = net.character_torch.mesh.faces.numpy()
nv = 18439; best = np.zeros(nv); own = np.zeros(nv, int)
for v, j, w in zip(sk.vert_indices_flattened.numpy(), sk.skin_indices_flattened.numpy(), sk.skin_weights_flattened.numpy()):
    if w > best[v]: best[v], own[v] = w, j
part = np.array([names[j] for j in own]); is_ = lambda *k: np.array([any(x in p for x in k) for p in part])
trunk, arm, leg, neck = is_("spine", "root", "clavicle") | is_("upleg"), {s: np.array([p.startswith(s + "_uparm") for p in part]) for s in "lr"}, None, is_("c_neck")
fit = np.load(W + "/fit2.npz"); base = torch.zeros(1, 204); base[0, fit["scale_at"]] = torch.tensor(fit["scales"]); id0 = torch.tensor(fit["ident"]); Z = torch.zeros(1, 72)
def model(i, q=base): v, s = net(i[None], q, Z, False); return v[0], s[0, :, :3]
def hull(p): h = ConvexHull(p.detach().numpy()).vertices; c = p[h]; return (c - torch.roll(c, 1, 0)).norm(dim=1).sum()
def girth(v, mask, y, band=1.2): k = np.flatnonzero(mask & (np.abs(v[:, 1].detach().numpy() - y) < band)); return hull(v[k][:, [0, 2]]), v[k]
def limb(v, s, side, a, b, t, mask):
    A, B = s[J[f"{side}_{a}"]], s[J[f"{side}_{b}"]]; d = (B - A) / (B - A).norm(); x = v - A; h = x @ d; L = (B - A).norm(); k = np.flatnonzero(mask & (np.abs((h / L).detach().numpy() - t) < .06)); c = x[k] - h[k, None] * d; u = torch.linalg.cross(d, torch.tensor([0., 0, 1])); u = u / u.norm(); w = torch.linalg.cross(d, u); return hull(torch.stack([c @ u, c @ w], 1))
LEVELS = {"hips": ("l_upleg", -3), "low belly": ("l_upleg", 5), "belly": ("c_spine0", 6), "waist": ("c_spine1", 0), "high waist": ("c_spine1", 6), "ribs": ("c_spine2", 0), "high ribs": ("c_spine2", 7), "chest": ("c_spine3", -7)}
def tape(i):
    v, s = model(i); y = lambda n: float(s[J[n], 1]); m = {}; torso = trunk & (np.abs(v[:, 0].detach().numpy()) < 17.5)
    for n, h in LEVELS.items():
        base_, up = h; g, p = girth(v, torso if n == "chest" else trunk, y(base_) + up); m[n] = g; m[n + " deep"] = p[:, 2].max() - p[:, 2].min()
    m["upper arm"] = (limb(v, s, "l", "uparm", "lowarm", .5, arm["l"]) + limb(v, s, "r", "uparm", "lowarm", .5, arm["r"])) / 2; k = arm["l"] | arm["r"] | trunk; m["shoulders"] = v[k & (v[:, 1].detach().numpy() > y("l_uparm") - 6)][:, 0].abs().max() * 0 + (s[J["l_uparm"], 0] - s[J["r_uparm"], 0]); m["thigh"] = limb(v, s, "l", "upleg", "lowleg", .25, np.array([p.startswith("l_upleg") for p in part])); t = v[torch.tensor(F).long()] / 100; m["litres"] = (t[:, 0] * torch.linalg.cross(t[:, 1], t[:, 2])).sum() / 6 * 1000; m["height"] = v[:, 1].max() - v[:, 1].min(); return m, v
goal = {"hips": (97, 1), "low belly": (90, 1), "belly": (84.5, 1.5), "waist": (83, 1.5), "high waist": (85.5, 1.5), "ribs": (91, 1.5), "high ribs": (98, 1.5), "chest": (103, 1.5), "hips deep": (24, .7), "low belly deep": (21.5, 1), "belly deep": (20.5, 1), "waist deep": (20.5, 1), "high waist deep": (21.5, 1), "ribs deep": (22.5, 1), "chest deep": (24.5, .7), "upper arm": (35.5, 1.5), "thigh": (57, .4), "litres": (72, .4)}
show = lambda n, i: print(f"{n:9}", {k: round(float(x), 1) for k, x in tape(i)[0].items() if "deep" not in k or k == "belly deep"}); show("plain", torch.zeros(45)); show("last", id0)
x = torch.nn.Parameter(id0[:20].clone()); opt = torch.optim.Adam([x], lr=.12); face = (np.isin(own, [J["c_head"], J["c_jaw"]])); v0 = model(id0)[0].detach()
for k in range(120):
    for g in opt.param_groups: g["lr"] = .12 * min(1, 2 * (1 - k / 120))
    i = torch.cat([x, id0[20:]]); m, v = tape(i); hd = v[face] - v[face].mean(0) - (v0[face] - v0[face].mean(0)); l = sum(w * ((m[n] - t) / t * 20) ** 2 for n, (t, w) in goal.items()) + .25 * (x ** 2).sum() + 4 * (torch.relu(x.abs() - 2) ** 2).sum() + 4 * (hd ** 2).sum(1).mean(); opt.zero_grad(); l.backward(); opt.step()
i = torch.cat([x, id0[20:]]).detach(); show("athletic", i); print("coefs", i[:20].numpy().round(1), "| face moved, mm", (10 * hd.norm(dim=1).mean()).item())
np.savez(W + "/build.npz", ident=i.numpy(), scale_at=fit["scale_at"], scales=fit["scales"], part=part, own=own)
for n, q in (("shape0", id0), ("shape1", i)):
    v = model(q)[0].detach().numpy(); open(f"{W}/{n}.obj", "w").writelines(["v %f %f %f\n" % tuple(p / 100) for p in v] + ["f %d %d %d\n" % tuple(t + 1) for t in F])
