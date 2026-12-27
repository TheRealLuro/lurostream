# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "scipy"]
# ///
"""Sits the body at a desk and puts the hands anywhere. pose.py <mhr_model.pt> <work> <motion.npz> <talk|poses> <frames> <out.npz>
Head, chest and face come from the motion; legs and hands are solved, so new poses only need two hand positions and a face."""
import json, sys, time, numpy as np, torch; from scipy.ndimage import gaussian_filter1d as soft
t0 = time.time(); torch.set_num_threads(8); torch._C._jit_set_profiling_executor(False); torch._C._jit_set_profiling_mode(False); W, kind, T = sys.argv[2], sys.argv[4], int(sys.argv[5]); net = torch.jit.load(sys.argv[1], map_location="cpu"); ct = net.character_torch; N = json.load(open(W + "/names.json")); P, J = {n: i for i, n in enumerate(N["params"][:204])}, {n: i for i, n in enumerate(N["joints"])}
m, b = np.load(sys.argv[3]), np.load(W + "/build.npz"); q0 = torch.tensor(m["params"][:T]).float(); q0[:, b["scale_at"]] = torch.tensor(b["scales"]).float(); face = m["face"][:T].copy(); face[:, 12:14] = np.clip((face[:, 12:14] - .12) / .6, 0, 1); face[:, 68:70] = np.clip(face[:, 68:70] + .22 * (1 - face[:, 12:14]), 0, 1); face[:, 28:30] *= .5; arms = [P[f"{s}_{x}"] for s in "lr" for x in ("clavicle_rx", "clavicle_ry", "clavicle_rz", "uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")]; legs = [P[f"{s}_{x}"] for s in "lr" for x in ("upleg_twist", "upleg_ry", "upleg_rz", "knee_bend", "foot_bend")]
def bones(q): return ct.joint_parameters_to_skeleton_state(ct.model_parameters_to_joint_parameters(torch.cat([q, torch.zeros(len(q), 45)], 1)))[..., :3]
# one line for each pose: hand place (cm, person's left is +x), where the fingers point, where the thumb-to-little-finger side points, finger curl, face
F = lambda **k: k; desk = {"l": ((13, 113, 37), (-.25, -.05, 1), (1, 0, .2), .45), "r": ((-23, 113, 39), (.1, -.05, 1), (-1, -.15, .1), .35)}
smile = {32: .8, 33: .8, 4: .5, 5: .5}; wow = {22: .9, 23: .9, 66: .8, 67: .8, 68: .8, 69: .8, 24: .55, 34: .3, 35: .3, 36: .3, 37: .3}; laugh = {32: 1, 33: 1, 4: .8, 5: .8, 24: .45, 28: .5, 29: .5, 70: .4, 71: .4, 12: .35, 13: .35}; mad = {0: .9, 1: .9, 28: .5, 29: .5, 30: .5, 31: .5, 38: .5, 39: .5}
moves = {"desk": (desk, {}), "headset": ({"l": ((15.5, 152, 7), (-.15, 1, -.1), (.1, .1, -1), .25), "r": ((-15.5, 152, 7), (.15, 1, -.1), (-.1, .1, -1), .25)}, smile), "shocked": ({"l": ((21, 160, 15), (-.45, .9, -.2), (.9, .4, -.3), .15), "r": ((-21, 160, 15), (.45, .9, -.2), (-.9, .4, -.3), .15)}, wow), "point": ({"l": desk["l"], "r": ((-13, 141, 44), (.12, .05, 1), (-.25, -1, 0), "point")}, laugh), "win": ({"l": ((25, 152, 20), (-.1, 1, .1), (.35, 0, -1), 1.0), "r": ((-25, 152, 20), (.1, 1, .1), (-.35, 0, -1), 1.0)}, {**laugh, 24: .7}), "shrug": ({"l": ((37, 124, 24), (.75, .15, .6), (.6, .1, -.8), .2), "r": ((-37, 124, 24), (-.75, .15, .6), (-.6, .1, -.8), .2)}, {22: .6, 23: .6, 66: .6, 67: .6, 30: .6, 31: .6, 40: .3, 41: .3}), "chin": ({"l": desk["l"], "r": ((-7, 137, 21), (.35, .9, .05), (-.6, .2, -.75), .85)}, {0: .4, 1: .4, 28: .3, 29: .3})}
order = [("desk", T)] if kind == "talk" else [("desk", 20), ("headset", 52), ("shocked", 52), ("point", 52), ("win", 52), ("shrug", 50), ("chin", 50), ("desk", 32)]
if kind not in ("talk", "poses"): order = [(kind, T)]
lab = [n for n, k in order for _ in range(k)][:T]; lab += [lab[-1]] * (T - len(lab)); S = 3.2 if len(order) > 1 else .01; sm = lambda x: soft(np.array(x, float), S, axis=0, mode="nearest")
hand = {s: [sm([moves[n][0][s][k] for n in lab]) for k in range(3)] for s in "lr"}; curl = {s: sm([1.0 if moves[n][0][s][3] == "point" else moves[n][0][s][3] for n in lab]) for s in "lr"}; first = {s: sm([0.0 if moves[n][0][s][3] == "point" else moves[n][0][s][3] for n in lab]) for s in "lr"}
if kind == "talk": t = np.arange(T) / 30; hand["r"][0] = hand["r"][0] + np.stack([1.6 * np.sin(1.7 * t) + .9 * np.sin(4.1 * t + 1), 0 * t, 1.1 * np.sin(2.3 * t + 2)], 1); hand["l"][0] = hand["l"][0] + np.stack([.3 * np.sin(1.1 * t), .2 * np.sin(2.9 * t), .3 * np.sin(1.9 * t)], 1)
else:
    f = np.zeros((T, 72)); [f.__setitem__((i, k), v) for i, n in enumerate(lab) for k, v in moves[n][1].items()]; f = sm(f); on = sm([[float(n != "desk")] for n in lab]); keep = [12, 13]; blink = face[:, keep].copy(); face = np.clip(face * (1 - .75 * on) + f, 0, 1); face[:, keep] = np.maximum(blink, f[:, keep])
