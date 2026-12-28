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
"""Draws the owner live. Their 3D mesh does the acting: the voice, the mood and the head movement set its 72 face controls. The drawing follows the mesh.

One endless row of pictures, 25 a second. Reads one JSON request per line:
  {"id": 3, "rate": 24000, "pcm": "<16-bit mono, base64>"}   more of what is being said
  {"id": 3, "done": true}                                     that was all of it
  {"id": 3, "mood": "hype", ...}                              the mood of a line, sent with its first piece
  {"stop": 41}                                                be quiet; picture 41 was the last one shown
  {"look": "grey"}, {"mood": "hype"}, {"shown": 41}           outfit, mood while quiet, and how far the pictures have been shown
Writes messages of [1 byte kind][4 bytes size][data] to standard output:
  J  a JSON note: {"ready": true, "looks": [...], "size": [w, h]}, {"id": 3, "starts": 57, "turn": 0}: line 3 begins at picture 57, or {"error": ...}
  P  a picture: [4 bytes number][4 bytes how many stops came before it][72 numbers of 4 bytes: the mesh's face controls][RGB]
Usage: uv run --script workers/face/live.py [--rest] <ditto code> <models> <looks dir> <you.npz>
"""
import base64, json, os, pathlib, queue, struct, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).parent))
pipe = os.fdopen(os.dup(1), "wb", buffering=0); os.dup2(2, 1)              # whatever the libraries print goes to the log
os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", str(pathlib.Path(sys.argv[-1]).resolve().parent/"compiled"))
from lib import *
import fit, soxr
FPS, HEAR, AHEAD, SPARE = 25, 16000, 5, 25                                                # pictures kept ready while quiet, and while speaking
CALM = .55                                                                      # how strongly a mood shows: 1 is as strong as in the owner's posed photos
MOODS = {"chill": {}, "hype": {"laugh": .2, "surprised": .3}, "laughing": {"laugh": .45}, "annoyed": {"angry": .7}, "sarcastic": {"smirk": .7}, "serious": {"angry": .3}, "shocked": {"surprised": .7}}
BROWS = ("annoyed", "shocked")                                                            # only these redraw the eyes and brows; the owner's real eyes look more like them
LIPS = np.array([j*3+k for j in (6, 12, 14, 17, 19, 20) for k in range(3)])                # the drawing's own numbers for the lips
CRISP, GRAIN = float(os.environ.get("FACE_CRISP", .8)), 7      # the drawn face comes out softer than the camera's picture; this brings the skin back
lock = threading.Lock(); helpers = ThreadPoolExecutor(4)
def send(kind, *data):
    with lock:
        pipe.write(kind+struct.pack("<I", sum(len(d) for d in data)))
        for d in data: pipe.write(d)
def note(**m): send(b"J", json.dumps(m).encode())

def loudness(x, n):
    """How loud each picture's bit of sound is. Past the end of the sound it is silent."""
    x = np.pad(x, (640, max(0, n*640+1280-len(x))))**2; return np.array([np.sqrt(x[i*640:i*640+1920].mean()+1e-12) for i in range(n)], np.float32)

class You:
    def __init__(self, path):
        z = np.load(path); self.m = {k: z[k] for k in z.files if k.startswith("net_") or k in ("mu", "V", "sd", "rest", "mid", "lo", "hi", "way", "wide_said", "wide_real", "face_mu", "face_W", "face_far", "face_C")} | {k: tuple(z[f"{k}_{i}"] for i in range(4)) for k in ("follow", "open", "link")} | {k: z[k].astype(int) for k in "IO"}
        self.moods = {}
        for name, mix in MOODS.items(): self.moods[name] = sum((a*z["mood_"+k] for k, a in mix.items() if "mood_"+k in z), np.zeros(72, np.float32)).astype(np.float32)*CALM
        self.talking = {k: fit.talking(self.m, v) for k, v in self.moods.items()}

