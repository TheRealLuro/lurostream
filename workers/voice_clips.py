# /// script
# requires-python = "==3.12.*"
# dependencies = ["faster-whisper==1.2.1", "av<18", "soundfile", "soxr", "numpy>=2"]
# ///
"""Turns recorded answers, with the text written out in the hub, into training clips: cuts the key presses and silence off both ends, evens out the loudness and
writes 24 kHz files. The recordings themselves are only read.

Usage: uv run --script workers/voice_clips.py <data folder> <output folder>
"""
import json
import sys
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from spoken import spoken

RATE = 24000
GOAL, PEAK = 10 ** (-22 / 20), 0.84  # how loud the voice is on average, and the loudest moment
LEAD, TAIL = 0.10, 0.22  # seconds kept around the speech, so soft endings survive


def loudness(x):
    voiced = x[np.abs(x) > 0.006]
    return float(np.sqrt(np.mean((voiced if len(voiced) > 400 else x).astype(np.float64) ** 2)) + 1e-9)


def even(x):
    """The clip at the same loudness as every other. A shout or a knock is turned down by itself, instead of keeping the whole clip quiet."""
    reach = int(0.005 * RATE)  # the gain starts to fall this long before a peak, so nothing clicks
    for _ in range(4):
        x = x * (GOAL / loudness(x))
        peak = sliding_window_view(np.pad(np.abs(x), 2 * reach), 4 * reach + 1).max(1)
        gain = np.minimum(1, PEAK / np.maximum(peak, 1e-9))
        x = x * np.convolve(np.pad(gain, reach, "edge"), np.ones(2 * reach + 1) / (2 * reach + 1), "valid")
    return x.astype(np.float32)


def main(data, out):
    import soundfile as sf
    import soxr
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    data, out = Path(data), Path(out)
    moods = json.loads((Path(__file__).parent / "moods.json").read_text(encoding="utf-8"))
    (out / "clips").mkdir(parents=True, exist_ok=True)
    rows = []
    for file in sorted((data / "lines").glob("*.json")):
        item = json.loads(file.read_text(encoding="utf-8"))
        id, line = item["id"], item["line"]
        if item["status"] != "kept" or not line["text"].strip():
            print("left out, no text or rejected:", id)
            continue
        mood = next((g[len("voice-"):] for g in item["groups"] if g.startswith("voice-")), "none")
        if mood not in moods:
            print("left out, mood not used:", mood, id)
            continue
        x, rate = sf.read(data / "lines" / item["file"], dtype="float32")
        speech = get_speech_timestamps(soxr.resample(x, rate, 16000), VadOptions(threshold=0.4, min_silence_duration_ms=300))
        if not speech:
            print("no speech", id)
            continue
        first, last = speech[0]["start"] / 16000 - LEAD, speech[-1]["end"] / 16000 + TAIL
        y = soxr.resample(x[max(0, int(first * rate)):int(last * rate)], rate, RATE)
        y = even(y)
        fade = int(0.01 * RATE)
        y[:fade] *= np.linspace(0, 1, fade)
        y[-fade:] *= np.linspace(1, 0, fade)
        sf.write(out / "clips" / f"{id}.wav", y, RATE, subtype="PCM_16")
        rows.append({"id": id, "audio": f"clips/{id}.wav", "text": spoken(line["text"]), "mood": mood, "seconds": round(len(y) / RATE, 2),
                     "test": line["held_out"], "distorted": any("distorts" in w for w in line["warnings"])})
    (out / "clips.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "clips,", round(sum(r["seconds"] for r in rows) / 60, 2), "minutes; test", sum(r["test"] for r in rows),
          "distorted", sum(r["distorted"] for r in rows))


if __name__ == "__main__":
    main(*sys.argv[1:3])
