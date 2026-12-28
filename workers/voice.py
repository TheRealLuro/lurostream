# /// script
# requires-python = "==3.12.*"
# dependencies = ["realtimetts-qwen-native[cuda12]==0.2.3", "numpy>=2"]
# ///
"""Speaks lines and sends the sound back while it is still being made. Needs about 3.4 GB of graphics memory.

Reads one JSON request per line: {"id": 1, "text": "...", "mood": "hype", "speed": "fast"} or {"stop": true}, which drops everything
that is being said or waiting. With "whole": true the line is spoken in one breath, the way quick talk flows. Its own pauses are kept,
but none gets longer than a real one.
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

from pacing import Pacer, Tempo, fault, haste, parts, shortened
from spoken import spoken

# Whatever the engine prints goes to the log, so it cannot break the answers.
answers = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
os.dup2(2, 1)
sys.stdin.reconfigure(encoding="utf-8")


# The same words as in training.
SPEEDS = {"slow": " Talking slowly.", "fast": " Talking fast."}
# Spoken in parts, a voice talks slower than usual. One step faster and a slight speed-up of the sound make up for that.
IN_PARTS = {"slow": "", "normal": SPEEDS["fast"], "fast": SPEEDS["fast"]}
SPEED_UP = 1.1


def send(**message):
    answers.write(json.dumps(message) + "\n")
    answers.flush()


def longest(text):
    """The most sound pieces (12.5 a second) a line may take: about twice what slow speech needs. A voice that was trained
    too long can go on talking nonsense after the line, and this cuts it off."""
    return min(600, 60 + 2 * len(text))


def paced(tts, text, voice, mood, speed, cancel):
    """Speaks the text with a real pause at every "..."."""
    split = parts(text)
    if len(split) < 2:
        text = " ".join(split) or text
        yield from tts.stream(text=text, speaker=voice, instruct=mood + SPEEDS.get(speed, ""), max_new_tokens=longest(text), cancel_event=cancel)
        return
    pacer = tempo = None
    for part in split:
        if cancel.is_set():
            return
        for piece, rate in tts.stream(text=part, speaker=voice, instruct=mood + IN_PARTS[speed], max_new_tokens=longest(part), cancel_event=cancel):
            pacer, tempo = pacer or Pacer(rate), tempo or Tempo(rate, SPEED_UP)
            if len(piece := tempo.feed(pacer.feed(piece))):
                yield piece, rate
        if pacer and len(end := tempo.feed(pacer.part_done(), last=part is split[-1])):
            yield end, rate


TRIES = 3
LIVELY = {"temperature": 1.1, "top_p": 0.95}  # with this, ten of the owner's own reactions came out with nearly their range of melody (19.9 half tones, the owner has 21.6). The voice's own setting had 18.9
LONGEST = 0.45  # seconds: the longest silence inside a line that is spoken whole. The owner's quick talk has none much longer


def whole(tts, text, voice, mood, speed, cancel):
    """Speaks the text in one go, so its melody runs through to the end. About one line in ten comes out wrong. As talking takes eight times as long
    as making it, every line is checked before anybody hears it, and made again if it is not what was written."""
    import numpy as np

    best, words = None, max(1, len(text.split())) * (1.25 if speed == "slow" else 1)
    for _ in range(TRIES):
        made, rate = [], 24000
        for piece, rate in tts.stream(text=text, speaker=voice, instruct=mood + SPEEDS.get(speed, ""), max_new_tokens=int(min(longest(text), 40 + 12 * words)), cancel_event=cancel, **LIVELY):
            made.append(np.asarray(piece, np.float32))
        if cancel.is_set() or not made:
            break
        sound = np.concatenate(made)
        wrong = fault(sound, rate, words)
        if best is None or wrong < best[0]:
            best = wrong, sound, rate
        if not wrong:
            break
        print(f"made again, {wrong:.1f} wrong: {text[:60]}", file=sys.stderr, flush=True)
    if best is None or cancel.is_set():
        return
    wrong, sound, rate = best
    pacer = Pacer(rate, short=LONGEST)
    sound = np.concatenate([pacer.feed(shortened(sound, rate, words) if wrong else sound), pacer.part_done()])
    if (speed_up := haste(sound, rate, words)) > 1.02 and speed != "slow":
        sound = Tempo(rate, speed_up).feed(sound, last=True)
    if len(sound):
        yield sound, rate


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
            speak = whole if request.get("whole") else paced
            for piece, rate in speak(tts, text, voice, moods[request["mood"]], request.get("speed", "normal"), cancel):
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
