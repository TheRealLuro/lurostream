# Stage 1 design: hub, voice and brain

Date: 2026-12-26
Status: approved 2026-12-26, revision 4 (OBS microphone, faster voice engine, comment picker, stream delay)

## Goal

An autonomous digital twin of the owner that reads a live stream chat, picks messages, and answers out loud in
the owner's own voice, mood and personality, in real time, on one PC. Personal use, not public yet.

Everything runs from one Windows app, the **hub**, where the owner collects data, trains the models, compares results
and runs the twin.

Stage 1 ends when the hub can run a private test stream against a **fake chat** with voice only (no avatar, no game).

### Stages

1. **Hub, voice and brain** (this spec)
2. PC control and games: mouse, keyboard, first game
3. Face, body and outfits, shown live in the hub
4. Live sync: lip-sync, gestures, OBS output

Each later stage gets its own spec.

### Not in stage 1

- Microphone input, speech recognition in the live loop, or being interrupted. Nobody talks to it.
- Mouse and keyboard control, or a real game.
- The avatar.
- Real TikTok, Twitch or YouTube chat.
- An on-stream AI label. This is off while testing is private. Turning it on is a go-live requirement (see
  "Before going public").

## Hardware and budget

RTX 5070 12 GB, Ryzen 7 7700X, 31 GB RAM, Windows 11. The desktop already uses about 2 GB of VRAM.

| Part | VRAM | Source |
|---|---|---|
| Luro Nemotron Q4_K_M, 8K context | 3.3 GB | Measured alone on this PC, 2026-12-26 |
| Qwen3-TTS 1.7B CustomVoice, 8 bit (Q8_0) | 3.4 GB | Measured alone on this PC, 2026-12-26 |
| **Stage 1 total** | **6.9 GB** | Measured together, down from 8.1 GB |

That leaves about 3.6 GB for the avatar and a game. The hub never trains and runs live at the same time.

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
- NVFP4 was tested and is not worth switching to for Luro: it reads about 11% faster, but writes at the same speed (141 against
  140 tokens per second) and uses the same memory. Luro's model card also measures it drifting three times further from
  the original than Q4_K_M. The file stays available as an option.
- **Cloud brain (Claude or Gemini): possible, not decided.** `reply(event, context)` is the only thing the rest of the
  app sees, so a cloud model can sit behind it with Luro as the fallback when the internet or the service fails. It
  frees about 3.3 GB. It costs money per reply, starts later, may refuse some material, cannot be fine-tuned on the
  owner's replies through the normal Claude or Gemini API, and sends chat plus the profile off this PC, so it needs the
  owner's explicit OK. The voice always stays local.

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
| Normal chat: questions, jokes, stories, opinions | ~240 |
| Gifts, follows, likes and shares: thanks and reactions | ~40 |
| Game moments ("a kraken just smashed the ice", "you got jailed") | ~40 |
| Game suggestions | ~20 |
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

### The hub

One Rust program, `lurostream.exe`, built with egui, a light interface library.

| Tab | What it does | Stage |
|---|---|---|
| **Collect** | Fake live chat, current situation, level meter. Records mono WAV at the mic's own rate (96 kHz on the HyperX Cloud III) and marks which message is being answered. Warns on clipping, noise and low level. Shows minutes left per mood. | 1 |
| **Data** | Groups for outfits, reactions, moods, face and body. Each holds any number of lines, photos and videos, with counts against targets. Play, fix text, regroup, reject. | 1 |
| **Train** | Start, stop and resume training. Progress, loss chart, VRAM use, saved versions. | 1 |
| **Compare** | Same lines from several versions side by side, plus the blind tests. | 1 |
| **Live** | Chat, reply, mood, timings, owner console, stop button. | 1 |
| **Games** | Game setup and controls. | 2 |
| **Avatar** | Model, skeleton, expressions and outfits. | 3 |

- The interface is Rust; the models are not. Voice training and speech run in Python, and Luro runs in `llama-server`,
  because that is where working code for these models exists. The hub starts, watches and stops them as separate
  processes, so a crash in one does not take down the app.
- The avatar gets its own window, a separate Bevy program that the hub opens and controls. OBS can capture that window
  alone, the hub stays light, and the 3D engine only uses the GPU while the avatar is on.

### Data storage

Plain files under `E:\lurostream\data`. Every line, photo and video has a small JSON file beside it with its groups,
text and status, and the hub loads these at startup. There is no database to break or fall out of step. An item can be
in several groups but is stored once. Rejected items are marked, not deleted. Each trained version records exactly which
clips it used.

### Modules behind the tabs

Each has one job and can be tested alone.

1. **Session recorder.** Captures audio and events.
2. **Dataset builder.** Cuts clips, transcribes with faster-whisper, exports the voice set, the chat/reply set and the
   held-out set.
