import cv2, numpy as np
from tone import calm, unlit

def test_stains_go_and_detail_stays():
    rng = np.random.default_rng(1); lab = np.dstack([65+rng.normal(size=(512, 512))*3, np.full((512, 512), 14.), np.full((512, 512), 16.)]).astype(np.float32); y, x = np.mgrid[:512, :512]; lab[..., 1] += 8*np.exp(-((x-250)**2+(y-250)**2)/3000)
    out, own = calm(lab, np.ones((512, 512), np.float32))
    assert (out[..., 0] == lab[..., 0]).all() and out[250, 250, 1]-14 < 8*.65 and abs(own[0]-14) < 1

def test_glint_is_filled_from_the_iris():
    im = np.full((200, 200, 3), 200, np.uint8); cv2.circle(im, (100, 100), 40, (110, 90, 70), -1); cv2.rectangle(im, (95, 90), (106, 98), (250, 250, 250), -1)
    assert unlit(im, (100, 100), 40) > 50 and im[94, 100].max() < 130 and im[100, 165].min() == 200
