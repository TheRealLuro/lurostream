# Stage 1 design: hub, voice and brain

Date: 2026-12-26
Status: approved 2026-12-26, revision 6 (dramatic game reactions, opinions, picks, what Luro controls)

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

The live picture of the owner adds 1.8 GB. With it and the desktop, 9.9 GB of the card's 12 GB is in use (2026-12-27), which leaves
about 2 GB for a game. The hub never trains and runs live at the same time.

## Models

### Voice: Qwen3-TTS-12Hz-1.7B-CustomVoice + LoRA of the owner

- CustomVoice is the variant that accepts a mood instruction at generation time. The Base models and the 0.6B
  CustomVoice do not, so neither can replace it without losing moods.
- Qwen's official fine-tuning guide only covers the Base models. The recipe we follow is the community project
  `AfroPK/qwen3-tts-voice` (Apache-2.0). It trains a LoRA directly on CustomVoice and mixes in about 24% of the
  model's own emotional clips so that it does not forget how to laugh.
- That project reports 15-20 minutes of clean audio, about 24 minutes of training and 5.7 GB peak VRAM. It is one
  author's report with no independent confirmation, so we reproduce it before relying on it.
- The recipe was tested on Linux only. We train in a Docker GPU container and pin the exact commit after reading
  its code.

### Brain: Luro-Nemotron-3.5-Bolt-E4B-Heretic, Q4_K_M

- Runs in `llama-server`, thinking off, text only (no image/audio projector in stage 1).
- Output is forced into a fixed JSON shape, so the mood tag is always valid without training Luro to write it.
- Personality comes from the owner's own answers (`corpus.py`, 136 of 138; two unsafe jokes are left out). `brain.py` gives Luro 40
  fixed answers plus the 8 given in the most similar situations, and retries a reply that copies more than 8 words in a row.
  `wording_score.py` scores the wording on 48 situations Luro has not seen: 0 is plain Luro, 1 is the owner. It reached 0.77
  (words 0.42, phrases 0.72, flow 0.93, opening 1.00), measured before the last fix against copying. A whole reply took 0.8 to 1.1 s,
  and 3.5 s in the one case that was retried. A Luro LoRA is trained
  only afterwards, and kept only if the owner prefers it in a blind comparison. Luro takes up to 9.6 GB in 4 bit
  in Transformers, so training it on 12 GB is unproven.
- NVFP4 was tested and is not worth switching to for Luro: it reads about 11% faster, but writes at the same speed (141 against
  140 tokens per second) and uses the same memory. Luro's model card also measures it drifting three times further from
  the original than Q4_K_M. The file stays available as an option.
- **Local only.** The owner chose Luro over Claude or Gemini on 2026-12-26, because it is faster. No chat or profile
  leaves this PC.

## Mood tags

One closed list, used by the recorder, the training data, Luro's output and, later, the avatar's face:

`chill`, `hype`, `laughing`, `annoyed`, `sarcastic`, `shocked`, `serious`

Each tag maps to one fixed voice instruction, the same in training and live.

## Recording plan

One activity produces the data for everything: the owner "streams" to a fake chat. Each answer yields a voice
clip, a mood tag, and a chat-message/reply pair in the owner's words.

**Amount:** three sessions of about 30 minutes, giving about 55 minutes of usable speech, or about 400 replies
of about 8 seconds. More than the 15-20 minutes above because each mood needs its own examples. No published
minimum per mood was found; the split below is our estimate, to be adjusted after the first training run.

| Mood | Usable minutes |
|---|---|
| chill | 16 |
| hype | 7 |
| laughing | 7 |
| annoyed | 7 |
| sarcastic | 7 |
| serious | 5 |
| shocked | 6 |
| **Total** | **55** |

One line in 11 of each mood, about 5 minutes in all, is held out for testing and never trained on. The first session aims
for a third of every mood, about 18 minutes, so that a first voice can be trained before the other two.

| Fake chat message type | Replies |
|---|---|
| Normal chat: questions, jokes, stories | ~120 |
| Opinions: games, food, films, the internet. No politics | ~80 |
| Gifts, follows, likes and shares: thanks and reactions | ~40 |
| Bad game moments ("mia.plays put you in jail for 60 seconds"), answered shocked or annoyed | ~40 |
| Good game moments ("You won with one second left"), answered hyped or laughing | ~40 |
| Game suggestions | ~20 |
| Trolls and rude messages | ~30 |
| Political bait, dodged the owner's own way | ~30 |

