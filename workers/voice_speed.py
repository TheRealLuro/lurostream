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
Usage: uv run --script workers/voice_speed.py <model folder> <folder for sample clips> [Luro's address]

With Luro's address (a running llama-server, such as http://127.0.0.1:8091) it also times whole replies: a chat
message goes to Luro, and each sentence is spoken as soon as Luro has written it, both on the same card.
"""
import json
import queue
import re
import sys
import threading
import time
import urllib.request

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
CHAT = [
    "first time here, what game is this", "bro you just fell off the same ledge three times", "luna_99 sent a Galaxy",
    "whats your go to snack on stream", "you should jump in the lava", "why do you sound tired today",
    "THE KRAKEN IS BEHIND YOU", "tell us the dumbest thing you did as a kid", "your aim is terrible lol",
    "just got home from work, long day",
]
PERSONA = ("You are a loose, funny live streamer talking out loud to your chat. Answer the message in two to four short "
           "spoken sentences. No emoji, no stage directions, no lists.")
CHUNKS = (4, 8)  # frames of sound per piece, 12 frames a second


def luro_sentences(address, message, out):
    """Puts each sentence in `out` as soon as it is complete, then None, or the error that stopped it."""
    try:
        body = {"messages": [{"role": "system", "content": PERSONA}, {"role": "user", "content": message}],
                "stream": True, "temperature": 1.0, "top_p": 0.95, "max_tokens": 160,
                "chat_template_kwargs": {"enable_thinking": False}}
        request = urllib.request.Request(address + "/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        text = ""
        with urllib.request.urlopen(request, timeout=30) as reply:
            for line in reply:
                line = line.decode("utf-8").strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                choices = json.loads(line[6:]).get("choices")
                text += (choices[0]["delta"].get("content") or "") if choices else ""
                while cut := re.search(r"(?<=[.!?])\s+", text):
                    out.put(text[:cut.start()].strip())
                    text = text[cut.end():]
        if text.strip():
            out.put(text.strip())
        out.put(None)
    except Exception as e:
        out.put(e)


def main(model_dir, out_dir, luro=None):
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
    for chunk in CHUNKS[:1] if luro else CHUNKS:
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
    if luro:
        written, firsts, gaps, words = [], [], [], 0
        for n, message in enumerate(["hello"] + CHAT):  # the first reply only warms up
            sentences = queue.Queue()
            start = time.perf_counter()
            threading.Thread(target=luro_sentences, args=(luro, message, sentences), daemon=True).start()
            first = ready = played_until = None
            gap, pieces, text = 0.0, [], []
            while (sentence := sentences.get(timeout=40)) is not None:
                if isinstance(sentence, Exception):
                    raise sentence
                ready = ready or time.perf_counter() - start
                text.append(sentence)
                for piece, rate, _ in tts.generate_custom_voice_streaming(
                        text=sentence, speaker="ryan", language="English", instruct="Lively and natural.", chunk_size=4,
                        max_new_tokens=400):
                    now = time.perf_counter() - start
                    if first is None:
                        first = played_until = now
                    gap = max(gap, now - played_until)
                    played_until = max(played_until, now) + len(piece) / rate
                    pieces.append(piece)
            if n == 0:
                continue
            written.append(ready)
            firsts.append(first)
            gaps.append(gap)
            words += len(" ".join(text).split())
            sf.write(f"{out_dir}/reply{n}.wav", np.concatenate(pieces), rate)
            print(f"  {message!r} -> {' '.join(text)!r} first sound {first:.2f} s, gap {gap:.2f} s")
        print(f"whole replies: first sentence written median {np.median(written):.2f} s | first sound median "
              f"{np.median(firsts):.2f} s, worst {max(firsts):.2f} s | worst gap {max(gaps):.2f} s | {words} words")
    free, total = torch.cuda.mem_get_info()
    print(f"graphics memory: {torch.cuda.max_memory_allocated() / 2**30:.2f} GB used, "
          f"{torch.cuda.max_memory_reserved() / 2**30:.2f} GB held, whole card {(total - free) / 2**30:.2f} of {total / 2**30:.1f} GB")
    with open(f"{out_dir}/clips.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(s) + "\n" for s in said)


if __name__ == "__main__":
    main(*sys.argv[1:4])
