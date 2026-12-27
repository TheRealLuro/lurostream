# /// script
# requires-python = "==3.12.*"
# ///
"""Makes a new version of the owner's voice from start to end: clips, checks, training, packing, scoring.

Usage: uv run --script workers/voice_make.py <data folder> <new name> [older voice .gguf]
Writes one JSON line whenever something changes: {"share": 0.4, "doing": "...", "left": 380} and at the end {"done": true}.
Leaves <data>/voices/<new name>.gguf and <data>/voices/made/<new name>/compare.json.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUNDS = 8
AFTER = 200  # seconds that packing and scoring take, for the time left
SLOW = ("My voice 1A", "My voice 1B")  # these talk slower than the owner, so they are compared with "Talk faster" on

sys.stdout.reconfigure(encoding="utf-8")


def tell(share, doing, left=None):
    print(json.dumps({"share": round(share, 3), "doing": doing, "left": left}), flush=True)


def run(script, *args):
    """Runs one step and hands back the JSON lines it writes. Its errors go to our log."""
    step = subprocess.Popen(["uv", "run", "--no-project", "--quiet", "--script", str(HERE / script), *map(str, args)],
                            stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONUTF8": "1"})  # some libraries print emoji, which Windows cannot write otherwise
    for line in step.stdout:
        if line.startswith("{"):
            yield json.loads(line)
        else:
            print(line, end="", file=sys.stderr, flush=True)
    if step.wait():
        sys.exit(step.returncode)


def finish(steps):
    for _ in steps:
        pass


def main(data, name, *older):
    data = Path(data)
    folder, voice = data / "voices/made" / name, data / "voices" / f"{name}.gguf"
    tell(0.0, "Cutting your answers into clips")
    finish(run("voice_clips.py", data, folder))
    tell(0.02, "Checking that the text matches what you said")
    finish(run("voice_check.py", folder))
    tell(0.03, "Getting ready. The first time can take a while, because it downloads what it needs")
    began = 0
    for m in run("voice_train.py", folder, ROUNDS, ROUNDS):
        if m.get("stage") == "training":
            began = time.time()
            tell(0.1, f"Learning your voice, round 1 of {ROUNDS}")
        elif "epoch" in m and m["epoch"] < ROUNDS:
            each = (time.time() - began) / m["epoch"]
            tell(0.1 + 0.7 * m["epoch"] / ROUNDS, f"Learning your voice, round {m['epoch'] + 1} of {ROUNDS}",
                 round(each * (ROUNDS - m["epoch"]) + AFTER))
    tell(0.8, "Packing it for live use", AFTER)
    part = voice.with_suffix(".part")
    finish(run("voice_pack.py", folder / f"runs/ep{ROUNDS}.safetensors", part))
    part.replace(voice)  # only a finished voice shows up in the Live tab
    tell(0.9, "Speaking the test lines", AFTER // 2)
    finish(run("voice_try.py", folder, *(f"{Path(v).stem}={v}:me{'+fast' if Path(v).stem in SLOW else ''}" for v in (*older, voice))))
    tell(0.96, "Comparing it with your own recordings", 60)
    finish(run("voice_score.py", folder))
    print(json.dumps({"done": True}), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
