# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "transformers==4.57.3", "faster-whisper==1.2.1", "av<18", "soundfile", "soxr", "numpy>=2"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# ///
"""Speaks the same lines with several versions of a voice and scores them.

like you:    how close the voice is to the owner's recordings, judged by a speaker recognition model that had no part in
             training (WavLM). The owner's own unused recordings show the best possible score, stock voices the worst.
wrong words: share of words a speech model hears differently from the text.
pace:        syllables a second on the owner's unused answers, next to the owner's own pace for the same words.
Usage: uv run --script workers/voice_try.py <folder made by voice_clips.py> [--takes N] <name=file.gguf:speaker[+fast]> [...]
Writes <folder>/listen/<name>/*.wav, <folder>/scores.json and <folder>/compare.json, which the hub shows.
"""
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

from spoken import spoken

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


def syllables(text):
    words = re.findall(r"[a-z']+", text.lower())
    return sum(max(1, len(re.findall(r"[aeiouy]+", re.sub(r"e$", "", w)))) for w in words)


def speak(gguf, speaker, lines, out, fast):
    import numpy as np
    import soundfile as sf

    out.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(["uv", "run", "--quiet", "--script", str(ROOT / "workers/voice.py"), str(gguf), str(TOKENIZER), speaker],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    assert json.loads(p.stdout.readline() or "{}").get("ready"), f"{gguf} did not start"
    files, first = [], []
    for n, (mood, text) in enumerate(lines):
        p.stdin.write(json.dumps({"id": n, "text": text, "mood": mood, "fast": fast}) + "\n")
        p.stdin.flush()
        pcm = b""
        while "done" not in (m := json.loads(p.stdout.readline())):
            assert "error" not in m, m
            pcm, rate = pcm + base64.b64decode(m["pcm"]), m["rate"]
        first.append(m["first"])
        files.append(out / f"{n + 1}-{mood}.wav")
        sf.write(files[-1], np.frombuffer(pcm, "<i2"), rate, subtype="PCM_16")
    p.stdin.close()
    p.wait()
    return files, sorted(first)[len(first) // 2]


def main(folder, *versions):
    import numpy as np
    import soundfile as sf
    import soxr
    import torch
    from faster_whisper import WhisperModel
    from transformers import AutoFeatureExtractor, WavLMForXVector

    folder, versions = Path(folder), list(versions)
    takes = 1
    if "--takes" in versions:
        at = versions.index("--takes")
        takes = int(versions[at + 1])
        del versions[at:at + 2]
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    unused = [c for c in clips if c["test"] and not c.get("skip")]
    lines = (LINES + [(c["mood"], c["text"]) for c in unused]) * takes
    made = {}
    for v in versions:
        name, where = v.split("=", 1)
        gguf, speaker = where.rsplit(":", 1)
        speaker, fast = speaker.removesuffix("+fast"), speaker.endswith("+fast")
        made[name] = speak(gguf, speaker, lines, folder / "listen" / name, fast)

    prepare = AutoFeatureExtractor.from_pretrained("microsoft/wavlm-base-plus-sv")
    judge = WavLMForXVector.from_pretrained("microsoft/wavlm-base-plus-sv").eval()

    @torch.no_grad()
    def who(path):
        x, rate = sf.read(path, dtype="float32")
        v = judge(**prepare(soxr.resample(x, rate, 16000), sampling_rate=16000, return_tensors="pt")).embeddings[0]
        return (v / v.norm()).numpy()

    known = np.mean([who(folder / c["audio"]) for c in clips if not c["test"]], axis=0)
    known /= np.linalg.norm(known)
    like = lambda files: [round(float(who(f) @ known), 3) for f in files]
    listener = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=8)
    same_sound = {"outta": "out of", "gonna": "going to", "cause": "because", "'cause": "because", "wanna": "want to", "yeah": "yep"}
    plain = lambda s: " ".join(same_sound.get(w, w).replace("'s", "s") for w in re.sub(r"[^a-z' ]", " ", spoken(s).lower()).split()).split()

    def wrong(path, text):
        heard = plain(" ".join(s.text for s in listener.transcribe(str(path), language="en", beam_size=1)[0]))
        want, row = plain(text), list(range(len(heard) + 1))
        for i, a in enumerate(want, 1):
            last, row[0] = row[0], i
            for j, b in enumerate(heard, 1):
                last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (a != b))
        return row[-1], len(want), " ".join(heard)

    def pace(files):
        """From the first to the last sound, so silence at the ends does not count."""
        spoken = 0
        for f in files:
            x, rate = sf.read(f, dtype="float32")
            n = rate // 50
            level = np.sqrt((x[: len(x) // n * n].reshape(-1, n) ** 2).mean(1) + 1e-12)
            loud = np.flatnonzero(level > np.percentile(level, 95) / 40)
            spoken += (loud[-1] + 1 - loud[0]) / 50
        return spoken

    same = sum(syllables(c["text"]) for c in unused)
    scores = {"your own unused recordings": {"like": like([folder / c["audio"] for c in unused]),
                                           "pace": round(same / pace([folder / c["audio"] for c in unused]), 2)}}
    for name, (files, first) in made.items():
        errors = [wrong(f, text) for f, (_, text) in zip(files, lines)]
        scores[name] = {"like": like(files), "wrong_words": round(sum(e[0] for e in errors) / sum(e[1] for e in errors), 3),
                        "misheard": {lines[i][1]: e[2] for i, e in enumerate(errors) if e[0]},
                        "pace": round(same * takes / pace([f for i, f in enumerate(files) if i % (len(lines) // takes) >= len(LINES)]), 2),
                        "first_sound": first, "seconds": [round(sf.info(f).duration, 1) for f in files]}
    (folder / "scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
    own = scores["your own unused recordings"]["pace"]
    each = len(lines) // takes
    compare = {
        "voices": {name: {"like": round(float(np.mean(s["like"])), 3), "wrong_words": s["wrong_words"], "pace": s["pace"], "own_pace": own}
                   for name, s in scores.items() if name in made},
        "lines": [{"mood": mood, "text": text, "real": unused[i - len(LINES)]["audio"] if i >= len(LINES) else None,
                   "takes": {name: files[i].relative_to(folder).as_posix() for name, (files, _) in made.items()}}
                  for i, (mood, text) in enumerate(lines[:each])],
    }
    (folder / "compare.json").write_text(json.dumps(compare, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, s in scores.items():
        print(f"{name:28} like you {np.mean(s['like']):.3f}  wrong words {s.get('wrong_words', 0):.1%}  pace {s['pace']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
