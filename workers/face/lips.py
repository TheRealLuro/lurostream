# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy>=2", "opencv-python-headless", "scipy", "onnxruntime-gpu==1.23.*", "mediapipe==0.10.*", "librosa", "scikit-image", "filetype", "imageio", "einops", "tqdm", "soxr", "triton-windows==3.5.*", "setuptools"]
# [tool.uv.sources]
# torch = { index = "pytorch" }
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# ///
"""Pairs what is heard in the owner's clips with how their mouth moved: the lessons that fit.py learns from.
lips.py <ditto code> <models> <out.npz> <sound or clip>=<measurements.npz> ...   Clips whose names differ only in the last number were filmed the same way."""
import re, subprocess, sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lib import *
repo, models, out = sys.argv[1:4]; use(repo)
import onnxruntime as ort; ort.preload_dlls(); import fit
from core.atomic_components.wav2feat import Wav2Feat
hub = {**config(models)["base_cfg"]["hubert_cfg"]}; hub["model_path"] = models+"/ditto_pytorch/"+hub["model_path"]; W = Wav2Feat(hub, "hubert"); S = {}
group = {}
for clip, npz in (a.rsplit("=", 1) for a in sys.argv[4:]):
    n = pathlib.Path(npz).stem; wav = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    P = np.load(npz); f = W.wav2feat(wav); m = P["mp"]; gap = np.linalg.norm(m[:, 13, :2]-m[:, 14, :2], axis=1)/np.linalg.norm(m[:, 10, :2]-m[:, 152, :2], axis=1)
    N = min(len(P["exp"]), len(f)); S[n+"_hear"], S[n+"_real"], S[n+"_gap"] = f[:N], P["exp"][:N], gap[:N]; print(n, N, "pictures", flush=True)
    at = np.arange(0, N/25-.03, .01); loud = np.array([20*np.log10(np.sqrt((wav[int(a*16000):int(a*16000)+320]**2).mean()+1e-9)) if int(a*16000)+320 < len(wav) else -80. for a in at]); group.setdefault(re.sub(r"\d+$", "", n), []).append((n, loud, np.interp(at, np.arange(N)/25, gap[:N])))
for g, clips in group.items():
    late = fit.delay([c[1:] for c in clips]); print(f"{g}: the mouth comes {late} pictures after the sound"); S |= {n+"_late": late for n, *_ in clips}
np.savez(out, **S)
