# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "opencv-python-headless"]
# ///
"""Wraps a real shirt from one photo round the 3D shirt, with its folds, seams and print. What the photo does not show keeps the painted cloth.
shirt.py <mhr_model.pt> <work> <dressed.npz: the 3D shirt in the pose of that photo> <photo number> <outfit> <out.png>"""
import json, sys
import cv2, numpy as np, torch
from pictures import fill
def read(im, at):
    """The colours of a picture at a long list of places."""
    g = np.pad(at.astype(np.float32), ((0, -len(at) % 4096), (0, 0))).reshape(-1, 4096, 2); return cv2.remap(im, g[..., 0], g[..., 1], cv2.INTER_LINEAR).reshape(-1, *im.shape[2:])[:len(at)]
model, W, dressed, i, outfit, out = *sys.argv[1:4], int(sys.argv[4]), *sys.argv[5:7]; R = 2048; a, b, d = np.load(W+"/fit2.npz"), np.load(W+"/build.npz"), np.load(dressed)
net = torch.jit.load(model, map_location="cpu"); J = {n: k for k, n in enumerate(json.load(open(W+"/names.json"))["joints"])}; q = torch.tensor(a["params"][i])[None].float(); q[:, b["scale_at"]] = torch.tensor(b["scales"]).float()
with torch.no_grad(): root = net(torch.tensor(b["ident"])[None].float(), q, torch.tensor(a["face"][i])[None].float(), True)[1][0, J["root"], :3].numpy()
r = a["r6"][i]; x = r[:3]/np.linalg.norm(r[:3]); y = r[3:]-(x*r[3:]).sum()*x; y /= np.linalg.norm(y); Rm = np.stack([x, y, np.cross(x, y)], 1); cam = lambda v: ((v-root)/100)@Rm.T+a["move"][i]
img = cv2.imdecode(np.fromfile(str(a["name"][i]), np.uint8), cv2.IMREAD_COLOR).astype(np.float32)/255; H, Wd = img.shape[:2]; big = Wd/a["size"][i][1]; focal = float(a["focal"][i])*big; tri, uv = d["cloth_faces"], d["cloth_uv"]; v = cam(d["cloth"][0].astype(np.float64)); body = cam(d["body"][0].astype(np.float64))
n = np.zeros_like(v); f = np.cross(v[tri[:, 1]]-v[tri[:, 0]], v[tri[:, 2]]-v[tri[:, 0]]); [np.add.at(n, tri[:, k], f) for k in range(3)]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); face = -(n*v/np.linalg.norm(v, axis=1, keepdims=True)).sum(1); face = face*np.sign(np.median(face[(v[:, 2] < np.median(v[:, 2]))]))
ids = np.full((R, R), -1, np.int32); P = np.stack([uv[..., 0], 1-uv[..., 1]], -1)*R-.5
for t, p in enumerate((P*16).round().astype(np.int32)): cv2.fillConvexPoly(ids, p, t, shift=4)
yy, xx = np.nonzero(ids >= 0); t = ids[yy, xx]; A, B, C = P[t, 0], P[t, 1], P[t, 2]; den = (B[:, 0]-A[:, 0])*(C[:, 1]-A[:, 1])-(C[:, 0]-A[:, 0])*(B[:, 1]-A[:, 1]); den = np.where(np.abs(den) < 1e-9, 1e-9, den); w1 = ((xx-A[:, 0])*(C[:, 1]-A[:, 1])-(C[:, 0]-A[:, 0])*(yy-A[:, 1]))/den; w2 = ((B[:, 0]-A[:, 0])*(yy-A[:, 1])-(xx-A[:, 0])*(B[:, 1]-A[:, 1]))/den; w = np.clip(np.stack([1-w1-w2, w1, w2], 1), 0, 1); w /= w.sum(1, keepdims=True)
dot = lambda z: (z[tri[t]]*w.reshape(-1, 3, *[1]*(z.ndim-1))).sum(1); p3, fc = dot(v), dot(face); q2 = p3[:, :2]/p3[:, 2:]*focal+np.array([Wd/2, H/2])
st = 12; z = np.full((H//st+2, Wd//st+2), 99.); ok = (body[:, 2] > .1); g = (body[:, :2]/body[:, 2:]*focal+np.array([Wd/2, H/2]))//st; g = g.astype(int); ok &= (g >= 0).all(1) & (g[:, 0] < z.shape[1]) & (g[:, 1] < z.shape[0]); np.minimum.at(z, (g[ok, 1], g[ok, 0]), body[ok, 2]); z = cv2.erode(z.astype(np.float32), np.ones((3, 3)))
gi = np.clip((q2//st).astype(int), 0, [z.shape[1]-1, z.shape[0]-1]); inside = (q2 > 4).all(1) & (q2[:, 0] < Wd-5) & (q2[:, 1] < H-5); seen = inside & (p3[:, 2] < z[gi[:, 1], gi[:, 0]]+.05); parts = {}
for m in ("outfit", "neutral"): parts.update(dict(zip(np.load(f"{W}/{m}.npz")["name"], np.load(f"{W}/{m}_parts.npz")["parts"])))
c = a["crop"][i]*2; pm = cv2.erode((parts[str(a["name"][i])] == 4).astype(np.uint8), np.ones((5, 5))).astype(np.float32); u = q2/big*np.array([c[0, 0], c[1, 1]])+c[:, 2]; cloth = read(pm, u/512*np.array(pm.shape[::-1])-.5) > .8
# the headset cable lies on the shirt in the photo, and the hub draws its own: thin dark lines on the light cloth are closed
low = cv2.GaussianBlur(cv2.resize(img, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA).mean(2), (0, 0), 1); h4, w4 = low.shape; wide = cv2.GaussianBlur(low, (0, 0), 14); hat = (cv2.morphologyEx(low, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))-low)/np.maximum(wide, .02)
pmask = cv2.warpAffine(pm, np.array([[c[0, 0]*pm.shape[1]/512/(big/4), 0, c[0, 2]*pm.shape[1]/512], [0, c[1, 1]*pm.shape[0]/512/(big/4), c[1, 2]*pm.shape[0]/512]]), (w4, h4), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP); rb = cv2.GaussianBlur(cv2.resize(img, (w4, h4), interpolation=cv2.INTER_AREA), (0, 0), 1); rb = rb[..., 2]/np.maximum(rb[..., 0], .02); red = rb/np.maximum(cv2.medianBlur(np.clip(rb*60, 0, 255).astype(np.uint8), 41)/60, .05); line = (((hat > .34) | ((red > 1.22) & (hat > .10))) & (cv2.erode(pmask, np.ones((9, 9))) > .5) & (wide > .10)).astype(np.uint8); line = cv2.morphologyEx(line, cv2.MORPH_CLOSE, np.ones((5, 5))); k, lab, stt, _ = cv2.connectedComponentsWithStats(line, connectivity=8)
tall = [n for n in range(1, k) if max(stt[n, 2], stt[n, 3]) > 22 and stt[n, 4] < .3*stt[n, 2]*stt[n, 3]+400]; mask = cv2.resize(cv2.dilate(np.isin(lab, tall).astype(np.uint8), np.ones((9, 9))), (Wd, H), interpolation=cv2.INTER_NEAREST); share = float(mask.mean()/max(pmask.mean(), 1e-6)); print("cable covers", round(share*100, 1), "% of the shirt in the photo")
if 0 < share < .12: img = cv2.inpaint((img*255).astype(np.uint8), mask, 7, cv2.INPAINT_TELEA).astype(np.float32)/255
col = read(img, q2)
vote = np.where(seen & cloth, np.clip((fc-.18)/.3, 0, 1), 0); pic, vt = np.zeros((R, R, 3), np.float32), np.zeros((R, R), np.float32); pic[yy, xx], vt[yy, xx] = col, vote; vt = cv2.morphologyEx(vt, cv2.MORPH_CLOSE, np.ones((9, 9))); painted = cv2.imread(f"{W}/av/{outfit}.png").astype(np.float32)/255; painted = cv2.resize(painted, (R, R))
# the lamp is evened out over the shirt; folds are small and stay. Light cloth is brought to the tone of the painted one
lin, pl = pic**2.2, painted**2.2; have = cv2.erode((vt > .3).astype(np.uint8), np.ones((5, 5))).astype(np.float32); lum = lin.mean(2); light = (have > 0) & (lum > np.percentile(lum[have > 0], 45)); s = 512; sm = lambda q: cv2.resize(q, (s, s), interpolation=cv2.INTER_AREA); fine = lin/np.maximum(lum[..., None], 1e-4)
broad = cv2.resize(cv2.GaussianBlur(fill(sm(lin), sm((light & (have > 0)).astype(np.float32)) > .9, 6) if light.sum() else sm(lin), (0, 0), 17), (R, R), interpolation=cv2.INTER_CUBIC); tone = np.median(pl[(pl.mean(2) > np.percentile(pl[ids >= 0].mean(1), 60)) & (ids >= 0)], 0); even = lin.mean(2, keepdims=True)/np.maximum(broad.mean(2, keepdims=True), 1e-3); even = np.clip(even, 1e-3, 1.4)**.6*tone;                      # the cloth has one colour: only light and dark come from the photo
soft = cv2.GaussianBlur(cv2.erode(have, np.ones((21, 21))), (0, 0), 16)[..., None]; full = even*soft+pl*(1-soft); holes = (soft[..., 0] > .02) & (vt <= 0); full[holes] = pl[holes]
# black cloth is black: what glints on it in the photo is the lamp
dark = cv2.GaussianBlur((cv2.GaussianBlur(pl.mean(2), (0, 0), 6) < .06).astype(np.float32), (0, 0), 3)[..., None]; full = full*(1-dark)+(pl*.75+np.minimum(full, .10)*.25)*dark
# the shade of the real collar and chin is in the photo too, but the hub casts its own
row = np.arange(R)[:, None]; seen_ = np.nonzero((soft[..., 0] > .3).any(1))[0]; under = np.clip((row-(seen_.max()-.30*(seen_.max()-seen_.min())))/(.12*(seen_.max()-seen_.min())), 0, 1)[..., None]*soft; full = full*(1-under*.85)+pl*under*.85
# the cable lay on one side of the chest only: that side takes the folds of the other one, fainter so the two do not look like a mirror
mid_ = R//4; half = np.arange(mid_); flip = full.copy(); flip[:, mid_-1-half] = full[:, mid_+half]; flip = np.exp(np.log(np.maximum(flip, 1e-4))*.75+np.log(np.maximum(cv2.GaussianBlur(flip, (0, 0), 25), 1e-4))*.25)
x_ = np.clip((mid_+30-np.arange(R))/60, 0, 1)[None, :, None]; x_ = x_*x_*(3-2*x_)*(np.arange(R) < mid_+40)[None, :, None]; front_ = cv2.GaussianBlur(((soft[..., 0] > .02) | (np.pad(soft[:, mid_:2*mid_, 0][:, ::-1], ((0, 0), (0, R-mid_))) > .02)).astype(np.float32), (0, 0), 3)[..., None]; full = full*(1-x_*front_)+flip*x_*front_; full[ids < 0] = pl[ids < 0]
# where the cloth changes colour comes from the 3D shirt. On black cloth the photo only gives its folds, and light cloth is light right up to the seam
black = cv2.GaussianBlur(pl.mean(2), (0, 0), 6) < .06; b_ = cv2.GaussianBlur(cv2.morphologyEx(black.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5))).astype(np.float32), (0, 0), 1.2)[..., None]; k_ = black.astype(np.float32); lum_ = np.maximum(full.mean(2), 1e-4); mean_ = cv2.GaussianBlur(lum_*k_, (0, 0), 14)/np.maximum(cv2.GaussianBlur(k_, (0, 0), 14), 1e-3)
fold_ = np.clip(cv2.GaussianBlur(lum_, (0, 0), 2)/np.maximum(mean_, 1e-4), .7, 1.5)[..., None]; near_ = cv2.GaussianBlur(cv2.dilate(k_, np.ones((61, 61))), (0, 0), 12)[..., None]; pale = np.maximum(full, pl*.86); full = full*(1-near_)+pale*near_; full = full*(1-b_)+pl*fold_*b_
cv2.imwrite(out, (np.clip(full, 0, 1)**(1/2.2)*255).round().astype(np.uint8)); print(outfit, f"real cloth from the photo on {have[ids >= 0].mean()*100:.0f}% of the shirt")
