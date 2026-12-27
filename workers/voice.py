# /// script
# requires-python = "==3.12.*"
# dependencies = ["realtimetts-qwen-native[cuda12]==0.2.3", "numpy>=2"]
# ///
"""Speaks lines and sends the sound back while it is still being made. Needs about 3.4 GB of graphics memory.

Reads one JSON request per line: {"id": 1, "text": "...", "mood": "hype", "fast": true} or {"stop": true}, which drops everything
that is being said or waiting.
Writes one JSON answer per line: {"ready": true}, then per line {"id", "rate", "pcm"} pieces (16-bit mono, base64) and
{"id", "done": true, "first", "seconds"}, or {"id", "error"}.
Usage: uv run --script workers/voice.py <talker .gguf> <tokenizer .gguf> <voice name>
"""
import base64
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

from spoken import spoken

# Whatever the engine prints goes to the log, so it cannot break the answers.
answers = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
os.dup2(2, 1)
sys.stdin.reconfigure(encoding="utf-8")


# The first trained voice talks about a fifth slower than its owner. This brings it back without changing how it sounds.
FAST = " Talking fast."


def send(**message):
    answers.write(json.dumps(message) + "\n")
    answers.flush()


def longest(text):
    """The most sound pieces (12.5 a second) a line may take: about twice what slow speech needs. A voice that was trained
    too long can go on talking nonsense after the line, and this cuts it off."""
    return min(600, 60 + 2 * len(text))


def main(talker, tokenizer, voice):
    import numpy as np
    from qwentts_cpp import QwenTTS

    moods = json.loads((Path(__file__).parent / "moods.json").read_text(encoding="utf-8"))
    tts = QwenTTS(talker, tokenizer)
    for _ in tts.stream(text="Okay, we are live.", speaker=voice, instruct=moods["chill"], max_new_tokens=60):
        pass  # the first line after starting is slow, so nobody has to hear it
    send(ready=True)

    waiting, cancel = queue.Queue(), threading.Event()

    def listen():
        for line in sys.stdin:
            if not line.strip():
                continue
            request = json.loads(line)
            if request.get("stop"):
                cancel.set()
                while not waiting.empty():
                    waiting.get_nowait()
            else:
                waiting.put(request)
        waiting.put(None)

    threading.Thread(target=listen, daemon=True).start()
    while (request := waiting.get()) is not None:
        cancel.clear()
        id, start, first, made = request["id"], time.perf_counter(), None, 0.0
        text = spoken(request["text"])
        try:
            for piece, rate in tts.stream(text=text, speaker=voice, instruct=moods[request["mood"]] + (FAST if request.get("fast") else ""),
                                          max_new_tokens=longest(text), cancel_event=cancel):
                if cancel.is_set():
                    break
                first = first or time.perf_counter() - start
                made += len(piece) / rate
                pcm = (np.clip(piece, -1, 1) * 32767).astype("<i2").tobytes()
                send(id=id, rate=rate, pcm=base64.b64encode(pcm).decode())
            send(id=id, done=True, first=round(first or 0, 3), seconds=round(made, 2))
        except Exception as e:
            if cancel.is_set():
                send(id=id, done=True, first=round(first or 0, 3), seconds=round(made, 2))
            else:
                send(id=id, error=str(e) or type(e).__name__)


if __name__ == "__main__":
    main(*sys.argv[1:4])