class Hearing:
    """Turns sound into mouth positions, as the sound comes in."""
    def __init__(self, models, you):
        import onnxruntime as ort; ort.preload_dlls(); start = ort.InferenceSession
        slim = {"arena_extend_strategy": "kSameAsRequested", "cudnn_conv_algo_search": "DEFAULT"}      # takes only the memory it needs
        ort.InferenceSession = lambda f, providers=None, **k: start(f, providers=[("CUDAExecutionProvider", slim), "CPUExecutionProvider"], **k)
        from core.atomic_components.wav2feat import Wav2Feat
        A = models+"/ditto_pytorch/"; self.m = you.m; hub = {**config(models)["base_cfg"]["hubert_cfg"]}; f = pathlib.Path(A+hub["model_path"]); half = f.with_name(f.stem+"_half.onnx"); hub["model_path"] = str(half if half.exists() else f); self.w = Wav2Feat(hub, "hubert")
    def begin(self):
        self.raw, self.rate, self.done = [], None, False; self.x = np.zeros(0, np.float32); self.f = np.zeros((0, 1024), np.float32); self.given = 0
    def feed(self, rate, pcm): self.rate = rate; self.raw.append(pcm)
    def more(self):
        """The mouth positions that have become certain since the last call."""
        if not self.raw: return []
        whole = np.concatenate(self.raw); self.x = soxr.resample(whole, self.rate, HEAR).astype(np.float32); n = int(np.ceil(len(self.x)/640)) if self.done else (len(self.x)-1300)//640
        while len(self.f) < n:                                                 # the hearing model works in steps of 5 pictures, with 3 before and 2 after
            s = (len(self.f)-3)*640; q = np.zeros(6480, np.float32); a, b = max(s, 0), min(s+6480, len(self.x))
            if not self.done and b < s+6480: break
            q[a-s:b-s] = self.x[a:b]; self.f = np.concatenate([self.f, self.w(q)])
        have = len(self.f); sure = min(n, have) if self.done else have-fit.LATER-3
        if sure <= self.given: return []
        near = max(0, self.given-40); y = fit.say(self.m, self.f[near:])                 # what came earlier no longer matters
        q = np.clip((20*np.log10(loudness(self.x, have)[near:])+48)/8, 0, 1)
        q = np.convolve(np.pad(q, 3, "edge"), np.ones(7)/7, "valid")[:, None]; y = y*q+self.m["rest"]*(1-q)      # silence closes the mouth
        y = np.stack([np.convolve(np.pad(v, 1, "edge"), [.2, .6, .2], "valid") for v in y.T], 1).astype(np.float32); y = np.where(np.isfinite(y), y, self.m["rest"]); r = y[self.given-near:sure-near]; self.given = sure; return list(r)

