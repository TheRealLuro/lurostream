# Handoff

For the next person or Claude agent. State on 27 December 2026.

## The idea

A copy of a streamer that can run a stream by itself: chat and viewer events come in, it picks what to answer, writes it in the streamer's
words, says it in their voice, and plays a game that viewers can disturb. A small trained player handles the game, because a language model
is far too slow for that. Everything runs on one PC with 12 GB of graphics memory.

## What is here, and how sure we are

| Part | State | How we know |
|---|---|---|
| Training harness (`games/train.py`, `serve.mjs`, `check.mjs`, `try.mjs`) | Works | Starter game: 0.83 against 0.11 for doing nothing, after 1.2 minutes |
| Dropper player | Good, except in a storm | See the table below |
| Strimmer player | Learned, short training | See below |
| Leaf Blower player | **Has not learned** | No better than random moves. It stands still about half the time |
| Viewer events | All 97 work | Each is checked against the real game by a test |
| On screen = drawing off | Works for Strimmer and Leaf Blower | Tests. For Dropper `same.test.mjs` has to be run again: its senses have changed since |
| Recording, counting, sorting (`hub/`) | Works | Tests, and used for real sessions |
| Voice training and live voice | Works | Scored 0.91 of 1 against real recordings, from 25 minutes of talking. Pauses are the weakest part, about 0.6 |
| Words (`brain.py`) | Works | Scored 0.77, where 0 is the plain model and 1 is the person |
| Message to first sound | 0.9 to 1.4 s | Typed messages, on an RTX 5070 with everything loaded |
| Choosing which comment to answer (`picker.py`) | Works alone, **not connected** | Tests. The hub collects its training data ("picks") but does not use it yet |
| Real chat, real donations | **Not connected** | The hub uses made-up chat from `hub/assets/chat.txt` |
| Player and voice together | **Not connected** | The two halves have never run as one |
| Speech filter | **Not finished** | Dodges politics and blocks a few obvious threats (`UNSAFE` in `corpus.py`). Slurs, sexual content about minors, self-harm, private details and other threats still need hard blocks |

No data, models or trained players are in this repository. `docs/DATA.md` says what to record and `docs/MODELS.md` what to download.
A face is not part of this kit.

### How good the players were

Made with `try.mjs`, the same games for everyone. "Give or take" is the range the average can be off by.

| Game | Crowd | Measure | Trained | Random moves |
|---|---|---|---|---|
| Dropper | normal | levels finished | 98%, give or take 3 | 5% |
| Dropper | storm | levels finished | 32%, give or take 9 | 2% |
| Strimmer | normal | tufts of grass a second | 1,130, give or take 115 | 227 |
| Strimmer | storm | tufts of grass a second | 370, give or take 206 | 151, give or take 97 |
| Leaf Blower | normal | leaves shredded and cleared | 1,820, give or take 905 | 1,410, give or take 874 |

- **Dropper in a storm** is close to the limit. A viewer's Push can throw the player where nobody could recover in time: about 27 to 30% of
  pushes. The player survives about as many as a person with a 0.35 s reaction could. Do not expect much from more training there.
- **Level 1 to 100 in one go** has not been reached with events on. In 12 hours of game time a storm sent it back 853 times. "Restart Game" and
  "Reset Timer" undo progress however well it plays.

## What to do next

1. **Leaf Blower.** Its reward is mostly the change in how much work is left, which hardly moves while walking. Try a reward for leaves pushed
   towards a shredder, shorter tries, and starting close to a shredder. Compare with `try.mjs`, not with the reward.
2. **Longer training for Strimmer,** about 30 minutes, then the `busy` and `storm` crowds.
3. **Connect the player to the hub,** so the voice can react to what happens: `watch.mjs` already gives every number at `/_facts`.
4. **Connect the picker,** then real chat. A stream is seen a few seconds late, so there is time to think before answering: use it.
5. **The speech filter,** checked before a line is spoken, in code and not only in the prompt.
6. **Before going public:** an AI label, and an honest answer to "are you a real person". Out of the box it may claim to be human.

## Decisions, and why

- **A person's hand, not a filter.** The model only says where it wants the mouse, ten times a second. `Hand` gets there with weight, keys
  stay down for a moment and surprises are noticed after 0.25 s. Because it practises with that hand, nothing is smoothed afterwards.
- **The real game, without its picture.** `lib/load.mjs` runs the game's own script in Node. Copying the rules by hand would drift from them.
- **The score is not the reward.** Training keeps the player with the best `SCORE`, because a reward can be collected without playing well.
- **LoRA on Qwen3-TTS 1.7B plus a new speaker,** with clips of the stock voices mixed in. Without those the voice loses its moods.
- **Pauses are written into the text as "...".** The voice model only half follows directions about pauses, so `pacing.py` speaks the parts one
  by one with a real pause between them.
- **Clips whose text does not match the sound are left out.** A voice trained on text with missing last words goes on talking after the line.
- **The words come from examples, not from training.** `brain.py` shows the model the person's own answers to the most similar moments. New
  recordings count at once, and no second model has to be trained.
- **Chat replies are made without any PC tools,** so no message can talk its way to the computer.

## Traps

- Two heavy jobs at once run out of memory, and the message may not say so. "The voice did not start" is often that.
- Changing `SENSES` makes older players useless. `brain.mjs` refuses them on purpose. Train again.
- A test that fails only sometimes in `games/` usually means real time or `Math.random()` got into the game. `check.mjs` looks for it.
- Python tests: 54, about half a minute. Game tests: seconds. The first build of the hub takes some minutes.
- The hub is Windows only, because of the audio and process handling. The games part also runs on macOS and Linux, but we only tested Windows.
