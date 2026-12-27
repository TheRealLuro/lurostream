# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "transformers==4.57.3", "librosa", "soundfile", "soxr", "numpy>=2", "onnxruntime", "kaldi-native-fbank",
#                 "praat-parselmouth", "huggingface-hub"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# ///
"""Scores how close each voice is to the owner, from 0 (somebody else) to 1 (the owner).

voice:  who is speaking. Cosine similarity of speaker embeddings (WeSpeaker ResNet34, CC-BY-4.0).
range:  how high and low the pitch goes, and how often.
melody: how the pitch glides from moment to moment.
energy: how loudness moves, from quiet to loud.
pace:   length next to the owner's own recording of the same line. 0.9 is 10% off. From the text alone, without being told how
        the owner said it, even the owner's own lengths can only be guessed to about 0.88.
pauses: whether it stops where the owner stops: 1 is in all the same places and nowhere else (F1, pauses from 0.25 s).
words:  share of letters that a literal speech model (NVIDIA Parakeet, CC-BY-4.0) hears right, next to the owner's share.

The first four compare all test lines together with the owner's other recordings. 1 is what the owner's own recordings get, in
random sets of the same size, and 0 is what the model's built-in speakers get. "give" is how much that 1 varies by chance.
The idea of comparing how values are spread, and not averages, is from TTSDS (arXiv 2407.12707).
Each line is also set against the owner's recording of it: speed, pitch, cosine and words, to see what to improve.
Rhythm and mood were tried and left out: they could not tell the owner from somebody else, or one mood from another.
Usage: uv run --script workers/voice_score.py <folder that voice_try.py has filled>
Adds all of this to <folder>/compare.json. Everything runs on this PC.
"""
import difflib
import json
import re
import sys
from pathlib import Path

import numpy as np

from spoken import spoken
from timing import listener, syllables

ROOT = Path(__file__).resolve().parent.parent
PARTS = ("voice", "range", "melody", "energy", "pace", "pauses", "words")
STOP = 0.25  # seconds
SPREADS = {"range": ("range",), "melody": ("glide5", "glide20"), "energy": ("push", "level")}


def count(x, low, high, step):
    return np.histogram(np.clip(x, low, high - 1e-6), round((high - low) / step), (low, high))[0].astype(float)


def shape(pitch, level):
    """Pitch in Hz (0 where there is none) and loudness in dB, 100 a second, turned into counts that can be added up."""
    top = np.percentile(level, 95)
    loud = np.flatnonzero(level > top - 25)
    pitch, level = pitch[loud[0]:loud[-1] + 1], level[loud[0]:loud[-1] + 1] - top
    voiced, tone = pitch > 0, 12 * np.log2(np.where(pitch > 0, pitch, 1) / 55)
    glide = {f"glide{k}": count((tone[k:] - tone[:-k])[voiced[k:] & voiced[:-k]], -9, 9, 0.75) for k in (5, 20)}
    return {"seconds": len(level) / 100, "pitch": float(np.median(tone[voiced])) if voiced.any() else 0.0,
            "range": count(tone[voiced], 0, 48, 1), **glide,
            "push": count(level[5:] - level[:-5], -21, 21, 1.5), "level": count(np.maximum(level, -30), -30, 9, 1.5)}


def clear(text, heard):
    plain = lambda s: " ".join(re.sub(r"[^a-z' ]", " ", spoken(s).lower().replace("-", " ")).split())
    return difflib.SequenceMatcher(None, plain(text), plain(heard), autojunk=False).ratio()


def alike(some, rest):
    """How alike two sets of measured clips are, each part from 0 to 1."""
    def shared(key):
        a, b = (sum(m[key] for m in clips) for clips in (some, rest))
        return float(np.minimum(a / a.sum(), b / b.sum()).sum())

    middle = np.mean([m["who"] for m in rest], axis=0)
    return {"voice": float(np.mean([m["who"] @ middle for m in some]) / np.linalg.norm(middle)),
            **{part: float(np.mean([shared(k) for k in keys])) for part, keys in SPREADS.items()}}


def owner(clips, size, rounds=200):
    """What random sets of the owner's recordings get against the others: the middle, and how much it varies."""
    dice, rows = np.random.default_rng(0), []
    for _ in range(rounds):
        order = dice.permutation(len(clips))
        rows.append(list(alike([clips[i] for i in order[:size]], [clips[i] for i in order[size:]]).values()))
    parts = ("voice", *SPREADS)
    return dict(zip(parts, np.median(rows, 0).tolist())), dict(zip(parts, np.std(rows, 0).tolist()))


def beside(m, real):
    """One spoken line next to the owner's recording of it. Speed 0.1 is 10% faster, pitch 1 is a semitone higher."""
    speed = (syllables(m["text"]) / m["seconds"]) / (syllables(real["text"]) / real["seconds"])
    return {"cosine": float(m["who"] @ real["who"]), "speed": speed - 1, "pitch": m["pitch"] - real["pitch"],
            "pauses": same_stops(m["pauses"], real["pauses"]), "words": clear(m["text"], m["heard"])}


def same_stops(mine, real):
    if mine is None or real is None:
        return 0.0
    mine, real = (np.array(p[:-1]) >= STOP for p in (mine, real))
    return float(2 * (mine & real).sum() / (mine.sum() + real.sum())) if mine.any() or real.any() else 1.0


