# lurostream

Build a live-streaming version of yourself that runs on your own PC. It speaks in your voice, answers chat in your words, and plays games
while viewers mess with them with their gifts. The parts work on their own, so you can take only the one you need:

| Part | What it does | Where |
|---|---|---|
| **Game players** | A harness that trains players by reinforcement learning. They move like a person, and pretend viewers donate events to throw them off. Works with your own game too. | `games/` |
| **Voice** | Records you, trains a copy of your voice, scores it against your recordings, and speaks live. | `workers/voice*.py` |
| **Words** | A local language model reacts to gifts and comments the way you did, with your own sayings, and only answers the comments that matter. | `workers/talker.py`, `workers/brain.py` |
| **Stream** | An upright page with the game, your keys and mouse, the goals and the voice, for OBS or TikTok LIVE Studio. Real TikTok comments and gifts can control the game. | `games/watch.mjs`, `games/tiktok.mjs` |
| **Hub** | A Windows app to record, keep count, train, compare and talk to it. | `hub/` |

**No data, models or trained players are included.** You make your own: [what to record](docs/DATA.md), [what to download](docs/MODELS.md).

## Start here

    node doctor.mjs

It shows what works on your PC, what is missing and how to get it. It changes nothing.

**With Claude Code:** open this folder and say what you want, such as "set this up for me", "train a player for my game" or "help me
make my voice". `CLAUDE.md` and the skills in `.claude/skills` tell it how.

### See a player learn, in about two minutes

Needs [Node](https://nodejs.org) 22 or newer and [uv](https://docs.astral.sh/uv). A graphics card is not required, but helps.

    node games/check.mjs starter                                # is the game ready to be trained?
    uv run --script games/train.py starter --minutes 1.5        # the first time also downloads PyTorch
    node games/try.mjs starter                                  # the trained player, next to doing nothing and random moves

On our PC it went from 0.11 (doing nothing) to 0.83 out of 1. To use your own game, copy `games/lib/starter.mjs` and follow
[docs/TRAINING.md](docs/TRAINING.md). The three real games are in [games/README.md](games/README.md).

### Stream with it

Once you have a voice and a player: open `lurostream.exe`, go to **Live**, and press **Quick start for TikTok**. The steps for LIVE Studio
stand right under the button. Try it with made-up viewers first.

### Make your voice

Needs Windows, an NVIDIA card with 12 GB, Rust, ffmpeg and about an hour of recording, in parts. A first try works after ten minutes.

    powershell -ExecutionPolicy Bypass -File build.ps1          # makes lurostream.exe
    uv run --script workers/get_models.py train                 # 11 GB of public models

Open `lurostream.exe` and follow the **Checklist** tab. How it all works: [docs/VOICE.md](docs/VOICE.md).

## Rules

- **Only copy your own voice,** or the voice of someone who has clearly agreed to it.
- Before you stream it, tell viewers that it is an AI, and let it answer honestly when someone asks. The speech filter is in
  `workers/limits.py`. No filter catches everything, so stay close while it is live.
- Viewers may control the game, never the PC.
- Everything you record stays in `data/`, on your PC and out of git. Check `git status` before you publish a fork.
- Use the game players in local or single-player games that allow it, not in games with anti-cheat.

## More

- [HANDOFF.md](HANDOFF.md): what is finished, what is not, and what to do next
- [docs/CUSTOMIZE.md](docs/CUSTOMIZE.md): make it fit another person, language, game or PC
- [games/EVENTS.md](games/EVENTS.md): all 97 viewer events and what a player should do about each

## Licence

No licence has been chosen for this repository yet, so ask the owner before you reuse the code. Parts that build on other projects
keep their licences, which are in `licenses/`.

## Thanks to

[Hype My Stream](https://github.com/hypemystream/hypemystream) (the games, MIT code, artwork under its owners' terms),
[Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), [qwen3-tts-voice](https://github.com/AfroPK/qwen3-tts-voice) (the training method),
[llama.cpp](https://github.com/ggml-org/llama.cpp), [WeSpeaker](https://github.com/wenet-e2e/wespeaker) and [TTSDS](https://arxiv.org/abs/2407.12707)
(the idea behind the score).