**Picking.** Comments arrive three at a time and the owner answers the one they would pick live (`Q`, `W` or `E`). The
two passed over are saved with the answer. Gifts, game moments, trolls and political bait come alone.

**How much is enough.** No controlled test of data amounts for this voice model was found. Community guides mostly advise
10-30 minutes, the recipe we follow used 15-20, and ElevenLabs asks for at least 30 minutes and prefers 2-3 hours for its
own model. 55 minutes is above the advice for this model. The blind test decides whether more is needed, not the clock.

**Rules**

- Real streaming energy. The recorder sets up situations that cause a mood ("you just lost to the last boss at 1%")
  instead of asking for an acted emotion.
- Same mic, distance and quiet room every session. Headphones on.
- No music, game sound, NVIDIA Broadcast, noise removal or voice effects. Residue gets learned as part of the voice.
- Mostly 2-10 second sentences, with about 20 longer stories of 15-25 seconds. The community project saw models
  cut off at about 12 seconds when every training clip was short.
- Film chest-up on the webcam during the sessions. Collect does this (see "Filming in Collect"), and the live picture learns the mouth from it.

## Components

### The hub

One Rust program, `lurostream.exe`, built with egui, a light interface library.

| Tab | What it does | Stage |
|---|---|---|
| **Checklist** | Opens first. What to collect, in order, with ticks and counts worked out from the saved files, and one next step. | 1 |
| **Collect** | Fake live chat, current situation, level meter. Records mono WAV at the mic's own rate (96 kHz on the HyperX Cloud III) and marks which message is being answered. Warns on clipping, noise and low level. Shows time against the goal per mood. | 1 |
| **Data** | Browsing only. Groups for outfits, reactions, moods, face and body. Each holds any number of lines, photos and videos, with counts. Play, fix text, regroup, reject. | 1 |
| **Train** | One button makes the next voice from every answer that has text: progress, time left, stop. Below it the new voice and the one before say the same lines in a hidden order, the owner picks the closer one for each, and then chooses which voice Live uses. | 1 |
| **Live** | Chat, reply, mood, timings, owner console, stop button. | 1 |
| **Games** | Game setup and controls. | 2 |
| **Twin** | The owner, live: **Real me** is their own video saying what the voice says, **3D model** is the body. Talk to it by microphone or keyboard, and it answers in the owner's voice with lips and mood. Outfits, moods and a separate window for OBS; the 3D model also has gestures, a grey model and a green screen. | 3 |

- Tabs that are not built yet are not shown.
- The interface is Rust; the models are not. Voice training and speech run in Python, and Luro runs in `llama-server`,
  because that is where working code for these models exists. The hub starts, watches and stops them as separate
  processes, so a crash in one does not take down the app.
- The avatar is drawn by the hub itself with plain OpenGL (`avatar.rs`, `stage.rs`), not Bevy. A 1080p frame takes 0.6 ms on the
  RTX 5070 and nothing new had to be installed. It can also have its own window, which OBS captures alone.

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

### Learning which comments to pick

The owner's picks from the recordings (at least 200 choices of one out of three) train a small model on the text of the
comments. A tenth of the picks is kept aside, and the model replaces the published rule as the starting point only if it
predicts those better. Real viewers then keep adjusting it.

### Opinions

A LoRA teaches style, but does not reliably keep facts straight. So opinions are also written into the profile as a list
the owner can edit ("pineapple on pizza: yes"), drawn from the Opinions answers. Luro gets the ones that fit the comment.

## What Luro controls

Luro decides what to do; small fast programs do it. A 30 fps avatar needs a new pose every 33 ms and Luro needs about
310 ms for a reply, so it cannot steer every frame.

| Part | Luro decides | Done by |
|---|---|---|
| Speech | The words | Voice model |
| Face | The mood tag | Expression for that mood, lip-sync from the sound, blinking |
| Motion | One gesture from a fixed list (wave, shrug, facepalm, point, lean in, and so on) | Skeleton animation, plus breathing and idle movement |
| Reactions | Mood and strength, 1 to 3 | Voice, face and motion together |
| Game | The next goal or move | Game controller: keyboard, mouse or the game's own interface |

