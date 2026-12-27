"""Short clips of the voice model's own two stock speakers in every mood. They are mixed into training so that the model keeps its
moods, and voice_score.py uses them as "somebody else". Nothing of the owner is in them.

Usage: python workers/voice_anchors.py [output folder]      (needs the "speak" models of get_models.py, about a minute)
"""
import base64
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GGUF = ROOT / "models/qwen3-tts-gguf"
LINES = [
    ("laughing", "Hahaha, wait, hold on! You're telling me he actually tried that and it worked?"),
    ("laughing", "I can't, I can't breathe, haha, he walked straight into the trap again!"),
    ("shocked", "Whoa, hold everything! Did you just see what happened in the background?"),
    ("shocked", "No! No way! We were one second away from winning, are you serious?"),
    ("hype", "Let's go! Wait until you see this one, my jaw literally dropped to the floor!"),
    ("annoyed", "Come on, man. That is the third time tonight, and I am so done with this level."),
    ("sarcastic", "Oh, great idea. Let's all jump off the cliff together, what could possibly go wrong?"),
    ("serious", "Honestly, it took me a long time to get here, and I'm grateful for everybody who stayed."),
    ("chill", "Yeah, we are live every evening, so grab a drink and hang out for a while."),
]


def record(speaker, out):
    log = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
    p = subprocess.Popen(["uv", "run", "--quiet", "--script", str(ROOT / "workers/voice.py"), str(GGUF / "qwen-talker-1.7b-customvoice-Q8_0.gguf"),
                          str(GGUF / "qwen-tokenizer-12hz-Q8_0.gguf"), speaker],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8")
    if not json.loads(p.stdout.readline() or "{}").get("ready"):
        p.wait()
        log.seek(0)
        raise SystemExit("The voice did not start. Are its files there (uv run --script workers/get_models.py --list), and is about 4 GB of\n"
                         "graphics memory free? The last thing it said:\n" + "\n".join(log.read().strip().splitlines()[-4:]))
    rows = []
    for n, (mood, text) in enumerate(LINES):
        p.stdin.write(json.dumps({"id": n, "text": text, "mood": mood}) + "\n")
        p.stdin.flush()
        pcm = b""
        while "done" not in (m := json.loads(p.stdout.readline())):
            if "error" in m:
                raise SystemExit(m["error"])
            pcm, rate = pcm + base64.b64decode(m["pcm"]), m["rate"]
        file = out / f"{speaker}-{n:02}.wav"
        with wave.open(str(file), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        rows.append({"audio": file.name, "text": text, "mood": mood, "speaker": speaker, "seconds": round(len(pcm) / 2 / rate, 2)})
    p.stdin.close()
    p.wait()
    (out / f"{speaker}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(speaker, len(rows), "clips,", round(sum(r["seconds"] for r in rows)), "seconds", flush=True)


def main(out=ROOT / "models/voice-anchors"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for speaker in ("aiden", "ryan"):
        record(speaker, out)


if __name__ == "__main__":
    main(*sys.argv[1:2])
