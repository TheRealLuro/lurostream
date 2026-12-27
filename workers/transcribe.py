# /// script
# requires-python = ">=3.11,<3.14"
# # av 18 dropped an option that faster-whisper 1.2 still uses.
# dependencies = ["faster-whisper==1.2.1", "av<18"]
# ///
"""Writes out what was said in each clip.

Reads one JSON request per line: {"id": "...", "path": "..."}
Writes one JSON answer per line: {"id": "...", "text": "..."} or {"id": "...", "error": "..."}
The first line written is {"ready": true}. Runs on the processor, so the graphics card stays free.
"""
import json
import sys

from spoken import spoken

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")


def send(message):
    print(json.dumps(message, ensure_ascii=False), flush=True)


def main():
    from faster_whisper import WhisperModel

    # The hub asks for a smaller one when somebody is waiting for the answer.
    name = sys.argv[1] if len(sys.argv) > 1 else "large-v3-turbo"
    try:
        model = WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        model = WhisperModel(name, device="cpu", compute_type="int8")
    send({"ready": True})
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        try:
            # Keeps the fillers a streamer really says, which Whisper likes to tidy away.
            segments, _ = model.transcribe(
                request["path"], language="en", beam_size=5, condition_on_previous_text=False,
                initial_prompt="Um, uh, yo, like, bro, I mean... haha, no way!",
            )
            send({"id": request["id"], "text": spoken(" ".join(s.text.strip() for s in segments))})
        except Exception as e:
            send({"id": request["id"], "error": str(e)})


if __name__ == "__main__":
    main()
