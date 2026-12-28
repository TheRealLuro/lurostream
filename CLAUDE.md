# For Claude

A kit for a live-streaming copy of a person: voice, words, and players that learn games. The person you are helping is probably not the one
who made it. Read `HANDOFF.md` before changing anything: it says what works, what does not, and why things are the way they are.

**First step in any session:** `node doctor.mjs`. It changes nothing and says what is missing and which command gets it.

| They want | Do |
|---|---|
| To get started | skill `set-up` |
| A player for a game, theirs or one of ours | skill `train-a-player`, details in `docs/TRAINING.md` |
| Their voice | skill `make-a-voice`, details in `docs/VOICE.md` and `docs/DATA.md` |
| To go live with it | `HANDOFF.md`, "How it fits together". They press Go LIVE themselves, never you |
| To change it to fit them | `docs/CUSTOMIZE.md` |

## Commands

    node games/check.mjs <game>                            is a game ready to be trained
    uv run --script games/train.py <game> --minutes 10     train
    node games/try.mjs <game>                              the trained player next to doing nothing and random moves
    node --test games/tests/harness.test.mjs games/tests/play.test.mjs      no download needed
    node --test games/tests/events.test.mjs                needs: node games/get.mjs, like the other tests of the three real games
    python games/nonstop.py --only <game>                  train in the background until: python games/nonstop.py --stop
    cargo test --manifest-path hub/Cargo.toml              the hub
    uv run --no-project --python 3.12 --with pytest --with "numpy>=2" --with onnxruntime --with "tokenizers<0.22" pytest workers -q -p no:cacheprovider

## Rules

- **Voices need consent.** Only the voice of the person you are helping, or of someone who has clearly agreed.
- **`data/`, `models/`, `tools/` and `games/players/` never go into git.** Recordings and transcripts are private: do not upload them or paste
  them into a web service. Recordings in `data/` cannot be made again, so never delete or overwrite one without asking.
- Do not record from the microphone yourself. The person presses the button.
- Chat controls the game, never the PC. Code that answers chat gets no tools.
- One heavy job at a time: training a voice needs about 9 GB of graphics memory. Say so before you start, and ask them to close games.
- Say what was measured and what was not. A player that does not beat `random` in `try.mjs` has not learned, whatever the reward says.

## Ways of working here

- Workers are single Python files with their needs written at the top, run with `uv run --script`. The hub talks to them in JSON lines.
- `games/play/` runs with drawing off and inside the real game on screen, so it may use nothing that only one of them has.
- Text in the hub is plain and short. The tests in `hub/tests/ui.rs` press the real buttons.
