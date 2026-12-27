"""Shared: strict loading, MediaPipe instead of InsightFace, no C compiler."""
import sys, types, pickle, os
import torch, cv2, numpy as np
_l = torch.load; torch.load = lambda *a, **k: _l(*a, **{**k, "weights_only": True})
class Strict(pickle.Unpickler):
    def find_class(self, m, n):
        if (m, n) in {("numpy._core.multiarray", "_reconstruct"), ("numpy", "ndarray"), ("numpy", "dtype")}: return super().find_class(m, n)
        raise ValueError(f"not allowed: {m}.{n}")
def use(repo):
    b = types.ModuleType("core.utils.blend"); b.blend_images_cy = None; sys.modules["core.utils.blend"] = b; sys.path.insert(0, repo)
def config(models): return Strict(open(models + "/ditto_cfg/v0.4_hubert_cfg_pytorch.pkl", "rb")).load()
LIP = [6, 12, 14, 17, 19, 20]; EYE = [11, 13, 15, 16, 18]