Reply format: `{mood, strength, gesture, text}`. The game loop uses its own requests, so the twin keeps playing while it talks.

### Game moments come first

- Viewers change the game, so a game moment goes ahead of all waiting comments.
- Bad moments get a dramatic reaction (shocked or annoyed), good ones a wild one (hype or laughing). If a viewer caused
  it, the twin says their name.
- Face and gesture change at once, before the first word.
- Strength follows the stakes: losing a whole run is 3, a small slowdown is 1. Repeats of the same event within a short time
  go down in strength, so that big reactions stay special.
- Good or bad is decided in code from the game's own events where it has them. Other games need screenshots, which
  Luro can read, but the time and memory that takes are not measured yet.

## The owner's stream plan, compared

The owner's plan of 2026-12-26 matches this design in its two separate loops, comment picker, mood-driven avatar, OBS as
the mixer, facecam-size rendering (512 to 720 pixels) and a fixed delay that keeps sound and picture together.
Differences:

| Owner's plan | This design | Why |
|---|---|---|
| Qwen3-TTS Base, 3-second clone | 1.7B CustomVoice, trained | Base takes no mood instruction, which dramatic reactions need. CustomVoice already runs at 8x real time here. |
| Live face replacement on top of the 3D avatar | The owner's own video with only the lower face redrawn | The painted 3D head did not look like the owner (2026-12-26). Their real video does, and it needs less memory than a face swap over a 3D render. |
| Game control first, then voice | Voice first | The recordings need the owner's time, and the owner put the games last. |

## Personality and filter

Loose on purpose. Swearing, roasting, dumb jokes and strong opinions on games, food, music and so on are fine.

- **Politics:** no strong opinions and no taking sides. A message counts as political if it is closer to the political messages in
  the fake chat than to the others. Luro then sees only the owner's recorded dodges as examples. It caught 26 of 30 political
  messages from the chat list and 10 of 10 new ones, with 5 false alarms in 365.
- **Hard blocks, in code:** slurs, threats, encouraging self-harm, anything sexual involving minors, and the owner's
  private information (from a local list that is never committed).
- **On a block:** one rewrite, then skip the message with a stock line.
- **Built so far:** threats, finding out where someone lives, and self-harm. Slurs, minors and private information are still to do.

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
median, 1.03 s worst (one slow reply from Luro, cause not known), no gaps, 6.9 GB for both models.

**First trained voice, same day:** the owner's first 64 answers (57 used, about 9 minutes, no whisper). `voice_clips.py`
cuts the clips, `voice_train.py` trains, `voice_pack.py` merges the result into the stock Q8_0 file, `voice_try.py` scores
it. Training runs on this card in about 35 s a round at 7.1 GB. The packed voice starts as fast as the stock one.

| Voice | Like the owner | Words wrong of about 210, two takes | Pitch |
|---|---|---|---|
| Owner's own unused recordings | 0.976 | - | 129 Hz |
| Stock | 0.870 | 1.0% (one take) | 186 Hz |
| Round 6 | 0.952, 0.950 | 5.3%, 3.4% | 130, 145 Hz |
| Round 12 | 0.960, 0.952 | 2.9%, 4.3% | 136, 125 Hz |
| Round 18 | 0.960 (one take) | 15.5%, talks nonsense after some lines | 130 Hz |

- "Like the owner" is a speaker recognition model that had no part in training. It also hears the microphone and the room,
  so it is a guide, and the owner's ear decides.
- The loss on the 3 unused answers is lowest around rounds 5 to 8 and rises after that. More recordings should move that
  point later. Until then train 12 rounds at most, saving every 2 to 6.
- **The owner's verdict:** round 12 ("My voice 1B") sounds most like them, but the pacing and wording are a little off.
- **Pacing, measured:** on the 3 unused answers the owner says 4.04 syllables a second and 1B 3.46 (4 takes). On new lines
  1B says 2.68, where the owner averages 3.43. Adding "Talking fast." to the mood gives 3.78 and 3.31 with the same
  likeness (0.954, 0.956) and the same share of wrong words (4.3%, 4.8%). The Live tab offers it as "Talk faster", off by
  default, because the trial on 92 clips below needs it much less.
