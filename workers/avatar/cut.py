# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "torchvision==0.25.*", "numpy>=2", "opencv-python-headless", "transformers>=4.57", "pillow"]
# [tool.uv.sources]
# torch = { index = "cu130" }
# torchvision = { index = "cu130" }
# [[tool.uv.index]]
# name = "cu130"
# url = "https://download.pytorch.org/whl/cu130"
# explicit = true
# ///
"""Cuts the person out of each photo with SAM 2.1 (Apache-2.0), guided by the body points. cut.py <look.npz> <out.npz>"""
import sys, warnings; warnings.filterwarnings("ignore")
import cv2, numpy as np, torch
from transformers import Sam2Model, Sam2Processor
d = np.load(sys.argv[1]); name = "facebook/sam2.1-hiera-base-plus"
net, prep = Sam2Model.from_pretrained(name, dtype=torch.float16).to("cuda").eval(), Sam2Processor.from_pretrained(name); masks, sure = [], []
for i, f in enumerate(d["name"]):
    h, w = d["size"][i]; img = cv2.resize(cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR), (int(w), int(h)), interpolation=cv2.INTER_AREA)[..., ::-1]
    m = d["crop"][i]; side = 256 / m[0, 0]; cx, cy = (128 - m[0, 2]) / m[0, 0], (128 - m[1, 2]) / m[0, 0]; r = side / 2 / 1.12
    use = d["sure"][i] > 6; pts = d["points"][i][use][:, :2].tolist()
    a = prep(images=img.copy(), input_boxes=[[[float(q) for q in (max(0, cx - r), max(0, cy - r), min(w, cx + r), min(h, cy + r))]]], input_points=[[pts]], input_labels=[[[1] * len(pts)]], return_tensors="pt").to("cuda", torch.float16)
    with torch.inference_mode(): o = net(**a, multimask_output=False)
    k = prep.post_process_masks(o.pred_masks.float().cpu(), a["original_sizes"].cpu())[0][0, 0].numpy().astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(k); k = (lab == 1 + st[1:, 4].argmax()).astype(np.uint8) if n > 1 else k
    masks.append(np.packbits(k)); sure.append(float(o.iou_scores.flatten()[0])); inside = np.mean([k[min(h - 1, int(y)), min(w - 1, int(x))] for x, y in pts]) if pts else 0
    if inside < .95 or sure[-1] < .85: print("doubtful", i, "points inside", round(inside, 2), "sure", round(sure[-1], 2))
np.savez(sys.argv[2], masks=np.array(masks, dtype=object), sure=np.array(sure)); print(len(masks), "cut out; sure", np.round(np.percentile(sure, [0, 10, 50]), 2))
