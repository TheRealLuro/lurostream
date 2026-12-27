# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless"]
# ///
"""Turns the head scan into skin the hub can light itself: the light of the room is worked out from the shape of the head and taken away,
and the fine detail becomes a relief map (red: height, green: how matt, blue: eyes and lips that shine).
light.py <hero.npz> <scan.png> <skin.png> <relief.png>"""
import sys
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
from pictures import fill
TONE = np.array([.80, .60, .50]); HAIR = np.array([.36, .245, .155]); R = 4096
bases = lambda n: np.stack([np.ones(len(n)), n[:, 0], n[:, 1], n[:, 2], n[:, 0]*n[:, 1], n[:, 1]*n[:, 2], n[:, 0]*n[:, 2], n[:, 0]**2-n[:, 1]**2, 3*n[:, 2]**2-1], 1)
def room(colour, normal, keep):
    """The light that fell on the skin from every side: nine numbers for each colour, fitted to spots of plain skin."""
    X = bases(normal[keep]); firm = np.diag([0, .02, .02, .02, .2, .2, .2, .2, .2])*keep.sum(); w = np.ones(keep.sum())
    for _ in range(5): c = np.linalg.solve(X.T@(X*w[:, None])+firm, X.T@(colour[keep]*w[:, None])); miss = np.abs(X@c-colour[keep]).mean(1); w = 1/(1+(miss/np.median(miss))**2)
    return c