class Look:
    """One outfit: a video of the owner, or one photo that borrows its head movement from the video."""
    def __init__(self, folder, name, you, video=None):
        z = np.load(folder/f"{name}.npz"); self.p = {k: z[k] for k in z.files}; self.file = np.memmap(folder/f"{name}.frames", np.uint8, "r"); self.n = len(z["at"]); self.video = video if self.n == 1 else None
        self.still = self.n == 1; self.soon = {}; self.quiet = {}; rest = folder/f"{name}.rest"      # by mood and picture; the calm ones were drawn beforehand
        if rest.exists():
            q, o = np.memmap(rest, np.uint8, "r"), np.load(folder/f"{name}.rest.npy"); self.quiet = {("chill", int(i)): q[a:a+b] for i, a, b in o}
        if not self.still:
            K = np.ones(9)/9; m, s = self.p["mp"].reshape(self.n, -1), 0; r = []
            for c in self.p["cuts"]: r.append(np.stack([np.convolve(np.pad(v, 4, "edge"), K, "valid") for v in m[s:s+c].T], 1)); s += c
            self.pts = np.concatenate(r).reshape(self.n, -1, 3)
        else: self.pts = self.p["mp"]
        self.own = self.p["exp"]-fit.use(you.m["link"], self.p["face"]); a, b = self.take() if not self.still else (0, 1); self.own[:, LIPS] = self.own[a:b, LIPS].mean(0)      # what the mesh cannot say about each picture; of the lips only the average, or the old words would show
    def take(self): c = (self.video or self).p["cuts"].astype(int); k = int(c.argmax()); a = int(c[:k].sum()); return a, a+int(c[k])
    def index(self, t):
        """There and back again inside the longest take, so the picture never jumps."""
        a, b = self.take(); n = b-a; t %= 2*n-2; return a+(t if t < n else 2*n-2-t)
    def unpack(self, i):
        a = int(self.p["at"][i]); f = cv2.cvtColor(cv2.imdecode(self.file[a:a+int(self.p["size"][i])], cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        return f, cv2.resize(cv2.warpAffine(f, cv2.invertAffineTransform(self.p["M"][i][:2]), (512, 512), flags=cv2.INTER_LINEAR), (256, 256), interpolation=cv2.INTER_AREA)
    def frame(self, t):
        """The picture for time t and its small face. The next ones are unpacked meanwhile."""
        want = [0] if self.still else [self.index(t+k) for k in range(7)]
        for i in want:
            if i not in self.soon: self.soon[i] = helpers.submit(self.unpack, i)
        for i in [i for i in self.soon if i not in want]: del self.soon[i]
        return self.soon[want[0]].result()
    def shape(self, i, whole):
        """Where the drawn face goes: soft, in the 512 picture."""
        if self.still: k = np.zeros((512, 512), np.float32); top = -self.p["M"][0][1, 2]/self.p["M"][0][1, 1]; k[0 if top > -40 else 26:470, 26:486] = 1; return cv2.GaussianBlur(k, (51, 51), 0, borderType=cv2.BORDER_REPLICATE)      # the headset reaches the top of the photo
        q = self.pts[i][:, :2]*512; chin, nose, top = q[152], q[2], q[10]; half = np.linalg.norm(q[234]-q[454])/2; u = (chin-nose)/np.linalg.norm(chin-nose); k = np.zeros((512, 512), np.float32); turn = float(np.degrees(np.arctan2(u[1], u[0]))-90)
        cv2.ellipse(k, ((nose+(chin-nose)*.72).tolist(), (half*1.6, np.linalg.norm(chin-nose)*1.96), turn), 1, -1)
        if whole > .02: up = np.zeros_like(k); cv2.ellipse(up, (((top+chin)/2).tolist(), (half*1.66, np.linalg.norm(top-chin)*.86), turn), float(whole), -1); k = np.maximum(k, up)
        s = int(half*.32)//2*2+1; return cv2.GaussianBlur(k, (s, s), 0)

class Painter:
    def __init__(self, models, you):
        from core.atomic_components.motion_stitch import transform_keypoint, bin66_to_degree
        from core.models.modules import AppearanceFeatureExtractor, SPADEDecoder, StitchingNetwork, WarpingNetwork
        self.tk, self.deg, self.you = transform_keypoint, bin66_to_degree, you; A = models+"/ditto_pytorch/models/"
        def net(cls, f, half=True): m = cls(); m.load_model(A+f); m = m.cuda().eval(); return m.half() if half else m
        self.look_at, self.warp, self.draw, self.join = net(AppearanceFeatureExtractor, "appearance_extractor.pth"), net(WarpingNetwork, "warp_network.pth"), net(SPADEDecoder, "decoder.pth"), net(StitchingNetwork, "stitch_network.pth", False)
        torch.backends.cudnn.benchmark = True
        if os.environ.get("FACE_COMPILE", "1") == "1": self.warp, self.draw = torch.compile(self.warp), torch.compile(self.draw)
    def plain(self, look, t, lips):
        """The mesh's face controls for time t with these lips, before any mood. For a photo the eyes and brows move as they do in the video."""
        i = look.index(t); p = look.p; e = p["face"][0 if look.still else i][None].copy(); I, O = self.you.m["I"], self.you.m["O"]
        if look.still: e += (look.video.p["face"][i]-look.mean["face"])*.9; e[0, I] = p["face"][0, I]
        e[0, O] += fit.use(self.you.m["follow"], lips[None])[0]-fit.use(self.you.m["follow"], e[:, I])[0]; e[0, I] = lips; return e[0]
    def face(self, look, t, face, resting=None, brow=0.):
        """The mesh's controls drawn as the owner: the 512 picture of the face, still on the graphics card. A face that rests in one mood is only drawn once, then kept."""
        i = look.index(t)
        if (resting, i) in look.quiet: return look.frame(t)[0], look.p["M"][0 if look.still else i][:2], (look, i, brow), look.quiet[resting, i]
        j = 0 if look.still else i; p = look.p; inf = {k: p[k][j:j+1].copy() for k in ("pitch", "yaw", "roll", "t", "exp", "scale", "kp")}; xs = self.tk(inf)
        if look.still:                                                          # the head moves as it does in the video
            v = look.video.p
            for x, (k, most) in enumerate((("pitch", 3), ("yaw", 3), ("roll", 2))): a = v["head"][i:i+1, x]-look.mean["head"][x]; inf[k] = self.deg(inf[k])+most*np.tanh(a*.75/most)      # a photo has nothing behind the head, so big turns smear
            inf["t"] = inf["t"]+.01*np.tanh((v["t"][i:i+1]-look.mean["t"])*.5/.01)
        inf["exp"] = (look.own[j]+fit.use(self.you.m["link"], face[None])).astype(np.float32); xd = self.tk(inf)
        ks, kd = torch.from_numpy(np.concatenate([xs, xd])).float().cuda().split(1); kd = self.join(ks, kd); M = p["M"][j][:2]; fr, small = look.frame(t)
        if not look.still or look.last_feature is None:
            look.last_feature = self.look_at(torch.from_numpy(small).cuda().permute(2, 0, 1)[None].half()/255)
        g = self.draw(self.warp(look.last_feature, ks.half(), kd.half()).clone())[0]; g = g+(CRISP if look.still else CRISP/4)*(g-torch.nn.functional.avg_pool2d(g[None], 3, 1, 1, count_include_pad=False)[0]); return fr, M, (look, i, brow), (g.clamp(0, 1)*255).byte().permute(1, 2, 0)
def small(g): return cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, 96, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])[1].ravel()
def paste(fr, M, k, g, width, grain=1.):
    """Puts the drawn face into the picture, with the real picture's fine skin grain on top, which is too small for the drawing to hold."""
    h, w = fr.shape[:2]; mw = cv2.warpAffine(k, M, (w, h)); ys, xs = np.flatnonzero(mw[::8, ::8].any(1)), np.flatnonzero(mw[::8, ::8].any(0)); y0, y1, x0, x1 = max(ys[0]*8-8, 0), min(ys[-1]*8+16, h), max(xs[0]*8-8, 0), min(xs[-1]*8+16, w)
    M = M.copy(); M[:, 2] -= (x0, y0); gw = cv2.warpAffine(g, M, (int(x1-x0), int(y1-y0)), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE); real = fr[y0:y1, x0:x1].copy(); q = mw[y0:y1, x0:x1].copy(); r = fr.copy()
    if grain: s = real.shape[1::-1]; fine = cv2.subtract(real, cv2.resize(cv2.resize(real, (s[0]*10//19, s[1]*10//19), interpolation=cv2.INTER_AREA), s, interpolation=cv2.INTER_LINEAR), dtype=cv2.CV_16S); gw = cv2.add(gw, cv2.max(cv2.min(fine, (GRAIN,)*4), (-GRAIN,)*4), dtype=cv2.CV_8U)      # only the grain: an edge of the real mouth must not show through
    r[y0:y1, x0:x1] = cv2.blendLinear(gw, real, q, 1-q)
    return r if width == w else cv2.resize(r, (width, width*h//w), interpolation=cv2.INTER_AREA)

def load(models, looks, you):
    you = You(you); looks = pathlib.Path(looks); L = {"grey": Look(looks, "grey", you)}
    for f in sorted(looks.glob("*.npz")):
        if f.stem != "grey": L[f.stem] = Look(looks, f.stem, you, L["grey"])
    P = Painter(models, you); v = L["grey"].p; a, b = L["grey"].take(); mean = {k: v[k][a:b].mean(0) for k in ("face", "head", "t")}
    for k in L.values(): k.last_feature, k.mean = None, mean
    return you, L, P, Hearing(models, you)

def rest(repo, models, folder, you):
    """Draws every picture of the owner sitting quietly, so that waiting costs the graphics card nothing."""
    use(repo); folder = pathlib.Path(folder)
    for f in folder.glob("*.rest*"): f.unlink()
    you, looks, P, _ = load(models, folder, you)
    for name, look in looks.items():
        a, b = look.take(); o, run = [], 0
        with torch.inference_mode(), open(folder/f"{name}.rest", "wb") as f:
            for i, q in enumerate(helpers.map(small, (P.face(look, i, P.plain(look, i, you.m["rest"]))[3].cpu().numpy() for i in range(b-a)))): f.write(q.tobytes()); o.append((a+i, run, len(q))); run += len(q)
        np.save(folder/f"{name}.rest.npy", np.array(o)); print(name, len(o), "resting pictures,", round(run/1e6), "MB", file=sys.stderr, flush=True)

def main(repo, models, looks, you, width=1920):
    use(repo); sys.stdin.reconfigure(encoding="utf-8"); you, looks, P, ear = load(models, looks, you); todo = queue.Queue(); drawn = queue.Queue(4); wanted = {"stop": 0}
    ear.begin(); ear.feed(HEAR, np.zeros(HEAR, np.float32)); ear.done = True; ear.more()
    def listen():
        for line in sys.stdin:
            if line.strip():
                m = json.loads(line)
                if "stop" in m: wanted["stop"] += 1
                todo.put(m)
        todo.put(None)
    def finish():                                                                # the slow copying happens beside the drawing
        while (d := drawn.get()) is not None:
            turn, n, fr, M, k, g, done, resting, face = d
            if done:
                done.synchronize(); g = g.numpy()
                if resting: k[0].quiet[resting, k[1]] = small(g)
            else: g = cv2.imdecode(g, cv2.IMREAD_COLOR)
            if turn == wanted["stop"]: send(b"P", struct.pack("<II", n, turn), face.astype("<f4").tobytes(), paste(fr, M, k[0].shape(*k[1:]), g, width, not k[0].still).tobytes())
    look, mood, now, target = looks["grey"], np.zeros(72, np.float32), you.m["rest"].copy(), "chill"; n = t = 0; shown = -1; lines = []; speaking = None; turn = 0; base, quiet = target, 99; ease, brow = 1., 0.
    with torch.inference_mode():
        for i in range(4): P.face(look, i, P.plain(look, i, now))
        for k in looks.values(): P.face(k, 0, P.plain(k, 0, now))
        threading.Thread(target=listen, daemon=True).start(); threading.Thread(target=finish, daemon=True).start(); note(ready=True, looks=list(looks), size=[width, width*9//16])
        while True:
            try: m = todo.get(timeout=.004 if speaking or n-shown <= AHEAD else .02)
            except queue.Empty: m = {}
            if m is None: return
            if "stop" in m: turn += 1; t += m["stop"]+1-n; n = m["stop"]+1; shown = n-1; lines, speaking = [], None; quiet = max(quiet, 1)
            if "shown" in m: shown = max(shown, m["shown"])
            if "look" in m and m["look"] in looks: look = looks[m["look"]]
            if "mood" in m and "id" not in m: base = m["mood"] if m["mood"] in you.moods else "chill"; target = base if quiet > 45 else target
            if "id" in m:
                if not lines or lines[-1]["id"] != m["id"]: lines.append({"id": m["id"], "raw": [], "done": False, "mood": m.get("mood")})
                if "pcm" in m: lines[-1]["raw"].append((m["rate"], np.frombuffer(base64.b64decode(m["pcm"]), "<i2").astype(np.float32)/32768))
                lines[-1]["done"] |= bool(m.get("done"))
            if not todo.empty() and m: continue
            if speaking is None and lines: speaking = {"line": lines[0], "fed": 0, "lips": [], "at": None}; ear.begin()
            y = None
            if speaking:
                q = speaking["line"]
                for r in q["raw"][speaking["fed"]:]: ear.feed(*r)
                fresh = len(q["raw"]) > speaking["fed"] or q["done"] and not ear.done; speaking["fed"] = len(q["raw"]); ear.done = q["done"]
                if fresh: speaking["lips"] += ear.more()
                if speaking["lips"]:
                    if speaking["at"] is None: speaking["at"] = n; target = q["mood"] if q["mood"] in you.moods else base; note(id=q["id"], starts=n, turn=turn)
                    y = speaking["lips"].pop(0)
                elif q["done"]: lines.pop(0); speaking = None; continue
                elif speaking["at"] is not None: continue                      # the voice is still making the rest; an extra picture here would push the lips out of step
            if n-shown > (AHEAD if y is None else SPARE):
                if y is not None: speaking["lips"].insert(0, y)
                continue
            quiet = 0 if y is not None else quiet+1; target = base if quiet == 45 else target
            now = y if y is not None else now+(you.m["rest"]-now)*.35; mood = mood+((you.moods if quiet > 12 else you.talking)[target]-mood)*.12
            brow += ((target in BROWS)-brow)*.12; plain = P.plain(look, t, now); fits = fit.room(you.m, plain, mood); ease += (fits-ease)*(.6 if fits < ease else .1)          # a wide open mouth leaves less room for the mood
            resting = target if y is None and np.abs(now-you.m["rest"]).max() < 3e-4 and np.abs(mood-you.moods[target]).max() < 3e-4 and (target == "chill" or abs(fits-ease) < .02) and abs(brow-(target in BROWS)) < .02 else None
            face = plain+mood*ease; fr, M, k, g = P.face(look, t, face, resting, brow); done = None
            if torch.is_tensor(g): g = g.to("cpu", non_blocking=True); done = torch.cuda.Event(); done.record()
            while True:
                try: drawn.put((turn, n, fr, M, k, g, done, resting, face), timeout=.1); break
                except queue.Full: continue
            n += 1; t += 1
if __name__ == "__main__":
    try: rest(*sys.argv[2:]) if sys.argv[1] == "--rest" else main(*sys.argv[1:])
    except Exception as e: note(error=f"{type(e).__name__}: {e}"); raise
