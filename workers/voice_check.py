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
"""Finds clips whose text does not match the sound, and keeps them out of training. A voice that learns from text with missing
last words learns to go on talking after the line.

Listens with a second, literal speech model (NVIDIA Parakeet CTC, CC-BY-4.0), which writes every sound and does not tidy up.
Usage: uv run --script workers/voice_check.py <folder made by voice_clips.py>
Adds "skip" with the reason to clips.json. Everything runs on this PC.
"""
import difflib
import json
import re
import sys
from pathlib import Path

from spoken import spoken

MODEL = "nvidia/parakeet-ctc-0.6b"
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
    import torch
    from transformers import AutoModelForCTC, AutoProcessor

    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(folder)
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(MODEL)
    model = AutoModelForCTC.from_pretrained(MODEL, dtype=torch.float32).to(device).eval()
    for c in clips:
        x, rate = sf.read(folder / c["audio"], dtype="float32")
        inputs = processor(soxr.resample(x, rate, 16000), sampling_rate=16000, return_tensors="pt").to(device)
        with torch.no_grad():
            c["heard"] = processor.batch_decode(model.generate(**inputs), skip_special_tokens=True)[0]
        c.pop("skip", None)
        if why := problem(c["text"], c["heard"]):
            c["skip"] = why
            print(f"left out {c['id']}: {why} | text: {c['text'][-60:]}")
    (folder / "clips.json").write_text(json.dumps(clips, indent=1, ensure_ascii=False), encoding="utf-8")
    print(sum("skip" in c for c in clips), "of", len(clips), "left out")


if __name__ == "__main__":
    main(sys.argv[1])
