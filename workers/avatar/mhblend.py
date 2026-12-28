# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "opencv-python-headless", "scipy"]
# ///
"""Finishes the owner's skin for the MetaHuman: their scanned skin where photos saw it, MetaHuman's own skin in the owner's colour elsewhere.
mhblend.py <worn.png> <out.png> [own is linear: 1]      reads what mhskin.py wrote beside worn.png"""
import sys
import cv2, numpy as np
from scipy.ndimage import distance_transform_edt

def smooth(x, a, b): t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)
def wide(im, m, s):
    """A blur that only looks at the pixels in the mask."""
    m = m.astype(np.float32); d = cv2.GaussianBlur(m, (0, 0), s)[..., None]+1e-4; return cv2.GaussianBlur(im*m[..., None], (0, 0), s)/d

def no_dots(im, k):
    """Takes MetaHuman's moles and freckles out: small spots darker than the skin around them get the colour of that skin."""
    w = int(12*k)*2+1; around = np.dstack([cv2.medianBlur(im[..., i].clip(0, 255).astype(np.uint8), min(w, 255)) for i in range(3)]).astype(np.float32); dark = (around-im).max(2)
    m = cv2.dilate((dark > 9).astype(np.uint8), np.ones((int(3*k)|1,)*2)); c, lab, st, _ = cv2.connectedComponentsWithStats(m); small = st[:, 4] < (13*k)**2; small[0] = False
    a = cv2.GaussianBlur(small[lab].astype(np.float32), (0, 0), 1.2*k)[..., None]; return im*(1-a)+around*a

if __name__ == "__main__":
    base, out = sys.argv[1:3]; raw = cv2.imread(base+".raw.png").astype(np.float32); own = cv2.imread(base+".own.png").astype(np.float32); sure = cv2.imread(base+".sure.png", 0).astype(np.float32)/255; d = np.load(base+".npz"); hit, pos = d["hit"], d["pos"].astype(np.float32); n = raw.shape[0]; k = n/1024
    if len(sys.argv) > 3 and sys.argv[3] == "1": own = 255*np.where(own/255 <= .0031308, own/255*12.92, 1.055*np.clip(own/255, 0, 1)**(1/2.4)-.055)
    lab = cv2.cvtColor((raw/255).clip(0, 1), cv2.COLOR_BGR2LAB); skin = np.median(lab[(sure > .5) & (np.abs(np.arange(n)[:, None]/n-.4) < .12) & (np.abs(np.arange(n)[None]/n-.5) < .1)], 0)
    top = np.zeros((n, n), np.float32); rows = np.arange(n)/n; top[:] = smooth(rows, .155, .2)[:, None]                                   # the hairline: hair in the photo must not end up on the forehead skin
    hairy = smooth(skin[0]-cv2.GaussianBlur(lab, (0, 0), 3*k)[..., 0], 14, 26)*(rows < .235)[:, None]; good = sure*top*(1-cv2.GaussianBlur(cv2.dilate(hairy.astype(np.float32), np.ones((int(9*k),)*2)), (0, 0), 4*k))
    lips = np.zeros((n, n), np.float32); cv2.ellipse(lips, (n//2, int(.585*n)), (int(.085*n), int(.03*n)), 0, 0, 360, 1, -1); good = np.maximum(good, lips*(raw.sum(2) > 90))                                 # the lips were left out as unsure, but they are the owner's own
    solid = good > .6; edge = smooth(distance_transform_edt(solid), 0, 26*k).astype(np.float32); edge = cv2.GaussianBlur(edge, (0, 0), 5*k)*hit
    low = wide(raw, solid, 60*k); lo2 = wide(raw, solid, 160*k); have = np.clip(cv2.GaussianBlur(solid.astype(np.float32), (0, 0), 60*k)*4, 0, 1)[..., None]; tone = low*have+lo2*(1-have); own = no_dots(own, k); flat = cv2.GaussianBlur(own, (0, 0), 22*k); fine = own/(flat+1); fill = tone*(1+(fine-1)*.8)
    res = raw*edge[..., None]+fill*(1-edge[..., None]); cv2.imwrite(out, res.clip(0, 255).astype(np.uint8)); print("owner's own skin on", round(float((edge > .5)[hit].mean()), 2), "of the head; skin colour", cv2.cvtColor(skin[None, None].astype(np.float32), cv2.COLOR_LAB2RGB)[0, 0].round(2))
