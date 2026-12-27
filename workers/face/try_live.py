# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2", "soundfile"]
# ///
"""Runs the live picture the way the hub does and saves what a viewer would see and hear.
try_live.py <looks dir> <you.npz> <out.mp4> <wav>=<look>=<mood> ...   prints the waits and the speed
Also saves <out.mp4>.face: the mesh's 72 face controls of every picture, for `twin_shot act`."""
import base64, json, pathlib, struct, subprocess, sys, threading, time
import numpy as np, soundfile as sf
looks, you, out = sys.argv[1:4]; here = pathlib.Path(__file__).parent; root = here.parent.parent; RATE = 24000
log = open(out+".log", "w"); p = subprocess.Popen(["uv", "run", "--quiet", "--script", str(here/"live.py"), str(root/"tools/ditto"), str(root/"models/ditto").replace("\\", "/"), looks, you], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
say = lambda **m: (p.stdin.write((json.dumps(m)+"\n").encode()), p.stdin.flush())
P, S, came, acting, ready = {}, {}, {}, {}, threading.Event(); info = {}; problem = []
def read():
    while (h := p.stdout.read(5)) and len(h) == 5:
        d = p.stdout.read(struct.unpack("<I", h[1:])[0])
        if h[:1] == b"J":
            m = json.loads(d)
            if m.get("ready"): info.update(m); ready.set()
            elif "starts" in m: S[m["id"]] = (m["starts"], time.perf_counter())
            else: problem.append(m); ready.set()
        else: n = struct.unpack("<I", d[:4])[0]; came[n] = time.perf_counter(); P[n] = d[8+72*4:]; acting[n] = d[8:8+72*4]
    ready.set()
threading.Thread(target=read, daemon=True).start(); t0 = time.perf_counter(); ready.wait(170)
if problem or not info: print("PROBLEM", problem); print(open(out+".log").read()[-1500:]); p.kill(); sys.exit(1)
w, h = info["size"]; print("ready in", round(time.perf_counter()-t0, 1), "s", info["looks"], info["size"], flush=True)
ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "25", "-i", "-", "-c:v", "h264_nvenc", "-preset", "p6", "-cq", "18", "-pix_fmt", "yuv420p", out+".v.mp4"], stdin=subprocess.PIPE)
track, shown, late, held = [], -1, 0, None; clock = None; use = {}
def show(until=None, seconds=None):
    """Shows pictures at 25 a second, like the hub. A picture that is not there yet counts as late."""
    global shown, late, held, clock
    end = shown+1+int(seconds*25) if seconds else until
    clock = clock or time.perf_counter()
    while shown+1 < end:
        clock += .04; time.sleep(max(0, clock-time.perf_counter())); n = shown+1
        for _ in range(200):
            if n in P: break
            time.sleep(.005)
        else: raise SystemExit("the pictures stopped")
        if time.perf_counter()-clock > .03: late += 1; clock = time.perf_counter()
        held = P.pop(n); ff.stdin.write(held); shown = n; say(shown=n)
show(seconds=1.0)
for k, item in enumerate(sys.argv[4:], 1):
    wav, look, mood = item.rsplit("=", 2); x, r = sf.read(wav, dtype="float32"); assert r == RATE; say(look=look); late = 0; t = time.perf_counter()
    def feed(x=x, k=k, mood=mood):                                                        # the voice makes sound about 5 times faster than it is heard
        for i in range(0, len(x), RATE//5): say(id=k, mood=mood, rate=RATE, pcm=base64.b64encode((np.clip(x[i:i+RATE//5], -1, 1)*32767).astype("<i2").tobytes()).decode()); time.sleep(.04)
        say(id=k, done=True)
    threading.Thread(target=feed, daemon=True).start()
    while k not in S: show(seconds=.04)
    at, when = S[k]; need = int(np.ceil(len(x)/RATE*25)); track.append((at, x)); show(until=at+need); c = [came[n] for n in range(at+3, at+need)]
    print(f"{pathlib.Path(wav).name} {look} {mood}: {len(x)/RATE:.1f} s of speech; first moving picture after {came[at]-t:.2f} s; drawn at {(len(c)-1)/(c[-1]-c[0]):.1f} a second; {late} of {need} late; begins at picture {at}", flush=True); show(seconds=.5)
open(out+".face", "wb").write(b"".join(acting[i] for i in range(shown+1))); ff.stdin.close(); ff.wait(); a = np.zeros(int((shown+1)/25*RATE), np.float32)
for at, x in track: s = int(at/25*RATE); a[s:s+len(x)] += x[:len(a)-s]
sf.write(out+".a.wav", a, RATE); subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out+".v.mp4", "-i", out+".a.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", out])
u = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip(); print("graphics memory in use on the whole card:", u); p.kill()
for e in (".v.mp4", ".a.wav"): pathlib.Path(out+e).unlink()
