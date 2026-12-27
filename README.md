# lurostream

A real-time digital twin that runs on one PC: your voice, your personality, and later your face and games.
Everything is done from the hub, `lurostream.exe`.

## Using the hub

- **Checklist:** what to collect next, with counts that update as you add things.
- **Collect:** start a session and answer the fake chat out loud. Comments come three at a time: press `Q`, `W` or `E`
  for the one you would answer live, and `Space` when you are done talking. `Space` also starts the others. `R` redoes it,
  `N` skips, `S` changes the situation, `1` to `8` pick the mood.
- **Data:** every outfit, reaction, mood, face and body set is a group with its own lines, photos and videos. Drop files
  on an open group to add them.
- **Live:** start the voice, type a line, pick a mood and it speaks. `Esc` stops it. To use the voice as a microphone in OBS,
  follow the steps shown there once, then add an Audio Input Capture and pick **CABLE Output**.

Everything you collect is in `data/`. It stays on this PC and is never put in git. Back that folder up.
The chat messages are in `data/chat.txt` once you have started a session or pressed Edit chat messages.

## Training your voice

Not in the hub yet. Turn the voice off in the Live tab first, because training needs about 7 GB of graphics memory.

1. Press **Write out** in the hub and correct wrong words. The first try used a separate `text.json` with the same words.
2. `uv run --script workers/voice_clips.py data <text.json> data/voices/<try>` cuts the clips.
3. `uv run --script workers/voice_train.py data/voices/<try> 12 6` trains 12 rounds and saves every 6.
4. `uv run --script workers/voice_pack.py data/voices/<try>/runs/ep12.safetensors "data/voices/<name>.gguf"` makes the
   voice. It then shows up in the Live tab.
5. `uv run --script workers/voice_try.py data/voices/<try> "<name>=data/voices/<name>.gguf:me"` scores it.

Training mixes in clips of the model's own speakers from `models/voice-anchors`, so that it keeps its moods.

## Building

`.\build.ps1` builds the exe. `.\build.ps1 -Test` runs the tests first.
Needs Rust (in `E:\rust`), the Visual Studio C++ tools, `ffmpeg` and `uv`.

## Documents

- Design: `docs/superpowers/specs/2026-12-26-voice-and-brain-design.md`
- Build plan: `docs/superpowers/plans/2026-12-26-part-a-hub.md`