def scores(got, own, stranger, pace, pauses, words):
    out = {p: (got[p] - stranger[p]) / max(own[p] - stranger[p], 0.02) for p in got} | {"pace": pace, "pauses": pauses, "words": words}
    out = {p: round(float(np.clip(out[p], 0, 1)), 3) for p in PARTS}
    return {"all": round(float(np.mean(list(out.values()))), 3), **out}


def measure(clips):
    """Measures (file or samples at 16 kHz, text) pairs."""
    from concurrent.futures import ThreadPoolExecutor

    import kaldi_native_fbank as knf
    import onnxruntime as ort
    import parselmouth
    import soundfile as sf
    import soxr
    from huggingface_hub import hf_hub_download

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    judge = ort.InferenceSession(hf_hub_download("Wespeaker/wespeaker-voxceleb-resnet34-LM", "voxceleb_resnet34_LM.onnx"), options,
                                 providers=["CPUExecutionProvider"])

    def one(clip):
        x, text = clip
        if not isinstance(x, np.ndarray):
            x, rate = sf.read(x, dtype="float32")
            x = soxr.resample(x, rate, 16000)
        o = knf.FbankOptions()
        o.frame_opts.dither, o.frame_opts.window_type, o.frame_opts.samp_freq = 0, "hamming", 16000
        o.mel_opts.num_bins, o.use_energy = 80, False
        bank = knf.OnlineFbank(o)
        bank.accept_waveform(16000, (x * 32768).tolist())
        bank.input_finished()
        m = np.stack([bank.get_frame(i) for i in range(bank.num_frames_ready)])
        who = judge.run(None, {judge.get_inputs()[0].name: (m - m.mean(0))[None].astype("float32")})[0][0]
        pitch = parselmouth.Sound(x.astype("float64"), 16000).to_pitch_ac(time_step=0.01, pitch_floor=65, pitch_ceiling=500)
        at, hz = np.round(pitch.xs() * 100).astype(int), pitch.selected_array["frequency"]
        level = 20 * np.log10(np.sqrt((x[:len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1)) + 1e-6)
        full = np.zeros(len(level))
        full[at[at < len(level)]] = hz[at < len(level)]
        return x, {"text": text, "who": who / np.linalg.norm(who), **shape(full, level)}

    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(one, clips))
    listen = listener()
    for x, m in got:
        m["heard"], found = listen(x, m["text"])
        m["pauses"] = found and found[0]
    return [m for _, m in got]


def main(folder):
    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(folder)
    compare = json.loads((folder / "compare.json").read_text(encoding="utf-8"))
    clips = [c for c in json.loads((folder / "clips.json").read_text(encoding="utf-8")) if not c.get("skip")]
    anchors = ROOT / "models/voice-anchors"
    others = [c for f in sorted(anchors.glob("*.json")) for c in json.loads(f.read_text(encoding="utf-8"))]
    takes = [(name, line, f) for line in compare["lines"] for name in compare["voices"] for f in line["all"][name]]
    got = iter(measure([(folder / c["audio"], c["text"]) for c in clips] + [(anchors / c["audio"], c["text"]) for c in others]
                       + [(folder / f, line["text"]) for _, line, f in takes]))
    mine = {c["audio"]: next(got) for c in clips}
    others = [next(got) for _ in others]
    takes = [(name, line, next(got)) for name, line, _ in takes]

    recorded = [line for line in compare["lines"] if line["real"]]
    rest = [mine[c["audio"]] for c in clips if not c["test"]]
    own, varies = owner(list(mine.values()), len(recorded))
    stranger = alike(others, rest)
    right = float(np.mean([clear(m["text"], m["heard"]) for m in mine.values()]))
    compare["give"] = {p: round(float(varies[p] / (own[p] - stranger[p])), 3) for p in varies}
    compare["cosine"] = {"you": round(own["voice"], 3), "somebody else": round(stranger["voice"], 3)}
    for name in compare["voices"]:
        said = [(line, m) for n, line, m in takes if n == name]
        pairs = [(line, beside(m, mine[line["real"]])) for line, m in said if line["real"]]
        for line in recorded:
            rows = [p for at, p in pairs if at is line]
            line.setdefault("beside", {})[name] = {k: round(float(np.mean([r[k] for r in rows])), 3) for k in rows[0]}
        ratio = [1 + line["beside"][name]["speed"] for line in recorded]
        heard = float(np.mean([clear(m["text"], m["heard"]) for _, m in said]))
        found = alike([m for line, m in said if line["real"]], rest)
        stops = float(np.mean([line["beside"][name]["pauses"] for line in recorded]))
        compare["voices"][name] = scores(found, own, stranger, float(np.mean([min(r, 1 / r) for r in ratio])), stops, heard / right)
        compare["voices"][name]["speed"] = round(float(np.mean(ratio)) - 1, 3)
        compare["cosine"][name] = round(found["voice"], 3)
    (folder / "compare.json").write_text(json.dumps(compare, indent=1, ensure_ascii=False), encoding="utf-8")

    print(f"{'':24}" + "".join(f"{p:>8}" for p in ("all", *PARTS, "cosine", "speed")))
    for name, v in compare["voices"].items():
        print(f"{name:24}" + "".join(f"{v[p]:8.2f}" for p in ("all", *PARTS)) + f"{compare['cosine'][name]:8.3f}{v['speed']:+8.0%}")
    print(f"{'give or take':24}{'':8}" + "".join(f"{compare['give'][p]:8.2f}" for p in compare["give"]))
    print("cosine:", compare["cosine"])


if __name__ == "__main__":
    main(sys.argv[1])
