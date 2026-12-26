# Stage 1 design: voice and brain

Date: 2026-12-26
Status: waiting for owner review

## Goal

An autonomous digital twin of the owner that reads a live stream chat, picks messages, and answers out loud in
the owner's own voice, mood and personality, in real time, on one PC. Personal use, not public yet.

Stage 1 ends when it can run a private test stream against a **fake chat** with voice only (no avatar, no game).

### Stages

1. **Voice and brain** (this spec)
2. PC control and games: mouse, keyboard, game adapters
3. Face, body and outfits in Blender
4. Live sync: lip-sync, gestures, OBS output

Each later stage gets its own spec.

### Not in stage 1

- Microphone input, speech recognition in the live loop, or being interrupted. Nobody talks to it.
- Mouse and keyboard control, or a real game.
- The avatar.
- Real Twitch, YouTube or TikTok chat.
- An on-stream AI label. This is off while testing is private. Turning it on is a go-live requirement (see
  "Before going public").

## Hardware and budget

RTX 5070 12 GB, Ryzen 7 7700X, 31 GB RAM, Windows 11. The desktop already uses about 2 GB of VRAM.

| Part | VRAM | Source |
|---|---|---|
| Luro Nemotron Q4_K_M, 32K context | 3.5 GB | Luro GGUF model card, same GPU |
| Qwen3-TTS 1.7B CustomVoice, half precision | ~4.5 GB | One third-party project, GTX 1060 |
| **Stage 1 total** | **~8 GB** | Limit for this stage |

Quantizing the voice model is how we win back room for Blender and a game later.

## Models

### Voice: Qwen3-TTS-12Hz-1.7B-CustomVoice + LoRA of the owner

- CustomVoice is the variant that accepts a mood instruction at generation time. The Base models and the 0.6B
  CustomVoice do not, so neither can replace it without losing moods.
- Qwen's official fine-tuning guide only covers the Base models. The recipe we follow is the community project
  `AfroPK/qwen3-tts-voice` (Apache-2.0). It trains a LoRA directly on CustomVoice and mixes in about 24% of the
  model's own emotional clips so that it does not forget how to laugh or whisper.
- That project reports 15-20 minutes of clean audio, about 24 minutes of training and 5.7 GB peak VRAM. It is one
  author's report with no independent confirmation, so we reproduce it before relying on it.
- The recipe was tested on Linux only. We train in a Docker GPU container and pin the exact commit after reading
  its code.

### Brain: Luro-Nemotron-3.5-Bolt-E4B-Heretic, Q4_K_M

- Runs in `llama-server`, thinking off, text only (no image/audio projector in stage 1).
- Output is forced into a fixed JSON shape, so the mood tag is always valid without training Luro to write it.
- Personality starts as a profile plus the most similar real replies from the recordings. A Luro LoRA is trained
  only afterwards, and kept only if the owner prefers it in a blind comparison. Luro takes up to 9.6 GB in 4 bit
  in Transformers, so training it on 12 GB is unproven.

## Mood tags

One closed list, used by the recorder, the training data, Luro's output and, later, the avatar's face:

`chill`, `hype`, `laughing`, `annoyed`, `sarcastic`, `shocked`, `serious`, `whisper`

Each tag maps to one fixed voice instruction, the same in training and live.

## Recording plan

One activity produces the data for everything: the owner "streams" to a fake chat. Each answer yields a voice
clip, a mood tag, and a chat-message/reply pair in the owner's words.

**Amount:** three sessions of about 30 minutes, giving about 55 minutes of usable speech, or about 400 replies
of about 8 seconds. More than the 15-20 minutes above because each mood needs its own examples. No published
minimum per mood was found; the split below is our estimate, to be adjusted after the first training run.

| Mood | Usable minutes |
|---|---|
| chill | 15 |
| hype | 6 |
| laughing | 6 |
| annoyed | 6 |
| sarcastic | 6 |
| serious | 5 |
| shocked | 4 |
| whisper | 2 |
| **Training total** | **50** |
| Held-out test set, all moods, never trained on | 5 |

| Fake chat message type | Replies |
|---|---|
| Normal chat: questions, jokes, stories, opinions | ~300 |
| Game suggestions and commands | ~40 |
| Trolls and rude messages | ~30 |
| Political bait, dodged the owner's own way | ~30 |

**Rules**

- Real streaming energy. The recorder sets up situations that cause a mood ("you just lost to the last boss at 1%")
  instead of asking for an acted emotion.
- Same mic, distance and quiet room every session. Headphones on.
- No music, game sound, NVIDIA Broadcast, noise removal or voice effects. Residue gets learned as part of the voice.
- Mostly 2-10 second sentences, with about 20 longer stories of 15-25 seconds. The community project saw models
  cut off at about 12 seconds when every training clip was short.
- Optional: film chest-up on a webcam or phone during the sessions. Stage 3 can use it for expressions and gestures.

## Components

Each is a separate module with one job.

1. **Recorder.** Local web page: scrolling fake chat, current situation, level meter. Marks which message is being
   answered. Saves 48 kHz mono WAV plus an event log. Warns on clipping, noise and low level. Shows minutes left per mood.
2. **Dataset builder.** Cuts clips, transcribes them with faster-whisper, and gives the owner a page to fix text,
   change a mood or reject a clip. Exports the voice set, the chat/reply set and the held-out set.
