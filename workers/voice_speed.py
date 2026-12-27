# /// script
# requires-python = "==3.12.*"
# dependencies = ["faster-qwen3-tts==0.5.4", "transformers==5.15.1", "torch==2.10.*", "torchaudio==2.10.*"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# torchaudio = { index = "pytorch" }
# ///
"""How fast the voice model speaks on this graphics card, streaming, with faster-qwen3-tts.

first sound: from asking to the first piece of sound. Target: 1.0 s or less for 95% of replies.
speed:       seconds of sound per second of work. Above 1 keeps up with real time. Target: 1.5.
gap:         the longest silence a listener would hear mid-sentence because sound came too late. Target: 0.
Usage: uv run --script workers/voice_speed.py <model folder> <folder for sample clips>
"""
import json
import sys
import time

LINES = [
    ("No way! A galaxy? You are insane, thank you so much!", "Very excited, almost shouting."),
    ("Coffee. Always coffee. Energy drinks make my hands shake and then I miss every jump.", "Relaxed and casual."),
    ("Oh great, another loading screen. My favorite part of the whole game.", "Dry and sarcastic."),
    ("Okay, that one was not my fault. Did you see that? The floor just disappeared!", "Annoyed."),
    ("Wait, what? Where did that thing even come from?", "Shocked."),
    ("Be quiet, be quiet. He is right around the corner.", "Whispering."),
    ("Honestly, take a break if you need one. The game will still be here tomorrow.", "Serious and warm."),
    ("Haha, stop it, I can't breathe! Why is he walking like that?", "Laughing."),
]
CHUNKS = (4, 8)  # frames of sound per piece, 12 frames a second


def main(model_dir, out_dir):
    import numpy as np
    import soundfile as sf
    import torch
    from faster_qwen3_tts import FasterQwen3TTS

    t = time.perf_counter()
    tts = FasterQwen3TTS.from_pretrained(model_dir, device="cuda", dtype=torch.bfloat16)
    loaded = time.perf_counter() - t

    def say(text, mood, chunk, seed):
        torch.manual_seed(seed)
        torch.cuda.synchronize()
        start = time.perf_counter()
        pieces, first, gap, played_until = [], None, 0.0, None
        for piece, rate, _ in tts.generate_custom_voice_streaming(
                text=text, speaker="ryan", language="English", instruct=mood, chunk_size=chunk, max_new_tokens=400):
            now = time.perf_counter() - start
            if first is None:
                first = played_until = now
            gap = max(gap, now - played_until)
            played_until = max(played_until, now) + len(piece) / rate
            pieces.append(piece)
        took = time.perf_counter() - start
        sound = np.concatenate(pieces)
        return sound, rate, first, took, gap

    t = time.perf_counter()
    say(*LINES[0], 8, 0)
    print(f"{torch.cuda.get_device_name(0)}, loaded in {loaded:.1f} s, first ever line took {time.perf_counter() - t:.1f} s")
    torch.cuda.reset_peak_memory_stats()

    said = []
    for chunk in CHUNKS:
        firsts, gaps, total_sound, total_work = [], [], 0.0, 0.0
        for n, (text, mood) in enumerate(LINES):
            sound, rate, first, took, gap = say(text, mood, chunk, n + 1)
            firsts.append(first)
            gaps.append(gap)
            total_sound += len(sound) / rate
            total_work += took
            path = f"{out_dir}/chunk{chunk}_line{n + 1}.wav"
            sf.write(path, sound, rate)
            said.append({"id": text, "path": path})
        print(f"chunk {chunk}: first sound median {np.median(firsts):.2f} s, worst {max(firsts):.2f} s | "
              f"speed {total_sound / total_work:.2f}x | worst gap {max(gaps):.2f} s | {total_sound:.0f} s of sound")
    free, total = torch.cuda.mem_get_info()
    print(f"graphics memory: {torch.cuda.max_memory_allocated() / 2**30:.2f} GB used, "
          f"{torch.cuda.max_memory_reserved() / 2**30:.2f} GB held, whole card {(total - free) / 2**30:.2f} of {total / 2**30:.1f} GB")
    with open(f"{out_dir}/clips.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(s) + "\n" for s in said)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