3. **Voice trainer.** Runs the LoRA recipe, saves every epoch, renders the same test lines from each.
4. **Voice engine.** `speak(text, mood) -> audio stream`. Hides which speed-up is in use.
5. **Brain.** `reply(event, context) -> {mood, text}`. Holds the profile, similar past replies and an editable memory
   file.
6. **Filter.** Checks input and output (below).
7. **Event source.** `next_events()`: comments, gifts, follows, likes, shares and game moments. Stage 1 has a fake
   source modelled on TikTok LIVE; a real one later uses the same interface.
8. **Permission gate.** Decides which tools a request may use, based on who sent it.
9. **Director.** The main loop: thanks gifts and follows, asks the picker for the next comment, drops stale ones, fills
   silence when chat is slow, never lets two replies overlap.
10. **Comment picker.** `workers/picker.py`, below.
11. **Microphone for OBS.** Plays the voice into VB-CABLE, a free virtual audio cable. OBS then lists it as the microphone
    **CABLE Output**. The owner installs the driver, because it needs administrator rights. The virtual microphones
    already on this PC (Steam, HyperX) could not be opened for this.

### Live flow

fake events -> picker chooses one -> topic check -> Luro writes the whole reply -> filter -> voice engine -> OBS microphone

Luro writes a whole reply in about 0.3 seconds, so all of it is checked before any of it is spoken.

### Using the stream delay

Viewers see and hear everything some seconds late, so a second or two of extra thinking cannot be noticed. Live, the
twin spends it on:

- collecting comments a little longer before choosing;
- writing three replies at once (0.38 s, against 0.31 s for one) and keeping the best;
- checking the full reply;
- leaving time for the stop button to act.

The delay also hides the cause of a reaction: viewers answer what they heard several seconds ago. The picker therefore
judges each answer after the delay, and measures that delay from the chat itself.

### Comment picker

Based on the approach of the owner's topic model in Posty: Thompson sampling over a small Bayesian model, with every
choice and its odds logged.

- **Starts from a published rule.** Lai and Sato (SIGDIAL 2024) rank comments by emotion, relevance and uniqueness and
  combine the ranks. On AI-hosted streams that matched people's choice 63% of the time.
- **Learns from the owner's stream.** After each answer it counts how many different people react compared with the minute
  before, plus gifts. Earnings weigh 40% by default.
- **Limits.** Gifts and follows are always thanked, never ranked. Who has paid is not used to choose. One person cannot
  get more than 2 of any 8 answers. Trolls and political bait get at most 1 in 10.
- **No pretrained network yet.** On 57,000 public Twitch comments from streamers held out of training, comment text
  predicted a chat speed-up no better than chance (50%).
- **The fake chat cannot teach it.** Only real viewers can. Simulated audiences show that the learning works, not that it
  earns more.

## Personality and filter

Loose on purpose. Swearing, roasting, dumb jokes and strong opinions on games, food, music and so on are fine.

- **Politics:** no strong opinions and no taking sides. Luro first answers a one-word "is this political?" check
  on the message. If yes, it replies using the owner's recorded dodges as examples.
- **Hard blocks, in code:** slurs, threats, encouraging self-harm, anything sexual involving minors, and the owner's
  private information (from a local list that is never committed).
- **On a block:** one rewrite, then skip the message with a stock line.

The prompt sets the style. The code enforces the blocks, because the model was modified to refuse very little.

## Permissions

| Source | PC tools | Effect on the game |
|---|---|---|
| Owner, typed in the hub | yes | full |
| Chat and gifts | **never** | Can suggest moves. Gift effects are applied by the game's own integration, not by the twin. |

- The gate is code, not a prompt. A reply triggered by chat is generated without PC tools available at all.
- Chat text is never copied into an owner turn, so a chat message cannot borrow the owner's permissions.
- Stage 1 PC tools: open an app or site from an allowed list, web search, media and volume, timers.
- One hotkey stops all speech and tools immediately.

## Speed plan

The voice model is the bottleneck; Luro already writes far faster than speech.

**Result, 2026-12-26:** steps 1 and 2 are done by `faster-qwen3-tts` 0.5.4 (MIT), which runs on Windows without porting.
Untrained model, RTX 5070, nothing else on the card, 8 lines in 8 moods, `workers/voice_speed.py`:

| Engine | First sound, median / worst | Speed | Gaps | VRAM |
|---|---|---|---|---|
| Standard `qwen-tts` 0.1.1 | not streamed | 0.50x | - | 4.2 GB |
| `faster-qwen3-tts`, 4-frame pieces | 0.18 / 0.20 s | 2.60x | none | 4.4 GB |
| `faster-qwen3-tts`, 8-frame pieces | 0.27 / 0.32 s | 2.82x | none | 4.4 GB |

