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
"""Works out, for every frame of one of the owner's videos: where the face is, how the head sits, the expression, the mouth. prep.py <repo> <models> <video> <out.npz>, or prep.py <repo> <models> <out.npz> <photo> <photo> ... for photos."""
import sys, time, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lib import *
repo, models = sys.argv[1:3]; photos = [] if sys.argv[3].endswith(".mp4") else sys.argv[4:]; video, out = (None, sys.argv[3]) if photos else sys.argv[3:5]; use(repo)
import onnxruntime as ort, mediapipe as mp; ort.preload_dlls()
from mediapipe.tasks.python import BaseOptions, vision
from core.utils.crop import crop_image
from core.utils.eye_info import EyeAttrUtilsByMP
from core.aux_models.landmark203 import Landmark203
from core.models.modules import MotionExtractor
cfg = config(models)["base_cfg"]; A = models + "/ditto_pytorch"
L = Landmark203(**{**cfg["landmark203_cfg"], "model_path": A + "/aux_models/landmark203.onnx"})
E = MotionExtractor(); E.load_model(A + "/models/motion_extractor.pth"); E = E.cuda().eval()
def finder(mode): return vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=A + "/aux_models/face_landmarker.task"), num_faces=1, running_mode=mode))
whole, close = finder(vision.RunningMode.IMAGE), finder(vision.RunningMode.VIDEO)
def pts(r, w, h): return np.array([[a.x*w, a.y*h, a.z*w] for a in r.face_landmarks[0]], np.float32) if r.face_landmarks else None
cap = None if photos else cv2.VideoCapture(video); last = None; R = {k: [] for k in ("M", "eye_open", "eye_ball", "mp")}; crops = []; t0 = time.time(); lost = 0
def frames():
    from concurrent.futures import ThreadPoolExecutor
    def small(p): f = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR); return cv2.resize(f, (1920, round(1920*f.shape[0]/f.shape[1])), interpolation=cv2.INTER_AREA)
    if photos: yield from ThreadPoolExecutor(6).map(small, photos); return
    while (r := cap.read())[0]: yield r[1]
for f in frames():
    f = cv2.cvtColor(f, cv2.COLOR_BGR2RGB); h, w = f.shape[:2]
    if last is None or photos:
        p = pts(whole.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=f)), w, h)
        if p is None: print("no face in a photo, left out"); continue
        p = p[:, :2]; last = np.stack([p[468], p[473], p[1], p[61], p[291]])
    c = crop_image(f, last, dsize=L.dsize, scale=1.5, vy_ratio=-.1, pt_crop_flag=False); last = L(c["img_crop"], c["M_c2o"])
    c = crop_image(f, last, dsize=512, scale=2.3, vx_ratio=0, vy_ratio=-.125, flag_do_rot=True, pt_crop_flag=False)
    im = mp.Image(image_format=mp.ImageFormat.SRGB, data=c["img_crop"]); q = pts(whole.detect(im) if photos else close.detect_for_video(im, len(crops)*40), 1, 1)
    if q is None:
        if photos: continue
        q = R["mp"][-1]; lost += 1
    e = EyeAttrUtilsByMP(q[None]); R["eye_open"].append(e.LR_open().reshape(2)); R["eye_ball"].append(e.LR_ball_move().reshape(6)); R["mp"].append(q); R["M"].append(c["M_c2o"])
    crops.append(cv2.resize(c["img_crop"], (256, 256), interpolation=cv2.INTER_AREA))
names = ["pitch", "yaw", "roll", "t", "exp", "scale", "kp"]; K = {n: [] for n in names}
with torch.inference_mode(), torch.autocast("cuda", torch.float16):
    for i in range(0, len(crops), 16):
        x = torch.from_numpy(np.stack(crops[i:i+16])).cuda().permute(0, 3, 1, 2).float()/255
        for n, v in zip(names, E(x)): K[n].append(v.float().cpu().numpy().reshape(len(x), -1))
D = {k: np.stack(v).astype(np.float32) for k, v in R.items()} | {k: np.concatenate(v) for k, v in K.items()}
np.savez(out, **D); m = D["mp"]; gap = np.linalg.norm(m[:, 13, :2]-m[:, 14, :2], axis=1)/np.linalg.norm(m[:, 10, :2]-m[:, 152, :2], axis=1)
print(pathlib.Path(video or out).name, len(crops), "frames,", lost, "lost,", round(time.time()-t0), "s; mouth opening 5/50/95%:", np.percentile(gap, [5, 50, 95]).round(3))
