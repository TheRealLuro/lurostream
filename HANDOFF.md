# Handoff

For the next person or Claude agent. State on 28 December 2026.

## The idea

A copy of a streamer that can run a stream by itself: chat and gifts come in, it picks what to answer, writes it in the streamer's words,
says it in their voice, and plays a game that viewers can disturb. A small trained player handles the game, because a language model is far
too slow for that. Everything runs on one PC with 12 GB of graphics memory.

## How it fits together

    TikTok LIVE ── games/tiktok.mjs ──► game page (games/watch.mjs, port 7410) ◄── trained player (games/players/<game>.json)
                                          │  a gift's coins decide the event           ten decisions a second
                                          │  GET /_moments: gifts, comments, what happened
                                          ▼
                                        workers/talker.py ── picker.py: which comments matter
                                          │                └─ brain.py: writes two lines, keeps the one that makes sense
                                          │  POST /_voice: the line, spoken by workers/voice.py
                                          ▼
                                        OBS or TikTok LIVE Studio opens http://127.0.0.1:7410/stream

The hub starts all of it: **Live**, **Quick start for TikTok**.

## What is here, and how sure we are

| Part | State | How we know |
|---|---|---|
| Training harness (`games/train.py`, `serve.mjs`, `check.mjs`, `try.mjs`) | Works | Starter game: 0.83 against 0.11 for doing nothing, after 1.2 minutes |
| Training that never stops (`games/nonstop.py`) | Works | A new player only takes over when it is better by more than the measuring error |
| Dropper player | Good | Usually about 32 levels in a row with a normal chat, 86 at best |
| Strimmer player | Good | See below |
| Leaf Blower player | Good in points, not in streaks | Shreds more than twice what a person did, but its streak is often only 1 to 2 levels |
| Learning from your own play (`mine.py`, `replay.mjs`, **Games**, **You play**) | Works | Tests. Eleven minutes of play were enough to take over the way of mowing |
| Viewer events | All 97 work | Each is checked against the real game by a test |
| Recording, counting, sorting (`hub/`) | Works | 83 tests, and used for real sessions |
| Voice training and live voice | Works | Scored 0.91 of 1 against real recordings, from 25 minutes of talking |
| Recording by talking (`friend.py`, `lingo.py`) | New | Tested with old recordings as answers: a reply 2 to 3 seconds after the last word was heard, and it never stopped in the middle of 179 answers. About one follow-up in four is a bit odd |
| Words (`brain.py`, `style.py`) | Works | Uses the owner's sayings in about 55 to 80% of its lines. The owner does in 69% |
| Reaction time | 1 to 9 s | From the event to the first word, in a simulated busy hour. About 10 s when many gifts pile up |
| Real TikTok comments and gifts | Comments work, **gifts are untested** | Tried on a public LIVE. Nobody sent a gift while it was connected |
| Inside TikTok LIVE Studio | **Untested** | OBS was tried and works. LIVE Studio uses the same link |
| Speech filter (`limits.py`) | Works, but keep an ear on it | Blocks slurs (also inside usernames), threats, self-harm, sexual content about minors and where somebody lives, before anything is spoken |

No data, models or trained players are in this repository. `docs/DATA.md` says what to record and `docs/MODELS.md` what to download.
A face is not part of this kit.

### How good the players were

What is cleared in a minute with a normal chat, on the same lawns for every player. The person's numbers come from their recorded games, so
they did not get exactly the same events.

| Game | Person | Player |
|---|---|---|
| Strimmer, tufts of grass | about 35,000 | about 34,000 |
| Leaf Blower, leaves shredded | about 42,000 | about 105,000 |

Speed is not everything in Strimmer. What stands in thin strips between the rows was 22% of the cut area with fixed lanes. It is 8% now that
rows are laid from the edge of the grass, and the person leaves 8.5%. The older player cut about 15% more in a minute by swinging the blade,
which looked nothing like a person. This one had practised for 12 minutes.

## What to do next

1. **Try a real gift.** The code follows what TikTok sends, but nobody has seen one arrive.
2. **Leaf Blower's streaks.** It is strong over a minute and still loses levels when viewers undo its work near the end.
3. **Many gifts at once.** Reactions then take about 10 seconds. The language model and the voice share one graphics card.
4. **Dropper has no recordings of a person yet.** `mine.mjs` only covers the two garden games.
5. **Before going public:** turn on the platform's label for AI content. Asked whether it is real, it makes a joke and never
   claims to be human (`asks_if_real`), but it does not say outright that it is an AI. Decide what is right for your viewers.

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
  recordings count at once, and no second model has to be trained. `style.py` counts which sayings are theirs, how often they use them and
  where in the sentence, and gives the model one of them as a hint.
- **Two lines are written at a time and one is said.** A second look asks whether the line makes sense to somebody who hears only that. If none
  does, nothing is said.
- **A gift is worth its coins, not its name.** `gifts.mjs` turns coins into an event of about the same price, so every gift does something.
- **Rows are laid from the grass, not from a map.** Fixed lanes left strips wherever a row went wrong. See `Lawn` in `route.mjs`.
- **Chat replies are made without any PC tools,** so no message can talk its way to the computer.

## Traps

- **Reactions written by somebody else sound wrong to the person**, even in their style and with their slang. Let them record reactions to game
  events, and put those in `data/own_lines.txt`.
- **Do not add silence after sentences or cut breaths.** Forced pauses made the voice sound like a robot. `workers/breath.py` only cuts groans.
- **LIVE Studio** refuses `127.0.0.1` and `localhost`, and opens pages no higher than the screen. See `games/README.md`.
- **A clip for the person needs both layers**, the game and the voice. Record them where viewers hear them (`page.sound.ends`).
- Two heavy jobs at once run out of memory, and the message may not say so. "The voice did not start" is often that.
- Changing `SENSES` makes older players useless. `brain.mjs` refuses them on purpose. Train again.
- A test that fails only sometimes in `games/` usually means real time or `Math.random()` got into the game. `check.mjs` looks for it.
- Python tests: about 130. Most take a second, `test_picker.py` half a minute. The first build of the hub takes some minutes.
- Without `--cache-ram 0` llama-server keeps gigabytes of old prompts in normal memory.
- Training waits by itself while a stream is on (`--give-way 7410`). A stream needs about 10 GB of graphics memory.
- The hub is Windows only, because of the audio and process handling. The games part also runs on macOS and Linux, but we only tested Windows.
