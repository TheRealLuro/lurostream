# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2"]
# ///
"""Gets the videos that the hub's Collect tab films ready for the live picture. Each recording is done once, and only read.

session.py <ditto code> <models> <data folder>
Leaves in <data>/avatar/real:
  heard/<look>-<when>-<n>.m4a and .npz   two minutes each: what is heard, and how the face moved, 25 times a second. The mouth learns from these
  source/<look><n>.mp4                   the longest stretch that can be shown, evened out. The live picture is drawn over it
"""
import json, os, pathlib, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE, PART = pathlib.Path(__file__).parent, 120
CROP = "iw*.8833:ih*.8833:iw*.1167:ih*.1111"                              # the bright frame in the Collect tab
LOOKS = {"outfit-greytshirt": "grey", "outfit-blacktshirt": "black", "outfit-tanshirt": "tan"}
def run(*a): subprocess.run([str(x) for x in a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
def tool(name, *a): run("uv", "run", "--quiet", "--script", HERE/f"{name}.py", *a)
def times(file):
    """When each picture was taken. The webcam's own clock is even; the recording noted it a little unevenly."""
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time:format=start_time", "-of", "json", str(file)], capture_output=True, check=True).stdout)
    return steady(np.sort([float(p["pts_time"]) for p in d["packets"]])-float(d["format"].get("start_time", 0)))
def steady(P):
    t = np.convolve(np.pad(P, 4, "reflect", reflect_type="odd"), np.ones(9)/9, "valid"); return np.maximum.accumulate(np.clip(t, P-1/60, P+1/60)+np.arange(len(P))*2e-6)
def evened(Z, t, fps=25):
    """Measurements taken at the times t, moved to `fps` even moments a second."""
    need = np.arange(int(t[-1]*fps))/fps; i = np.clip(np.searchsorted(t, need, "right")-1, 0, len(t)-2); a = np.clip((need-t[i])/(t[i+1]-t[i]), 0, 1).astype(np.float32)
    shaped = lambda v: a.reshape(-1, *[1]*(v.ndim-1)); return {k: (v[i]*(1-shaped(v))+v[i+1]*shaped(v)).astype(np.float32) for k, v in Z.items()}
def look_of(data, session):
    """The shirt that was picked while this was filmed."""
    worn = [g for f in (data/"lines").glob("*.json") if (d := json.loads(f.read_text(encoding="utf-8")))["line"] and d["line"].get("filmed") == session.name for g in d["groups"] if g.startswith("outfit-")]
    return LOOKS.get(max(set(worn), key=worn.count), max(set(worn), key=worn.count).removeprefix("outfit-")) if worn else None

def one(repo, models, session, look, real):
    from pack import usable
    long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(session)], capture_output=True, text=True, check=True).stdout); name = f"{look}-{''.join(c for c in session.stem if c.isdigit())}"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        def part(k):
            cut, every, seen, ready = tmp/f"{k}.mkv", tmp/f"{k}.mp4", tmp/f"{k}.npz", real/"heard"/f"{name}-{k+1}"; run("ffmpeg", "-y", "-v", "error", "-ss", k*PART, "-i", session, "-t", PART, "-c", "copy", cut)
            run("ffmpeg", "-y", "-v", "error", "-hwaccel", "auto", "-i", cut, "-an", "-vf", f"crop={CROP},scale=1920:1080:flags=bicubic,setpts=N/30/TB", "-r", "30", "-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "16", "-b:v", "0", "-pix_fmt", "yuv420p", every)
            tool("prep", repo, models, every, seen); t = times(cut); Z = {n: v for n, v in np.load(seen).items()}; assert len(t) == len(Z["exp"]), "pictures were lost"
            Z = evened(Z, t); run("ffmpeg", "-y", "-v", "error", "-i", cut, "-vn", "-c:a", "aac", "-b:a", "192k", f"{ready}.m4a"); np.savez(f"{ready}.npz", **Z); a, b = usable(Z); print(f"  {ready.name}: {len(t)} pictures, {b-a} in a row can be shown", flush=True); return b-a, k*PART+a/25
        with ThreadPoolExecutor(3) as pool: takes = list(pool.map(part, range(max(1, int(np.ceil((long-15)/PART))))))      # a last bit under 15 seconds is left
        best, at = max(takes); have = sorted((real/"source").glob(f"{look}[0-9]*.mp4"))
        if best >= 15*25:
            cut = tmp/"look.mkv"; start = max(0, at-2); run("ffmpeg", "-y", "-v", "error", "-ss", start, "-i", session, "-t", best/25+4, "-c", "copy", cut); new = real/"source"/f"{look}{len(have)+1}.mp4"
            tool("smooth", cut, tmp/"look.mp4", CROP); (tmp/"look.mp4").replace(new) if new.drive == tmp.drive else __import__("shutil").move(tmp/"look.mp4", new); print(f"  {new.name}: {best/25:.0f} seconds to show", flush=True)

if __name__ == "__main__":
    sys.path.insert(0, str(HERE)); os.environ["PYTHONUTF8"] = "1"; repo, models, data = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3]); real = data/"avatar/real"; (real/"heard").mkdir(parents=True, exist_ok=True); (real/"source").mkdir(exist_ok=True)
    for session in sorted((data/"sessions").glob("*.mkv")):
        done, look = real/"heard"/f"{session.stem}.done", look_of(data, session)
        if done.exists() or not look: continue
        print(session.name, look, flush=True); one(repo, models, session, look, real); done.write_text("ready")
