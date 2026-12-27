# /// script
# requires-python = "==3.12.*"
# dependencies = ["faster-whisper==1.2.1", "av<18", "soundfile", "soxr", "numpy>=2"]
# ///
"""Turns recorded answers into training clips: cuts the key presses and silence off both ends, evens out the loudness and
writes 24 kHz files. The recordings themselves are only read.

Usage: uv run --script workers/voice_clips.py <data folder> <text.json> <output folder>
"""
import json
import sys
from pathlib import Path

RATE = 24000
LEAD, TAIL = 0.10, 0.22  # seconds kept around the speech, so soft endings survive


def loudness(x):
    import numpy as np

    voiced = x[np.abs(x) > 0.006]
    return float(np.sqrt(np.mean((voiced if len(voiced) > 400 else x).astype(np.float64) ** 2)) + 1e-9)


def main(data, text_file, out):
    import numpy as np
    import soundfile as sf
    import soxr
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    data, out = Path(data), Path(out)
    (out / "clips").mkdir(parents=True, exist_ok=True)
    texts = json.loads(Path(text_file).read_text(encoding="utf-8"))
    rows = []
    for id, said in texts.items():
        item = json.loads((data / "lines" / f"{id}.json").read_text(encoding="utf-8"))
        mood = next(g[len("voice-"):] for g in item["groups"] if g.startswith("voice-"))
        x, rate = sf.read(data / "lines" / item["file"], dtype="float32")
        spoken = get_speech_timestamps(soxr.resample(x, rate, 16000), VadOptions(threshold=0.4, min_silence_duration_ms=300))
        if not spoken:
            print("no speech", id)
            continue
        first, last = spoken[0]["start"] / 16000 - LEAD, spoken[-1]["end"] / 16000 + TAIL
        y = soxr.resample(x[max(0, int(first * rate)):int(last * rate)], rate, RATE)
        goal = 10 ** ((-23.5 if mood == "whisper" else -20) / 20)
        y = y * min(goal / loudness(y), 0.84 / (np.abs(y).max() + 1e-9))
        fade = int(0.01 * RATE)
        y[:fade] *= np.linspace(0, 1, fade)
        y[-fade:] *= np.linspace(1, 0, fade)
        sf.write(out / "clips" / f"{id}.wav", y, RATE, subtype="PCM_16")
        line = item["line"]
        rows.append({"id": id, "audio": f"clips/{id}.wav", "text": said["text"], "mood": mood, "seconds": round(len(y) / RATE, 2),
                     "test": line["held_out"], "distorted": any("distorts" in w for w in line["warnings"])})
    (out / "clips.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "clips,", round(sum(r["seconds"] for r in rows) / 60, 2), "minutes; test", sum(r["test"] for r in rows),
          "distorted", sum(r["distorted"] for r in rows))


if __name__ == "__main__":
    main(*sys.argv[1:4])
