---
name: make-a-voice
description: Use when someone wants a copy of their voice, asks how much to record, wants a trained voice to sound more like them, or wants replies in their own words.
---

# Make a voice

**First ask whose voice it is.** Only go on when it is the person's own, or somebody's who has clearly agreed. Not a celebrity, a streamer they
like, or someone who cannot be asked.

1. `node doctor.mjs`, the parts "The hub", "Speak with a voice" and "Train your own voice". It needs Windows and an NVIDIA card with 12 GB.
2. Build the hub: `powershell -ExecutionPolicy Bypass -File build.ps1`. Then `uv run --script workers/get_models.py train`, 11 GB.
3. They record in the **Collect** tab, you do not. Ten minutes is enough for a first try. `docs/DATA.md` has the amounts and the rules.
4. **Write out** in the Checklist. They correct wrong text.
5. **Train** tab. Ask them to close games first. Then they pick between the voices by ear, before seeing the scores.

## It does not sound right

| Problem | Try |
|---|---|
| A different person | More recordings, same microphone and room. Check the text of the recordings |
| Too fast or slow, pauses in the wrong place | More of the longer answers. `SLOW` and `FAST` in `workers/timing.py` |
| It goes on talking after the line | Recordings with missing last words in their text. See which clips `voice_check.py` left out |
| One mood sounds flat | Five more minutes in that mood |
| Good voice, wrong words | More answers of that kind of message. `brain.py` uses them at once |

Recordings, their text and the trained voice are private. Never upload them, and never delete a recording without asking.