- **Wording:** a literal speech model agrees with about 97% of the written words. The next training uses the text in the
  hub, which keeps more of the owner's repeats and slang. Phrases of their own come from Luro, once it learns from the answers.
- The owner does not whisper, so that mood is gone. The 6 answers whispered before that count for wording, not for the voice.
- `voice.py` limits how long a line may take, so an overtrained voice cannot ramble.

**Trial on 92 clips, 16.9 minutes, same day, not installed:** the loss on the 6 unused answers stayed level from round 7 to 12,
but the voices were no better than 1B. Two takes each, scored before the spelling rules below, so "outta" heard as "out of"
counts as wrong for all of them.

| Voice | Like the owner | Words wrong | Syllables a second | Lines over 1.6x and 2.5x their usual length |
|---|---|---|---|---|
| Owner's own unused recordings | 0.977 | - | 3.52 | - |
| 1B, "Talking fast." | 0.960 | 7.2% | 3.70 | 2.3%, 0% |
| Round 8 | 0.958 | 9.7% | 3.83 | 9.1%, 8.0% |
| Round 8, "Talking fast." | 0.957 | 11.0% | 3.87 | 5.7%, 2.3% |
| Round 12 | 0.951 | 10.7% | 3.31 | 6.8%, 1.1% |
| Round 12, "Talking fast." | 0.955 | 9.4% | 3.94 | 9.1%, 2.3% |

- The last column is from 88 short lines a voice. A line that is far too long goes on with nonsense after its text ends.
- So the owner asked to normalise the text and train again. What changed for that training:
  - **Spelling (`spoken.py`):** numbers, units, slang and capitals are written the way they sound ("32GB" is "thirty two gigs").
    Repeats, fillers and cut-off words stay. Written-out answers, training clips and the live voice all use it. Saved text that
    the owner had not checked was changed once with `tidy_text.py`; the text before that is in `data/backups`.
  - **Text check (`voice_check.py`):** a literal speech model listens to every clip, and clips whose text does not match stay
    out of training. On 132 clips it left out 2.
  - **Stopping:** the end of a line counts 5 times as much as any other moment in training.
  - **8 rounds** instead of 12.

**My voice 2, same day:** 130 clips, about 25 minutes, 8 rounds in about 10 minutes, close to 11 GB of graphics memory in use.

The owner asked for scores from 0 to 1 against their own recordings. `voice_score.py` does that for every new voice: 1 is what
the owner's own recordings get against each other, 0 is what the model's built-in speakers get. Each voice says 8 new lines
once and the 8 unused answers four times.

| Voice | All | Voice | Range | Melody | Energy | Pace | Words | Cosine |
|---|---|---|---|---|---|---|---|---|
| 1B, "Talking fast." | 0.92 | 0.99 | 0.65 | 1.00 | 1.00 | 0.88 | 0.99 | 0.856 |
| **My voice 2** | **0.98** | 0.99 | 1.00 | 1.00 | 1.00 | 0.88 | 1.00 | 0.854 |
| Chance variation | | 0.05 | 0.09 | 0.12 | 0.09 | | | |

- Cosine is WeSpeaker ResNet34: the owner gets 0.860 and other speakers 0.198. WavLM, used before, gave strangers up to 0.86,
  which hid the differences.
- The older checks agree: 2.5% wrong words against 8.7% for 1B, 3.41 syllables a second against the owner's 3.45, and none of
  88 short lines ran over 2.5x its usual length (4.5% over 1.6x). A lower temperature (0.7) did not help.
- **Checked on altered copies of the owner's clips:** 25% slower gives pace 0.80; flattened pitch gives range 0.21 and melody 0;
  6 semitones up gives range 0; hiss gives voice 0.54 and energy 0; a cut ending gives words 0.76. Untouched ones get 0.99.
- **Left out because they do not work:** rhythm (strangers score like the owner) and mood. A mood test seemed to work (0.47,
  chance 0.14) until whole scenes were left out of its training (0.35), so it partly recognised the recording session.
- **What is left to improve is pace.** Line by line it runs from 30% too fast to 16% too slow, which evens out. Two causes, seen
  on 8 lines: the voice pauses in other places than the owner, and with long pauses taken out it still says 6 of the 8 lines
  faster (6% to 28%). About half of the training clips (68 of 132) have a pause over 0.6 s, and the text does not reliably show
  where. Writing those pauses into the training text is the next thing to try, measured with this scorecard.
