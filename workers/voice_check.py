# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "transformers>=4.57,<5", "librosa", "soundfile", "soxr", "numpy>=2"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# ///
"""Compares the text of every clip with its sound.

Clips whose text does not match stay out of training. A voice that learns from text with missing last words learns to go on
talking after the line. The others get "said", the text with "..." where the owner really pauses, and "speed" (see timing.py).

Listens with a second, literal speech model (NVIDIA Parakeet CTC, CC-BY-4.0), which writes every sound and does not tidy up.
Usage: uv run --script workers/voice_check.py <folder made by voice_clips.py>
Adds "skip" with the reason, or "said" and "speed", to clips.json. Everything runs on this PC.
"""
import difflib
import json
import re
import sys
from pathlib import Path

from spoken import spoken
from timing import halves, listener, mark, speed, talking

LONGEST = 27  # seconds; training cannot take much more, so a longer clip becomes two
AGREE = 0.70  # share of letters that must match; slang and laughs never reach 1


def words(text):
    return re.sub(r"[^a-z' ]", " ", spoken(text).lower().replace("-", " ")).split()


def problem(text, heard):
    """Why the text cannot be trusted, or None. Compares sounds-alike spelling loosely, letter by letter."""
    want, got = " ".join(words(text)), " ".join(words(heard))
    match = difflib.SequenceMatcher(None, want, got, autojunk=False)
    if match.ratio() < AGREE:
        return f"the sound and the text differ, heard: {heard[-60:]}"
    blocks = [b for b in match.get_matching_blocks() if b.size >= 3]
    end = blocks[-1] if blocks else None
    if end is None or len(got) - (end.b + end.size) >= 6:
        return f"words are missing at the end, heard: {heard[-60:]}"
    if len(want) - (end.a + end.size) >= 8:
        return f"the text goes on after the sound, heard: {heard[-60:]}"
    return None


def main(folder):
    import soundfile as sf
    import soxr

    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(folder)
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    listen = listener()
    for c in clips:
        x, rate = sf.read(folder / c["audio"], dtype="float32")
        c["heard"], found = listen(soxr.resample(x, rate, 16000), c["text"])
        for old in ("skip", "said", "speed"):
            c.pop(old, None)
        if why := problem(c["text"], c["heard"]) or (None if found else "too short for its text"):
            c["skip"] = why
            print(f"left out {c['id']}: {why} | text: {c['text'][-60:]}")
            continue
        if c["seconds"] > LONGEST and not c["test"] and (cut := halves(soxr.resample(x, rate, 16000), c["text"], found[0], LONGEST)):
            at, parts = int(cut[0] * rate), []
            for name, y, text in (("a", x[:at], cut[1]), ("b", x[at:], cut[2])):
                parts.append({**c, "id": c["id"] + name, "audio": f"clips/{c['id']}{name}.wav", "text": text, "seconds": round(len(y) / rate, 2)})
                sf.write(folder / parts[-1]["audio"], y, rate, subtype="PCM_16")
            clips += parts  # their turn comes at the end of this same loop
            c["skip"] = "too long, so it became two clips"
            continue
        c["pauses"] = [round(p, 2) for p in found[0]]
        c["said"] = spoken(mark(c["text"], found[0]))
        c["speed"] = speed(talking(c["text"], *found))
    (folder / "clips.json").write_text(json.dumps(clips, indent=1, ensure_ascii=False), encoding="utf-8")
    print(sum("skip" in c for c in clips), "of", len(clips), "left out;", sum(c.get("said", "").count("...") for c in clips), "pauses marked")


if __name__ == "__main__":
    main(sys.argv[1])
