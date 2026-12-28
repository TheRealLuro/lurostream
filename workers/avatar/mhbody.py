# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "torch==2.8.*"]
# ///
"""Writes the owner's whole body and their T-shirt for Unreal (z up, face along +Y, in cm).
mhbody.py <mhr_model.pt> <hero.npz> <out folder>"""
import sys
import numpy as np, torch

turn = lambda p: np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)      # the same turn metahuman.py gives the head

def write(path, v, f, uv=None):
    with open(path, "w") as o:
        o.writelines("v %.5f %.5f %.5f\n" % tuple(p) for p in turn(v))
        if uv is None: o.writelines("f %d %d %d\n" % tuple(t+1) for t in f)
        else:
            o.writelines("vt %.6f %.6f\n" % tuple(q) for q in uv.reshape(-1, 2)); o.writelines("f %d/%d %d/%d %d/%d\n" % (a+1, 3*i+1, b+1, 3*i+2, c+1, 3*i+3) for i, (a, b, c) in enumerate(f))

if __name__ == "__main__":
    net = torch.jit.load(sys.argv[1], map_location="cpu"); F = net.character_torch.mesh.faces.numpy(); d = np.load(sys.argv[2]); v = d["rest"].astype(float); W = sys.argv[3]; write(W+"/whole.obj", v, F); print("body", len(v), len(F), v.min(0).round(1), v.max(0).round(1))
    print({k: d[k].shape for k in d.files if k.startswith("cloth") and d[k].ndim}); c = d["cloth0"].astype(float); f = d["cloth_faces"]; write(W+"/shirt.obj", c, f, d["cloth_uv"]); print("shirt", len(c), len(f), c.min(0).round(1), c.max(0).round(1), "UV", d["cloth_uv"].min((0, 1)).round(2), d["cloth_uv"].max((0, 1)).round(2))