**Whole chain, same day:** chat message to Luro (llama.cpp b13725, Q4_K_M, 32K context) to voice, both on the card,
10 replies, short system prompt, no filter yet: first sentence written in 0.11 s, first sound 0.38 s median and 0.43 s
worst, no gaps inside a reply. With both loaded the card held 9.6 of 11.9 GB, desktop included, so about 2.3 GB is left
for the avatar and a game. A shorter Luro context and a quantized voice model are the next savings to measure.

**Faster engine, same day:** `qwentts.cpp` (through `realtimetts-qwen-native` 0.2.3) replaces the engines above.

| Voice model | First sound | Speed | VRAM | Words wrong of 99 |
|---|---|---|---|---|
| `faster-qwen3-tts`, 4-frame pieces | 0.18 s | 2.60x | 4.4 GB | 2 |
| **`qwentts.cpp`, Q8_0 (chosen)** | 0.02 s | 8.09x | 3.4 GB | 4, mostly added laughs |
| `qwentts.cpp`, Q4_K_M | 0.02 s | 11.21x | 2.6 GB | 7, with added coughs and noises |

Whole chain with Luro at 8K context, 10 messages, whole reply written before speaking, no filter yet: first sound 0.33 s
median, 1.03 s worst (one slow reply from Luro, cause not known), no gaps, 6.9 GB for both models. A trained LoRA has to
be merged and converted to GGUF to run in this engine; that step is not proven yet.

First sound in the tables is the voice model alone. Whisper heard the right words in every line. The first line after starting
takes about 15 s, so the Live tab must warm up before it says it is ready.

The original order was: apply each, measure, stop when the target is met.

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

- Automatic tests for the filter, permission gate, Director, dataset builder and data loading, using stand-in models.
- A benchmark script for delay, speed and VRAM, run after every speed change.
- Listening tests run by the owner.

## Privacy

Recordings, transcripts, the profile, the private-info list and trained voices stay on this PC and are excluded
from git. Nothing is uploaded, including to rented GPUs, without the owner's explicit OK.

## Build order

Stage 1 is built as three parts, each with its own plan and each usable alone.

**Part A: prove it, then collect**
1. The hub with Collect and Data.
2. Speed test of the untrained 1.7B CustomVoice on the RTX 5070. If it cannot reach real time after the speed plan,
   revisit the model choice.
3. The owner records session 1.

**Part B: train**
4. Train and Compare tabs. First training run on session 1, to catch problems early.
5. Sessions 2 and 3, then the full run.

**Part C: go live, privately**
6. Brain, filter, permission gate, Director and the Live tab, then the "done means" checks.

## Before going public

- Turn on a visible AI label and check the current platform rules. HypeMyStream currently supports TikTok only, and
  secondary sources say TikTok expects a label on realistic AI content.
- Re-run the filter and permission checks against real chat.
- Get HypeMyStream's answer on AI play (stage 2).

## Stage 2 notes: HypeMyStream games

Read from hypemystream.com on 2026-12-26.

- HMS originals such as Ice Breaker run inside the HMS Windows app and need Pro (GBP 9.99 for the first month, then
  GBP 19.99 a month). Ice Breaker lists 44 events that viewers trigger with TikTok gifts, follows, shares and likes,
  not with chat text. Kick, Twitch and YouTube are listed as coming soon.
- **Blocker:** section 7 of the terms forbids using the service through "scripts, bots, automated tools", and section 11
  gives automated tools as an example of what can get an account closed at once without a refund. An AI pressing keys inside the HMS app
  plausibly counts. The owner asks HypeMyStream for written permission before the twin plays an HMS original.
- No tampering with, scraping or driving the HMS app without that permission.
- While waiting: supported third-party games that the owner owns, in single-player or own sessions. The twin controls
  the game, and the owner sets up HMS by hand. Each game's own rules still apply.
- HMS advertises webhooks that respond to live activity. If they can reach this PC, the twin can use them to know which
  gift caused what. Unverified.
- Luro is too slow to steer. Simple games like Ice Breaker need a small, fast controller, with Luro doing the talking.

## Stage 3 notes: 3D tools

| Job | Tool | Why |
|---|---|---|
| Show the twin live | Bevy, in its own window opened by the hub | Supports skeletons, face shapes and transparent windows. No Blender running. |
| Fit the skeleton, clothes and hair movement | BoneDry (MIT) | Small Rust tool made for AI agents. Imports GLB, binds skin, exports lip-sync face shapes. To be tested on a realistic human. |
| Props, stage and hard accessories | Sculta, formerly Forma (GPL-3.0) | Small and good for AI agents. Run as a separate program. |
| Build the head and body from photos | Decided in stage 3 | Sculta is for solid shapes. It drops skeletons, skin weights, face shapes and animation, and leaves organic sculpting to other tools. |

Blender stays installed as a one-time editing fallback and is never part of the live loop.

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
- https://github.com/bevyengine/bevy
- https://github.com/wrong-nebula/sculta
- https://github.com/wrong-nebula/bonedry
- https://hypemystream.com/games/hms-ice-breaker-remote/
- https://hypemystream.com/terms/