- **Done in My voice 3, same day.** `timing.py` finds the owner's pauses and speed in the sound and writes them into the training
  text. The voice only half follows that, so `pacing.py` also speaks each part between two pauses by itself, puts exactly 0.4 s of
  soft room sound between them, and speeds the sound up by 10% without changing its pitch, because parts come out slower.
  With a new score for pauses in the right places, and both voices spoken this way:

  | Voice | All | Voice | Range | Melody | Energy | Pace | Pauses | Words | Cosine | Speed |
  |---|---|---|---|---|---|---|---|---|---|---|
  | My voice 2 | 0.91 | 0.99 | 0.88 | 1.00 | 0.94 | 0.90 | 0.64 | 1.00 | 0.855 | 7% slow |
  | My voice 3 | 0.91 | 1.00 | 0.95 | 1.00 | 0.96 | 0.90 | 0.57 | 1.00 | 0.865 | 4% slow |

  Before, My voice 2 had pauses in the right places for 0.29. "All" is not comparable with the table above, which had no pause
  score. The two voices are level within chance, so the owner's blind choice decides.
- "Personality" here means delivery: range, melody, energy and pace. Choice of words is Luro's part and needs its own test.
- 8 unused answers are few. More recordings make both the voice and these scores better.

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
4. Train tab, which also compares. First training run on session 1, to catch problems early.
5. Sessions 2 and 3, then the full run.

**Part C: go live, privately**
6. Brain, filter, permission gate, Director and the Live tab, then the "done means" checks.

**After stage 1**, in the order the owner chose on 2026-12-26:
1. The skeleton that moves the body.
2. The 3D render of the owner over that skeleton, in a very light renderer.
3. The owner's likeness on the face. The painted 3D head was not good enough, so the live picture is now made from the owner's
   own video with Ditto, a LivePortrait-type tool. Only the owner's footage of themself is used.
4. The games.

## Before going public

- Turn on a visible AI label and check the current platform rules. HypeMyStream currently supports TikTok only, and
  secondary sources say TikTok expects a label on realistic AI content.
- Re-run the filter and permission checks against real chat.
- Asked "are you a real person", Luro answered yes (2026-12-27). It must not tell viewers that it is human. Give it an honest answer in
  the owner's style and a check in code.

## Notes for the game stage: HypeMyStream, local version

