# /// script
# requires-python = "==3.12.*"
# dependencies = ["soundfile", "numpy>=2"]
# ///
"""Speaks the same lines with several versions of a voice, for listening to and for voice_score.py.

Half of the lines are new, the other half are the owner's own answers that were kept out of training. Those are spoken several
times, because one take says little about how a voice usually sounds, with a "..." where the owner paused. "+fast" is "Talk faster".
Usage: uv run --script workers/voice_try.py <folder made by voice_clips.py> [--takes N] <name=file.gguf:speaker[+fast]> [...]
Writes <folder>/listen/<name>/*.wav and <folder>/compare.json, which the hub shows.
"""
import base64
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENIZER = ROOT / "models/qwen3-tts-gguf/qwen-tokenizer-12hz-Q8_0.gguf"
LINES = [
    ("chill", "Yeah, I had cold pizza for breakfast, and honestly, no regrets at all."),
    ("hype", "Let's go! We actually did it, first place, nobody can stop us tonight!"),
    ("laughing", "No, no, stop, I can't breathe, did you see his face when it exploded?"),
    ("annoyed", "Bro, who put me in jail again? I was two seconds from the finish line."),
    ("sarcastic", "Oh, great, another kraken. Exactly what I needed right now, thank you so much."),
    ("shocked", "No! No way! Who just reset the entire game? Are you serious right now?"),
    ("serious", "For real though, thank you for being here tonight. It means a lot to me."),
    ("chill", "I think I'd pick the beach, because you can't play games with cold hands."),
]


def speak(gguf, speaker, lines, out):
    import numpy as np
    import soundfile as sf

    out.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(["uv", "run", "--quiet", "--script", str(ROOT / "workers/voice.py"), str(gguf), str(TOKENIZER), speaker],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    assert json.loads(p.stdout.readline() or "{}").get("ready"), f"{gguf} did not start"
    files = []
    for n, (mood, text, speed) in enumerate(lines):
        p.stdin.write(json.dumps({"id": n, "text": text, "mood": mood, "speed": speed}) + "\n")
        p.stdin.flush()
        pcm = b""
        while "done" not in (m := json.loads(p.stdout.readline())):
            assert "error" not in m, m
            pcm, rate = pcm + base64.b64decode(m["pcm"]), m["rate"]
        files.append(out / f"{n + 1}-{mood}.wav")
        sf.write(files[-1], np.frombuffer(pcm, "<i2"), rate, subtype="PCM_16")
    p.stdin.close()
    p.wait()
    return files


def main(folder, *versions):
    folder, versions, takes = Path(folder), list(versions), 4
    if "--takes" in versions:
        at = versions.index("--takes")
        takes = int(versions[at + 1])
        del versions[at:at + 2]
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    lines = [{"mood": mood, "text": text, "real": None} for mood, text in LINES]
    lines += [{"mood": c["mood"], "text": c["text"], "real": c["audio"], "said": c.get("said") or c["text"]} for c in clips if c["test"] and not c.get("skip")]
    jobs = lines + [line for line in lines if line["real"]] * (takes - 1)
    for line in lines:
        line["takes"], line["all"] = {}, {}
    names = []
    for v in versions:
        name, where = v.split("=", 1)
        gguf, speaker = where.rsplit(":", 1)
        speaker, *how = speaker.split("+")
        names.append(name)
        said = [(j["mood"], j.get("said", j["text"]), "fast" if "fast" in how else "normal") for j in jobs]
        files = speak(gguf, speaker, said, folder / "listen" / name)
        for line, file in zip(jobs, files):
            file = file.relative_to(folder).as_posix()
            line["takes"].setdefault(name, file)
            line["all"].setdefault(name, []).append(file)
    compare = {"voices": {name: {} for name in names}, "lines": lines}
    (folder / "compare.json").write_text(json.dumps(compare, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