if __name__ == "__main__":
    hero, scan, out, relief = sys.argv[1:5]; d = np.load(hero); F, U, v, m = d["faces"], d["faces_uv"], d["rest"].astype(np.float64), d["mark"]; im = cv2.imread(scan)[..., ::-1].astype(np.float32)/255; have = cv2.imread(scan.replace(".png", "_have.png"), 0).astype(np.float32)/255
    n = np.zeros_like(v); c = np.cross(v[F[:, 1]]-v[F[:, 0]], v[F[:, 2]]-v[F[:, 0]]); [np.add.at(n, F[:, k], c) for k in range(3)]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    S = 1024; ids = np.full((S, S), -1, np.int32); T = np.stack([U[..., 0], 1-U[..., 1]], -1)*S-.5                                  # broad things are worked out small and scaled up
    for t, q in enumerate((T*16).round().astype(np.int32)): cv2.fillConvexPoly(ids, q, t, shift=4)
    on = ids >= 0; t = ids[on]; small = lambda x: cv2.resize(x, (S, S), interpolation=cv2.INTER_AREA); mid = lambda x: x[F[t]].mean(1)
    def spread(x, soft=2.): o = np.zeros((S, S), np.float32); o[on] = mid(x.astype(np.float32)); return cv2.resize(cv2.GaussianBlur(o, (0, 0), soft), (R, R), interpolation=cv2.INTER_LINEAR)
    at, N = mid(v), mid(n); near = lambda k, r: np.linalg.norm(at[:, None]-m[k][None], axis=2).min(1) < r; eyes, lips, brows = [33, 133, 159, 145, 263, 362, 386, 374], [61, 291, 0, 17, 13, 37, 267, 84, 314], [70, 105, 107, 300, 334, 336]
    lin = im**2.2; L = small(lin)[on]; plain = (small(have)[on] > .95) & (mid(d["hair"]) < .05) & (mid(d["beard"]) < .15) & ~near(eyes, 1.6) & ~near(lips, 1.8) & ~near(brows, 1.2) & (N[:, 2] > .1); c = room(L, N, plain); shade = np.maximum(bases(N)@c, .12*np.median(L[plain], 0))
    print("plain skin spots", int(plain.sum()), "| skin evenness before", (L[plain].std(0)/L[plain].mean(0)).round(2), "after", ((L/shade)[plain].std(0)/(L/shade)[plain].mean(0)).round(2))
    g = np.zeros((S, S, 3), np.float32); g[on] = shade; g = cv2.resize(cv2.GaussianBlur(fill(g, on.astype(np.float32), 8), (0, 0), 5), (R, R), interpolation=cv2.INTER_CUBIC); skin = lin/np.maximum(g, 1e-3)
    # what is left of the lamp and the screen shows as broad patches of colour: those are evened out, small marks stay
    s2 = small(skin); s2 = s2/np.median(s2[on][plain], 0); keep = np.zeros((S, S), np.float32); keep[on] = plain; keep = cv2.erode(keep, np.ones((3, 3))); broad = cv2.GaussianBlur(fill(s2, keep, 8), (0, 0), 16); skin = skin/np.median(small(skin)[on][plain], 0)/cv2.resize(broad**.85, (R, R), interpolation=cv2.INTER_CUBIC)
    # only the one big patch of photo counts; loose bits are cable, collar or shadow
    k_, lab, st, _ = cv2.connectedComponentsWithStats((small(have) > .5).astype(np.uint8)); have = have*cv2.resize((lab == 1+st[1:, 4].argmax()).astype(np.float32), (R, R), interpolation=cv2.INTER_LINEAR)
    # the whites of the eyes tell what colour the light really was: with it known, the skin gets its true tone
    e_ = np.zeros((R, R), np.uint8); cen_ = v[F].mean(1); P_ = np.stack([U[..., 0]*R, (1-U[..., 1])*R], -1)-.5
    for ring in ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]):
        r_ = (m[ring][:, :2]*1000).astype(np.float32); f_ = np.flatnonzero((np.linalg.norm(cen_-m[ring].mean(0), axis=1) < 2.2) & (cen_[:, 2] > 0))
        for q in f_:
            if cv2.pointPolygonTest(r_, (float(cen_[q, 0]*1000), float(cen_[q, 1]*1000)), True) > 40: cv2.fillConvexPoly(e_, (P_[q]*16).round().astype(np.int32), 255, shift=4)
    w_ = skin[e_ > 0]; g_ = w_.mean(1); w_ = w_[(g_ > np.percentile(g_, 55)) & (g_ < np.percentile(g_, 92))]; white = np.median(w_, 0); true = 1/white*np.array([1.0, .93, .93]); true = true/true.mean(); old = TONE**2.2; tone = true*old.mean(); tone = (.7*tone+.3*old); tone = tone*np.array([1, 1, 1])*(old.mean()/tone.mean()); print("whites of the eyes", white.round(2), "-> skin tone", (tone**(1/2.2)).round(3), "was", TONE); TONE = tone**(1/2.2)
    # what no photo saw: skin takes the owner's plain tone, the scalp the colour of the hair; both get grain so they do not look airbrushed
    hair, beard, far = spread(d["hair"]), spread(d["beard"]), spread(np.clip((np.linalg.norm(v-d["eye"], axis=1)-13)/5, 0, 1), 4); rng = np.random.default_rng(3); grain = sum(cv2.resize(rng.normal(size=(R//k, R//k)).astype(np.float32), (R, R), interpolation=cv2.INTER_CUBIC)*a for k, a in ((2, .035), (8, .025), (64, .03)))
    ok = cv2.erode((have > .5).astype(np.uint8), np.ones((9, 9))).astype(np.float32)*(1-(far > .98)); T_ = TONE**2.2; H_ = HAIR**2.2; plainish = (T_[None, None]*(1-hair[..., None]*.9)+H_*hair[..., None]*.9)*(1+grain[..., None]); plainish = plainish*(1-.33*np.clip(beard, 0, 1)[..., None]*(1-hair[..., None])*np.array([.8, 1, 1.15]))
    soft = cv2.GaussianBlur(cv2.erode(ok, np.ones((31, 31))), (0, 0), 14)[..., None]; body = skin*T_; body = np.where(ok[..., None] > 0, body, 0); near_ = fill(cv2.resize(body, (S, S), interpolation=cv2.INTER_AREA), cv2.resize(ok, (S, S), interpolation=cv2.INTER_AREA), 8); near_ = cv2.resize(near_, (R, R), interpolation=cv2.INTER_LINEAR); mix = .6*(1-far[..., None])*np.clip(1-hair*2, 0, 1)[..., None]; plainish = plainish*(1-mix)+near_*(1+grain[..., None])*mix
    full = np.where(soft > 0, body*soft+plainish*(1-soft), plainish); full = np.clip(full, .002, .95)
    # inside of the mouth: no photo sees it, and it belongs in the dark
    f = np.flatnonzero((np.linalg.norm(v[F].mean(1)-m[13], axis=1) < 5)); lip = m[13]; q = v[F[f]].mean(1); bag = f[(np.abs(q[:, 0]) < 2.9) & (np.abs(q[:, 1]-lip[1]) < 3) & (q[:, 2] < lip[2]-.95-.16*q[:, 0]**2) & (q[:, 2] > 2)]; dark = np.zeros((R, R), np.uint8); P = np.stack([U[..., 0]*R, (1-U[..., 1])*R], -1)-.5
    for p in (P[bag]*16).round().astype(np.int32): cv2.fillConvexPoly(dark, p, 255, shift=4)
    dk = cv2.GaussianBlur(dark.astype(np.float32)/255, (0, 0), 3)[..., None]; full = full*(1-dk)+np.array([.075, .012, .012])*dk; cv2.imwrite(out, (np.clip(full, 0, 1)**(1/2.2)*255)[..., ::-1].round().astype(np.uint8))
    # ---- relief: fine light and dark is read as high and low; hair is left out, it stands up by itself
    lum = np.log(np.maximum(full.mean(2), .004)); b = lambda s: cv2.GaussianBlur(lum, (0, 0), s); fine, crease = np.clip(b(.8)-b(4), -.25, .25), np.clip(b(3)-b(22), -.3, .3); poly = np.zeros((R, R), np.uint8); lp = np.zeros((R, R), np.uint8)
    face = np.flatnonzero((np.linalg.norm(v[F].mean(1)-d["eye"], axis=1) < 14) & (v[F].mean(1)[:, 2] > 0)); cen = v[F[face]].mean(1)
    for ring in ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]):
        r_ = (m[ring][:, :2]*1000).astype(np.float32); inside = [cv2.pointPolygonTest(r_, (float(x*1000), float(y*1000)), False) > 0 for x, y in cen[:, :2]]
        for p in (P[face[np.array(inside)]]*16).round().astype(np.int32): cv2.fillConvexPoly(poly, p, 255, shift=4)
    r_ = (m[[61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]][:, :2]*1000).astype(np.float32)
    for p in (P[face[np.array([cv2.pointPolygonTest(r_, (float(x*1000), float(y*1000)), False) > 0 for x, y in cen[:, :2]])]]*16).round().astype(np.int32): cv2.fillConvexPoly(lp, p, 255, shift=4)
    poly = cv2.morphologyEx(poly, cv2.MORPH_CLOSE, np.ones((25, 25))); eye, lipm = (cv2.GaussianBlur(x.astype(np.float32)/255, (0, 0), 3) for x in (poly, lp)); calm = (1-np.clip(hair*1.5, 0, 1))*(1-eye)*(1-dk[..., 0]); hgt = .5+(fine*.8*(1-.45*np.clip(beard, 0, 1))+crease*1.1)*calm; matt = np.clip(.47+.12*np.clip(beard, 0, 1)-.16*lipm+.05*grain/.04, .25, .8)*(1-eye)+.12*eye
    cv2.imwrite(relief, (np.clip(np.dstack([eye, matt, hgt]), 0, 1)*255).round().astype(np.uint8)); print("eye dots", int((poly > 0).sum()), "lip dots", int((lp > 0).sum()), "| skin tone now", np.median(full[(ok > 0) & (hair < .05) & (beard < .1)], 0).round(3)**(1/2.2))