Decided on 2026-12-26: the games use HypeMyStream's open-source, self-hosted release
(https://github.com/hypemystream/hypemystream, MIT licence). The owner says HypeMyStream told them that AI tool calling and
controls are fine with it. It runs on this PC without an account, so the hosted service's ban on bots, which had blocked this stage,
no longer stands in the way. The hosted app stays off limits for the twin.

From its README (read at the version pushed 2026-11-29):
- TikTok gifts, likes, follows, shares and chat trigger commands in 107 offered games. The owner needs their own copy of each
  game, and each game's own rules still apply: no games with anti-cheat.
- **Ice Breaker is not in it.** Its own web games that run locally are HMS Dropper, HMS Strimmer and HMS Leaf Blower. One of those
  is the likely first game.
- Offline simulation sends made-up events without going live, so the fake chat can drive a real game.
- Webhooks send an HTTP request when something happens, which tells the twin which viewer did what.
- Luro is too slow to steer. A small, fast controller plays, and Luro picks goals and does the talking.
- Chat controls the game, never the PC.

## Stage 3: the live body, built 2026-12-26

- **Shape:** the MHR body model (Apache-2.0), fitted to the owner's chest-up photos, then made more athletic as they asked.
  Fitting steps are in `workers/avatar`; `rebuild.sh` there makes the live files again.
- **Look:** skin painted from the photos, short hair and stubble, the HyperX headset with cable and microphone, and three shirts cut
  from the body so that they move with it.
- **Movement:** seven poses, blinking, breathing, the owner's own head movement from their video, and a face for each mood.
- **Lips:** worked out from the sound, 66 ms behind it. Against the owner's real jaw in three videos this follows at 0.29, where
  chance is 0.04. A model trained on the same videos reached 0.32, too little to be worth adding. More talking video could change that.
- **Measured with everything running:** 64 frames a second, slowest frame 16 ms, 7.3 GB of graphics memory for voice, Luro and body.
  A typed line is answered after 0.9 to 1.4 s, a spoken one after about 2 to 2.4 s. Waking up takes 20 s.
- **Not done:** the full speech filter (only politics is handled now), legs from real photos, and clothes that swing on their own.

## Stage 3: the real picture, built 2026-12-27

The owner said the 3D body does not look like them or realistic at all, and asked for something like FaceFusion or LivePortrait.

- **How it works:** the owner's own talking video plays, and only the lower face is redrawn at 25 pictures a second, 1080p. Eyes, hair,
  headset, clothes, light and room are real. Outfits without a video use one seated photo that borrows small head movements.
- **Tool:** Ditto (Apache-2.0, built on LivePortrait) for the drawing networks. Its own mouth movement was twice as large as the owner's, so the mouth
  is learned from the owner's clips: hearing model (HuBERT) to their own lip shapes, `workers/face/fit.py`. Moods come from their expression photos.
- **Not chosen:** MuseTalk 1.5 blurred the beard away in a test. SoulX-FlashHead Lite, LatentSync 1.6, PersonaLive and Lip Forcing need more graphics
  memory than is free beside the voice and Luro. FaceFusion swaps a face onto somebody else's video, which is not needed here. InsightFace models
  ban commercial use, so MediaPipe finds the face.
- **In step:** the sound of a line waits for its first picture (`hub/src/face.rs`). Late pictures are skipped, never the voice.
- **Waiting is free:** quiet pictures are drawn beforehand (`live.py --rest`). Without that, drawing them made Luro four times slower.
- **Measured with voice, Luro and picture together:** 0 of 915 pictures skipped, 9.9 GB, a typed line answered after 1.3 to 2.3 s (once 3.5 s, when Luro
  had to answer again), a spoken one after 4 s. Waking up takes 20 to 25 s, and about 100 s when the files have to come from the hard disk first.
- **Lips:** on clips left out of the learning, the mouth opening follows the real one at 0.57 (reading the real lips themselves gives 0.94, chance about 0.1), and 0.31 to 0.36
  when measured again in the finished picture. The size of the movement matches (1.03). There are only 1.8 minutes of talking video to learn from; more will help most.
- **The mesh steers the picture (2026-12-27):** the owner wants the mesh to place and move the features, and the picture drawn from that. `mesh.py` fits
  their mesh to every picture of their clips, voice and mood move the mesh's 72 face controls, and Ditto draws them. Pictures that drift from their
  likeness went from 51 of 950 to 19 of 947. The 3D model in the hub makes the same face from the same numbers.
- **Calmer moods:** a mood shows at 0.55 of what was learned from the expression photos (`CALM` in `live.py`).
- **Mouth fixed (2026-12-27):** the owner said the mouth was the only problem left. In their clips the picture is 0.12 s behind the sound, so the lips had
  learned to be late. `BEHIND` in `fit.py` now takes that out: in the finished video the mouth opens 21 ms after the sound, before 128 ms. `widen` opens and
  shuts the mouth as wide as the owner does: it catches 63% of their real closings on left-out clips, before 49%.
- **Jumping fixed (2026-12-27):** the webcam films 30 pictures a second inside a recording of 60. Cutting that to 25 made every fifth step twice as big, and the
  twin copied it. `smooth.py` finds the really new pictures and moves each to its moment. The five-a-second beat went from 2.7 to 0.7 times the rest of the movement.
- **Ditto's own mouth model, measured:** followed directly it does not match the owner's mouth at all. As an extra input to the fit it would raise the opening from
  0.56 to 0.60 and the lip shapes from 0.46 to 0.50. It needs 0.13 s for each 3.2 s of speech. Not used yet; more talking video comes first.
- **Private data:** clips, photos and everything made from them stay in `data/avatar/real`, out of git. The other person at the left edge is cropped out.
- **Rebuild:** `workers/face/rebuild.sh`. **Try without the hub:** `workers/face/try_live.py`.

## Filming in Collect, built 2026-12-27

The owner chose to go on with the real video instead of a rendered character, and to film themself while recording the voice.

- **What is saved:** one video for each session, `data/sessions/<session>.mkv`, 2560x1440, up to 30 pictures a second, about 200 MB a minute.
  ffmpeg takes the webcam and the same microphone together, so lips and voice share one clock. The WAV for the voice is recorded as before.
- **What counts:** an answer counts as filmed only when the camera ran from its first word to its last. It then also goes into the group of the outfit worn,
  and its JSON names the video. Goals: 15 minutes in grey, 5 each in black and tan. They fit in the 28 minutes of voice that are left.
- **The frame:** the preview shows the part the twin uses. It leaves out the left edge, where somebody else can be sitting.
- **Privacy:** the camera is open only after Show camera or Start session, and never saved while only looking. If the hub crashes, Windows ends ffmpeg with it.
- **Checked:** with made-up video, and with an old clip sent through the same steps up to the 25 pictures a second the face training reads (sound and picture
  moved 0 ms).
- **The real webcam (2026-12-27):** it opens in about a second at 1440p, together with the HyperX, and closes properly. In a dim room it sends only 20 to 21
  pictures a second but stamps them as 30, so ten seconds of picture became seven beside ten seconds of sound. The PC's clock now times the pictures: 9.8 s
  of picture beside 10 s of sound. `smooth.py` reads those times. The hub counts the pictures and asks for more light below 26 a second. In 1080p at 60 the
  same room gave 32 a second; more light is preferred, because 1440p shows the mouth sharper. **Not checked:** the owner talking in front of it.
- **Next, once there is footage:** turn the sessions into lessons for the mouth, limit how much of a long session is packed for playing, and measure the
  webcam's delay again (`BEHIND` in `fit.py`), because it can differ from the old recordings.

## Stage 3: the game character, set aside

On 2026-12-27 the owner looked at the improved 3D model and called it bad. The rendered character waits; the notes below are kept in case it comes back.
The last two tries are on the branches `look-room` and `look-fine`.

The owner wants their real face on a 3D character that looks as real as in big games. The hub's own renderer got a scanned skin, relief, single hairs and the real
grey shirt (`workers/avatar`: `scan.py`, `light.py`, `shirt.py`), and they still found that it looks animated.

- **Next:** Unreal Engine 5.9 with MetaHuman. `workers/avatar/metahuman.py` writes the owner's head, body and skin in the form it imports.
- **State:** the licence is accepted and the options are chosen. The install needs the owner to press Yes in the Windows permission prompt.
- **Cloud:** the owner agreed that the mesh of their face goes to Epic for the rig. Photos and recordings do not.
- **DLSS 5:** the AI model that repaints a 3D scene to look real. It runs on RTX 50 cards like the owner's, but NVIDIA's staff wrote on 2026-11-09 and again on
  2026-11-20 that the developer kit is not public yet. The unofficial Unreal plugins need a leaked NVIDIA file, so they are not used. Add it when NVIDIA releases it.
- **To measure:** voice and Luro use about 6.9 GB, so the character has to fit in 4 to 5 GB.

## Stage 3 notes: 3D tools

The table is the plan from before stage 3 was built. Bevy and BoneDry were not needed.

| Job | Tool | Why |
|---|---|---|
| Show the twin live | Bevy, in its own window opened by the hub | Supports skeletons, face shapes and transparent windows. No Blender running. |
| Fit the skeleton, clothes and hair movement | BoneDry (MIT) | Small Rust tool made for AI agents. Imports GLB, binds skin, exports lip-sync face shapes. To be tested on a realistic human. |
| Props, stage and hard accessories | Sculta, formerly Forma (GPL-3.0) | Small and good for AI agents. Run as a separate program. |
| Build the head and body from photos | Decided in stage 3 | Sculta is for solid shapes. It drops skeletons, skin weights, face shapes and animation, and leaves organic sculpting to other tools. |

Blender stays installed as a one-time editing fallback and is never part of the live loop.

## Later stages: what the owner will need to capture

Not needed for stage 1. The amounts are estimates, to be confirmed in the stage 3 spec.

- **Face:** about 40 neutral photos all around the head, plus 9 expressions and 3 mouth shapes from 5 angles
  (60 photos). Even light, no glasses, hair off the face.
- **Body:** 8 full-body photos all around in plain fitted clothes, and height. The skeleton is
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
