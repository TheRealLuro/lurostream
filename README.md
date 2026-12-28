# lurostream

A real-time digital twin that runs on one PC: your voice, your personality, and later your face and games.
Everything is done from the hub, `lurostream.exe`.

## Using the hub

- **Checklist:** what to collect next, with counts that update as you add things.
- **Collect:** two ways to record.
  - **Just talk:** a friend asks you something, listens to the answer and follows up on it. It hears when you start and stop, so
    there is nothing to press. `N` changes the topic, `R` takes an answer back, `1` to `7` correct how you said it. Sayings you use a lot
    show up on the left, and Luro uses them from its next start (`workers/friend.py`, `workers/lingo.py`; kept in `data/lingo.json`).
    It needs about 6 GB of free graphics memory. Without it, the friend only has set questions.
  - **Live chat:** answer the fake chat out loud. Comments come three at a time: press `Q`, `W` or `E`
  for the one you would answer live, and `Space` when you are done talking. `Space` also starts the others. `R` redoes it,
  `N` skips, `S` changes the situation, `1` to `7` pick the mood. With **Film me while I answer** ticked, the webcam records too:
  choose the outfit you are wearing, press **Show camera** and sit inside the bright frame. The Checklist counts the filmed minutes for each outfit.
- **Data:** every outfit, reaction, mood, face and body set is a group with its own lines, photos and videos. Drop files
  on an open group to add them.
- **Train:** make a new version of your voice and compare it with the one before.
- **Live:** start the voice, type a line, pick a mood and it speaks. Write `...` where it should pause. **React like me** starts Luro,
  which answers a chat message, gift or game moment the way you would. `Esc` stops the voice. To use the voice as a microphone in OBS,
  follow the steps shown there once, then add an Audio Input Capture and pick **CABLE Output**.

Everything you collect is in `data/`. It stays on this PC and is never put in git. Back that folder up.
The chat messages are in `data/chat.txt` once you have started a session or pressed Edit chat messages.

## Training your voice

Open **Train**, press **Write out** if answers have no text yet, and then **Train My voice N**. It needs about 9 GB of graphics
memory, so close games first. When it is done, listen to both voices for each line and pick the one that is more like you.
The names stay hidden until you press **Show the result**, where you can choose which voice the Live tab uses.

The button runs `workers/voice_make.py`, which calls these in order. Each also works alone:

| Step | What it does |
|---|---|
| `voice_clips.py` | Cuts the answers that have text into clips. Moods that are no longer used are left out. |
| `voice_check.py` | Listens to each clip and leaves out those whose text does not match the sound. |
| `voice_train.py` | Trains on this PC. Mixes in the model's own speakers from `models/voice-anchors`, so that it keeps its moods. |
| `voice_pack.py` | Turns the result into one file for the live voice, `data/voices/<name>.gguf`. |
| `voice_try.py` | Speaks the test lines with each voice. |
| `voice_score.py` | Scores each voice from 0 (somebody else) to 1 (you) against your own recordings, also line by line. |

Everything about one voice is in `data/voices/made/<name>`.

`timing.py` finds your pauses and speed for the training text, and `pacing.py` puts exact pauses into the live voice.

## Talking to your twin

Open **Twin** and press **Wake it up**. Press **Talk**, say something and press **Done talking**, or type and press Enter. What you say
is written out on this PC, and the recording is deleted right after. **Answer fake chat** lets it run by itself.

**Real me** is your own video, saying what your voice says. Grey is filmed; black and tan are one photo each, so they move less. To make
them as good as grey, film yourself talking in them for one or two minutes, chest up, hands off your face, with nobody else in the picture.
**Collect** films you while you answer the chat and saves it in `data/sessions`. To use it, make the clip as `rebuild.sh` in `workers/face`
describes, and run that script.

For OBS, tick **Separate window for OBS**, then capture that window. The **3D model** also has a **Green screen**.

More video of you talking makes the lips better in every outfit. Add the clips the same way and run the script again.

The 3D body is in `data/avatar/live`. `workers/avatar/rebuild.sh` makes it again from `data/avatar/build`.
To check it without the hub: `cargo run --release --example twin_shot -- ../data <output folder> stills`.

## Sounding like you in words

`brain.py` runs Luro and shows it your own answers from similar situations, listed by `corpus.py`. `wording_score.py` scores the
result from 0 (plain Luro) to 1 (you).

## Building

`.\build.ps1` builds the exe. `.\build.ps1 -Test` runs the tests first.
Needs Rust (in `E:\rust`), the Visual Studio C++ tools, `ffmpeg` and `uv`.

## Games

`games/` has Hype My Stream's three local web games as numbers, a crowd of pretend viewers who donate every event, and a trainer for
players that move like a person. Start with `games/README.md`.

## Documents

- **Picking this project up:** `HANDOFF.md`

- Design: `docs/superpowers/specs/2026-12-26-voice-and-brain-design.md`
- Build plan: `docs/superpowers/plans/2026-12-26-part-a-hub.md`