# curled fingers: which way each joint closes is read from the hand itself
q = q0.clone(); fingers = [f"{x}{k}_rz" for x in ("index", "middle", "ring", "pinky") for k in (1, 2, 3)]; base = torch.zeros(1, 204); base[0, b["scale_at"]] = torch.tensor(b["scales"]).float()
with torch.no_grad():
    r = bones(base)[0]
    for s in "lr":
        palm = torch.linalg.cross(r[J[s + "_index1"]] - r[J[s + "_wrist"]], r[J[s + "_pinky1"]] - r[J[s + "_wrist"]]); palm = palm * (1 if s == "l" else -1); palm = palm if palm[1] < 0 else -palm
        for n in fingers: x = base.clone(); x[0, P[f"{s}_{n}"]] = .5; tip = J[f"{s}_{n.split('_')[0][:-1]}_null"]; way = float(torch.sign((bones(x)[0, tip] - r[tip]) @ palm)); q[:, P[f"{s}_{n}"]] = torch.tensor(way * 1.35 * (first if "index" in n else curl)[s]).float()
free = arms + legs; lim = ct.parameter_limits; keep = lim.minmax_parameter_index < 204; lo, hi, li = lim.minmax_min[keep], lim.minmax_max[keep], lim.minmax_parameter_index[keep]; ten = lambda a: torch.tensor(np.array(a)).float(); unit = torch.nn.functional.normalize
leg = {s: [ten([k * .22, -.04, 1]), ten([k * .05, -1, .12]), ten([k * .15, -.25, 1])] for s, k in (("l", 1), ("r", -1))}; x0 = torch.zeros(T, len(free)); x = torch.nn.Parameter(x0.clone()); opt = torch.optim.Adam([x], lr=.05); step = 170
q[:, legs] = 0; init = {"elbow_bend": 1.2}
with torch.no_grad(): x[:, [free.index(P[s + "_elbow_bend"]) for s in "lr"]] = 1.2
for k in range(step):
    for g in opt.param_groups: g["lr"] = .07 * min(1, 2 * (1 - k / step))
    p = q.clone(); p[:, free] = x; s_ = bones(p); l = 0; miss = []
    for s, sg in (("l", 1), ("r", -1)):
        w = s_[:, J[s + "_wrist"]]; d = w - ten(hand[s][0]); miss.append(d.norm(dim=1)); l = l + (d ** 2).sum(1).mean() * .02
        l = l + (1 - (unit(s_[:, J[s + "_middle1"]] - w, dim=1) * unit(ten(hand[s][1]), dim=1)).sum(1)).mean() * 1.2 + (1 - (unit(s_[:, J[s + "_pinky1"]] - s_[:, J[s + "_index1"]], dim=1) * unit(ten(hand[s][2]), dim=1)).sum(1)).mean() * .6
        el = unit(s_[:, J[s + "_lowarm"]] - s_[:, J[s + "_uparm"]], dim=1); l = l + (1 - (el * unit(ten([sg * .4, -.9, .15]), dim=0)).sum(1)).mean() * .15
        for a, c, v in (("upleg", "lowleg", 0), ("lowleg", "foot", 1), ("foot", "ball", 2)): l = l + (1 - (unit(s_[:, J[f"{s}_{c}"]] - s_[:, J[f"{s}_{a}"]], dim=1) * unit(leg[s][v], dim=0)).sum(1)).mean()
    y = p[:, li]; l = l + 6 * (torch.relu(lo - y) ** 2 + torch.relu(y - hi) ** 2).sum(1).mean() + .012 * (x[:, :len(arms)] ** 2).sum(1).mean() + .25 * (x[:, [0, 1, 2, 10, 11, 12]] ** 2).sum(1).mean() + (25 * ((x[2:] - 2 * x[1:-1] + x[:-2]) ** 2).sum(1).mean() if T > 2 else 0)
    opt.zero_grad(); l.backward(); opt.step()
p = p.detach().numpy(); hold = [i for i, n in enumerate(lab) if i > 12 and n == lab[max(0, i - 12)]]; print(kind, T, "frames | hands off target, cm:", [round(float(x_[hold if hold else slice(None)].mean()), 1) for x_ in miss], "|", round(time.time() - t0), "s"); np.savez(sys.argv[6], params=p, face=face, label=np.array(lab))