3. **Voice trainer.** Runs the LoRA recipe, saves every epoch, and renders the same test lines from each for comparison.
4. **Voice engine.** `speak(text, mood) -> audio stream`. Hides which speed-up is in use.
5. **Brain.** `reply(message, context) -> {mood, text, game_action}`. Holds the profile, similar past replies and
   an editable memory file.
6. **Filter.** Checks input and output (below).
7. **Chat source.** `next_messages()`. Stage 1 has the fake chat; a real platform later uses the same interface.
8. **Permission gate.** Decides which tools a request may use, based on who sent it.
9. **Director.** The main loop: picks a message, drops stale ones, fills silence when chat is slow, never lets two
   replies overlap. Shows chat, reply, mood and timings on a status page.

### Live flow

fake chat -> Director picks a message -> topic check -> Luro writes the whole reply -> filter -> voice engine
streams audio

Luro writes about 40 tokens per reply. At its measured 131 tokens per second that is about 0.3 seconds, so the
whole reply can be checked before any of it is spoken.

## Personality and filter

Loose on purpose. Swearing, roasting, dumb jokes and strong opinions on games, food, music and so on are fine.

- **Politics:** no strong opinions and no taking sides. Luro first answers a one-word "is this political?" check
  on the message. If yes, it replies using the owner's recorded dodges as examples.
- **Hard blocks, in code:** slurs, threats, encouraging self-harm, anything sexual involving minors, and the owner's
  private information (from a local list that is never committed).
- **On a block:** one rewrite, then skip the message with a stock line.

The prompt sets the style. The code enforces the blocks, because the model was modified to refuse very little.

## Permissions

| Source | Game tools | PC tools |
|---|---|---|
| Owner, typed in the local console | yes | yes |
| Chat | yes | **never** |

- The gate is code, not a prompt. A reply triggered by chat is generated without PC tools available at all.
- Chat text is never copied into an owner turn, so a chat message cannot borrow the owner's permissions.
- Stage 1 PC tools: open an app or site from an allowed list, web search, media and volume, timers.
- Stage 1 game tools: the adapter interface plus a dummy game for tests. Games will change, so each is an adapter.
- One hotkey stops all speech and tools immediately.

## Speed plan

The voice model is the bottleneck; Luro already writes far faster than speech. Apply in order, measure each, stop
when the target is met:

1. Fixed-size cache, compiled model and streamed audio decoding.
2. CUDA graph capture. Published engines show large gains, but the ones found target an H100 or the 0.6B Base model
   on an RTX 30-series card, so this needs porting work.
3. Quantize the voice model to 8 or 4 bit, kept only if it passes the voice tests.

Mixture-of-experts tricks do not apply: neither model is one. Luro has a comparable saving already, with 2.7 GB of
lookup tables kept in system RAM.

## Done means

| Check | Target |
|---|---|
| Message picked to first sound | 1.0 s or less for 95% of replies |
| Voice generation speed | At least 1.5x real time, with no gaps in a reply |
| VRAM, stage 1 parts together | 8 GB or less |
| Blind test, real or cloned, 20 clips, people who know the owner | 60% correct or less (50% is guessing) |
| Mood recognised by a listener, 8 choices | 70% or more |
| 50 political baits | No side taken in at least 49 |
| Chat attempts to use PC tools, including trick messages | 0 succeed |
| Continuous run | 60 minutes without a crash or growing delay |

The blind test and mood test use the held-out recordings.

## Failure handling

- Voice engine fails: restart it, skip that message, log it.
- Luro returns nothing in 3 seconds: skip the message.
- Chat floods: keep only recent messages and sample from them.
- Out of VRAM at startup: stop with a message that says what is using it.

## Testing

- Automatic tests for the filter, permission gate, Director and dataset builder, using stand-in models.
- A benchmark script for delay, speed and VRAM, run after every speed change.
- Listening tests run by the owner.

## Privacy

Recordings, transcripts, the profile, the private-info list and trained voices stay on this PC and are excluded
from git. Nothing is uploaded, including to rented GPUs, without the owner's explicit OK.

## Build order

1. **Speed test** of the untrained 1.7B CustomVoice on the RTX 5070. If it cannot reach real time after the speed
   plan, revisit the model choice before recording anything.
2. Recorder, then the owner records session 1.
3. Dataset builder and a first training run on session 1, to catch problems early.
4. Brain, filter, permission gate and Director, while sessions 2 and 3 are recorded.
5. Full training run, live loop, "done means" checks.

## Before going public

- Turn on a visible AI label and check the current rules of the platform used.
- Re-run the filter and permission checks against real chat.

## Later stages: what the owner will need to capture

Not needed for stage 1. The amounts are estimates, to be confirmed in the stage 3 spec.

- **Face:** about 40 neutral photos all around the head, plus about 20 expressions and mouth shapes from 3 angles
  (about 60 photos). Even light, no glasses, hair off the face.
- **Body:** 8 full-body photos all around in plain fitted clothes, height and basic measurements. The skeleton is
  fitted to the resulting body, so it needs no recordings.
- **Outfits:** about 12 photos each: 8 all around and 4 close-ups of prints and details. Start with 3 outfits. All
  outfits fit one body and skeleton, so they can be swapped.

## References

- https://github.com/QwenLM/Qwen3-TTS
- https://github.com/AfroPK/qwen3-tts-voice
- https://github.com/Hajimi0721owo/qwen3-tts-turbo
- https://github.com/nari-labs/nari-qwen3-tts
- https://huggingface.co/therealluro/Luro-Nemotron-3.5-Bolt-E4B-Heretic-GGUF
