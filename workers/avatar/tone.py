# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless"]
# ///
"""Cleans the scanned skin without smoothing it: every pore, whisker and wrinkle of the photo stays, only stains of colour go.
tone.py <hero.npz> <skin.png> <skin out.png> <irises.json>      (relief.png and scan_have.png lie beside skin.png; relief_tone.png is written there)
Also takes the lamp's reflection out of the eyes, because the hub draws its own, and writes where the irises are.
brows.png, beside the result, says where the photo shows hairs in the brows."""
import json, sys
import cv2, numpy as np
R, S = 4096, 1024
LIPS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
EYES = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249])

def blur(x, s):
    """A wide blur done small, so it stays quick."""
    k = max(1, int(s//4)); y = cv2.resize(x, None, fx=1/k, fy=1/k, interpolation=cv2.INTER_AREA) if k > 1 else x
    y = cv2.GaussianBlur(y, (0, 0), s/k); return cv2.resize(y, x.shape[1::-1], interpolation=cv2.INTER_LINEAR) if k > 1 else y
def within(x, w, s): g = blur(w, s); return blur(x*w[..., None], s)/np.maximum(g, 1e-3)[..., None]
BROWS = ([70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276])
def calm(lab, w, wide=.65, mid=.35):
    """Pulls stains of colour back to the skin's own colour. Light and dark (the first number) are not touched, nor is anything fine."""
    a, b = within(lab[..., 1:], w, 8), within(lab[..., 1:], w, 60); own = np.median(b[w > .9], 0); out = lab.copy(); out[..., 1:] -= (b-own)*wide+(a-b)*mid; return out, own
def unlit(im, at, r):
    """Fills the lamp's glint on an iris with the iris around it."""
    x, y, r = int(at[0]), int(at[1]), int(r*1.1); c = im[y-r:y+r, x-r:x+r].copy(); g = c.mean(2); yy, xx = np.mgrid[-r:r, -r:r]; inside = np.hypot(yy, xx) < r*.62
    hot = (inside & (g > np.median(g[inside])+22)).astype(np.uint8); hot = cv2.dilate(hot, np.ones((7, 7), np.uint8)); im[y-r:y+r, x-r:x+r] = cv2.inpaint(c, hot, 9, cv2.INPAINT_TELEA); return int(hot.sum())

if __name__ == "__main__":
    hero, skin, out, where = sys.argv[1:5]; d = np.load(hero); F, U, v, m = d["faces"], d["faces_uv"], d["rest"].astype(np.float64), d["mark"]; im = cv2.imread(skin); cen = v[F].mean(1); P = np.stack([U[..., 0]*R, (1-U[..., 1])*R], -1)
    front = np.flatnonzero((np.linalg.norm(cen-d["eye"], axis=1) < 16) & (cen[:, 2] > 0))
    irises = []
    for c in (468, 473):
        t = front[np.linalg.norm(cen[front]-m[c], axis=1).argmin()]; A, B, C = v[F[t]]; M = np.stack([B-A, C-A], 1); ab = np.linalg.lstsq(M, m[c]-A, rcond=None)[0]; q = P[t]; at = q[0]+ab[0]*(q[1]-q[0])+ab[1]*(q[2]-q[0])
        r = np.linalg.norm(m[c+1:c+5]-m[c], axis=1).mean()*np.sqrt(abs(np.linalg.det(np.stack([q[1]-q[0], q[2]-q[0]])))/np.linalg.norm(np.cross(B-A, C-A)))
        # the photo knows better than the face points where the dark ring lies: slide and grow the circle until the step from iris to white is largest
        g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)[int(at[1]-2*r):int(at[1]+2*r), int(at[0]-2*r):int(at[0]+2*r)].astype(np.float32), (0, 0), 2); an = np.r_[np.linspace(-.6, .6, 13), np.pi+np.linspace(-.6, .6, 13), -np.pi/2+np.linspace(-.5, .5, 11)]; best = (-1, at, r)
        for k in np.arange(.75, 1.3, .03):
            for dx in range(-14, 15, 2):
                for dy in range(-10, 11, 2):
                    X, Y = 2*r+dx+np.cos(an)*r*k, 2*r+dy+np.sin(an)*r*k; ix = lambda q_: np.clip(np.stack([2*r+dy+np.sin(an)*r*k*q_, 2*r+dx+np.cos(an)*r*k*q_]).astype(int), 0, g.shape[0]-1); s = float(np.minimum(g[tuple(ix(1.12))]-g[tuple(ix(.9))], 60).mean())
                    if s > best[0]: best = (s, at+[dx, dy], r*k)
        _, at, r = best; glint = unlit(im, at, r); irises.append([float(at[0]/R), float(1-at[1]/R), float(r/R)]); print("iris at", at.round(), "radius", round(float(r), 1), "dots, step", round(best[0], 1), "| glint dots filled", glint)
    json.dump(irises, open(where, "w"))
    def paint(x, soft):
        o = np.zeros((S, S), np.float32)
        for q, c in zip((P/4*16).round().astype(np.int32), np.clip(x, 0, 1)[F].mean(1)): cv2.fillConvexPoly(o, q, float(c), shift=4)
        return cv2.resize(cv2.GaussianBlur(o, (0, 0), soft), (R, R), interpolation=cv2.INTER_LINEAR)
    def zone(rings, grow, soft):
        o = np.zeros((S, S), np.uint8)
        for ring in rings:
            q = (m[ring][:, :2]*1000).astype(np.float32); n = front[np.linalg.norm(cen[front]-m[ring].mean(0), axis=1) < 5]
            for t in n:
                if cv2.pointPolygonTest(q, (float(cen[t, 0]*1000), float(cen[t, 1]*1000)), True) > -grow*1000: cv2.fillConvexPoly(o, (P[t]/4*16).round().astype(np.int32), 1, shift=4)
        return cv2.resize(cv2.GaussianBlur(o.astype(np.float32), (0, 0), soft), (R, R), interpolation=cv2.INTER_LINEAR)
    lab = cv2.cvtColor(im.astype(np.float32)/255, cv2.COLOR_BGR2LAB); lips, eye = zone([LIPS], .05, 2), zone(EYES, .1, 1.5); hair = paint(d["hair"], 6); face = paint((np.linalg.norm(v-d["eye"], axis=1) < 19).astype(np.float32), 8)
    w = np.clip(1-np.maximum.reduce([lips*1.5, eye*1.5, hair*2]), 0, 1)*face*(lab[..., 0] > 12); done, own = calm(lab, np.maximum(w, 1e-4)); k = np.clip(w*1.2, 0, 1)[..., None]; new = lab*(1-k)+done*k
    # the whites of the eyes took the colour of the screen
    white = (np.clip((new[..., 0]-50)/14, 0, 1)*np.clip((20-np.hypot(new[..., 1], new[..., 2]))/6, 0, 1)*np.clip(eye*1.3, 0, 1))
    for u_, v_, r_ in irises: yy, xx = np.ogrid[:R, :R]; white = white*np.clip((np.hypot(xx-u_*R, yy-(1-v_)*R)/(r_*R)-.98)/.12, 0, 1)
    white = white.astype(np.float32); new[..., 1] += (new[..., 1]*.2+2.4-new[..., 1])*white; new[..., 2] += (new[..., 2]*.3+3.6-new[..., 2])*white
    # pale strokes on the forehead are hairs that caught the light, not skin
    top = paint(np.clip((v[:, 1]-m[[105, 334], 1].max()-.4)/.5, 0, 1)*(v[:, 2] > 2), 5)*k[..., 0]; L = new[..., 0]; fine = L-blur(L, 14); new[..., 0] = L-np.clip(fine-1.5, 0, None)*.9*top
    # soft grey blotches between the size of a pore and that of a cheek look like dirt once the hub's own light is on them
    bare = k[..., 0]*(1-np.clip(paint(d["beard"], 5)*1.4, 0, 1)); new[..., 0] -= (blur(new[..., 0], 5)-blur(new[..., 0], 26))*.45*bare
    # blood near the surface: the photo's cold screen light had drained it
    near = lambda q, s: np.exp(-np.minimum.reduce([((v-m[i])**2).sum(1) for i in q])/s**2); rose = paint(np.clip(near((50, 280), 2.3)*.8+near((4,), 1.4)+near((98, 327), .8)*.5, 0, 1), 6)
    new[..., 1] += k[..., 0]*(2.6+2.6*rose); new[..., 2] += k[..., 0]*(3.0+.6*rose); new[..., 0] -= k[..., 0]*rose*1.2
    new[..., 1] -= lips*np.clip(new[..., 1]-own[0]-14, 0, None)*.5; new[..., 1] += lips*3; new[..., 2] += lips*4.5; new[..., 0] -= lips*5
    area = zone(BROWS, .45, 4); L0 = lab[..., 0]; under = within(np.dstack([L0, L0]), np.maximum(w*(1-area), 1e-3), 70)[..., 0]; cv2.imwrite(out.rsplit("/", 1)[0]+"/brows.png", (np.clip((under-blur(L0, 3)-9)/12, 0, 1)*np.clip(area*1.6-.6, 0, 1)*255).round().astype(np.uint8)[::2, ::2])
    # the rim of the photo: the headset and its shadow lay there, and left a dark crust from the temple to the jaw
    home = skin.rsplit("/", 1)[0]; have = (cv2.imread(home+"/scan_have.png", 0) > 127).astype(np.uint8); have = cv2.resize(have, (R, R), interpolation=cv2.INTER_NEAREST); deep = cv2.erode(cv2.resize(have, (S, S), interpolation=cv2.INTER_NEAREST), np.ones((41, 41), np.uint8)).astype(np.float32); aside = paint(np.clip((np.abs(v[:, 0])-4.6)/1.6, 0, 1), 6)
    rim = cv2.resize(1-cv2.GaussianBlur(deep, (0, 0), 7), (R, R), interpolation=cv2.INTER_LINEAR)*face*(1-np.clip(lips+eye, 0, 1))*aside; good = np.maximum(w*(1-rim), 1e-4); flat = within(new, good, 90); beard = np.clip(paint(d["beard"], 5), 0, 1); flat[..., 0] -= beard*7; flat[..., 2] += beard*2
    fine = new-np.dstack([blur(new[..., i], 6) for i in range(3)]); fine[..., 0] = np.clip(fine[..., 0], -2.5, 2.5); r_ = (rim*(1-np.clip(hair*2-.6, 0, 1)))[..., None]; new = new*(1-r_)+(flat+fine)*r_
    # single hairs stand on the beard now, so the painted ones under them step back a little
    b_ = (beard*k[..., 0]*.35); new[..., 0] -= (new[..., 0]-blur(new[..., 0], 9))*b_
    # nostrils: no photo looks into them, so the scan had plain skin there
    for side in (98, 327):
        hole = m[2]*.50+m[side]*.50+np.array([0, .16, .10]); q_ = (v-hole)/np.array([.36, .30, .55]); dark = np.clip(paint(np.exp(-(q_**2).sum(1)*.9)*1.25*(v[:, 1] < m[4, 1]+.1), 2.2), 0, 1)[..., None]; new = new*(1-dark)+np.array([17, 13, 10], np.float32)*dark
    rel = cv2.imread(home+"/relief.png").astype(np.float32); rel[..., 2] = 127.5+(rel[..., 2]-127.5)*(1-r_[..., 0]*.85)*(1-beard*.45); cv2.imwrite(home+"/relief_tone.png", rel.round().astype(np.uint8))
    res = cv2.cvtColor(new.astype(np.float32), cv2.COLOR_LAB2BGR); cv2.imwrite(out, (np.clip(res, 0, 1)*255).round().astype(np.uint8)); s = w > .9
    f_ = lambda x: float(np.abs(x[..., 0]-cv2.GaussianBlur(x[..., 0], (0, 0), 3))[s].mean()); print("skin colour", own.round(1), "| stains", within(lab[..., 1:], np.maximum(w, 1e-4), 12)[s].std(0).round(2), "->", within(new[..., 1:], np.maximum(w, 1e-4), 12)[s].std(0).round(2), "| fine detail", round(f_(lab), 2), "->", round(f_(new), 2))
