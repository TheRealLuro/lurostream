---
name: set-up
description: Use when someone has just cloned this repository, asks how to start, or something is missing or does not start (models, uv, Rust, ffmpeg, games).
---

# Set up

1. Run `node doctor.mjs`. If Node itself is missing, that comes first: https://nodejs.org, version 22 or newer.
2. Ask which part they want: **a game player**, **their voice**, or **both**. Install only what that part needs, and say how big it is first.
3. Get what `doctor.mjs` lists as MISSING for that part, one at a time, with the command it shows. Run it again afterwards.

| They want | Smallest thing that proves it works |
|---|---|
| A game player | `node games/check.mjs starter`, `uv run --script games/train.py starter --minutes 1.5`, `node games/try.mjs starter` |
| A voice | `uv run --script workers/get_models.py speak`, open the hub, **Live**, start a stock voice and type a line |

Ask before installing programs or downloading models: the voice models are 11 GB and the language models are 11 GB (Qwen alone is enough: 5.6 GB).

If something does not start, first check for other heavy programs. Too little graphics memory often looks like an unrelated error.
No NVIDIA card: the games part works, only slower. The voice part does not.
