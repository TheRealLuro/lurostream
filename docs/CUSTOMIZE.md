# Make it yours

| To change | Where | Note |
|---|---|---|
| The chat messages you answer while recording | `data/chat.txt`, or **Edit chat messages** in the hub | Starts as a copy of `hub/assets/chat.txt`. Add what your viewers really say |
| Moods, and how the voice acts them | `workers/moods.json`, `MOODS` in `workers/brain.py`, and `MOODS` and `MOOD_GUIDE` in `hub/src/model.rs` | Keep the names the same everywhere. A mood needs about 5 minutes of recording |
| How many answers of each kind | `target_lines` in `hub/src/model.rs` | The Checklist follows |
| How it should behave in chat | `LIVE` in `workers/brain.py` for the stream, `RULES` for typed messages | It copies the recordings more than the instructions |
| What it must not say | `workers/limits.py` | Checked in code before anything is spoken. Add your own blocks there, with a test |
| Example reactions | `workers/lines_events.txt`, `workers/lines_talk.txt`, and your own in `data/own_lines.txt` | The first two are made up, so change them to fit the person. One line each: `kind \| what happened \| mood \| what is said`, with `{n}` for the name. Kinds: `good moment`, `bad moment`, `too much` (many gifts at once) and `huge gift` (1000 coins or more). With six or more of your own for `good moment` or `bad moment`, that kind is learned from yours alone, which sounds far more like the person |
| Sayings it looks for | `CALLS` and `SAYINGS` in `workers/style.py` | It counts them in the recordings, so only the ones the person really says are used. `workers/lingo.py` finds new ones by itself and keeps them in `data/lingo.json` |
| What the friend asks in **Just talk** | `workers/friend_topics.txt`, and `RULES` and `SHOWN` in `workers/friend.py` | One per line: `mood \| what the friend says`. Keep slang out, so the person uses their own |
| Streamer words it knows | `ROWS` in `workers/streamer.py` | What each word means, when it fits, and an example |
| What it talks about when chat is quiet | `data/topics.txt` | One per line: `topic \| what you think about it` |
| Which gift does what | the hub, **Games**, or `data/games/events.json` | By coins. See `games/README.md` |
| A gift that always does the same | `data/games/gifts.json` | `{"gift": "event"}` |
| How many gifts get a reaction | `BIG`, `PASS`, `MANY` and `CALMER` in `workers/talker.py`, `HUGE` in `workers/situations.py` | Small ones often pass without a word, 99 coins and more always get one, and 1000 and more get a scream |
| Another language model | set `BRAIN_MODEL` to a `.gguf` file | Any chat model that llama.cpp runs. Then check `workers/wording_score.py` |
| Another language | `workers/voice.py`, `voice_train.py`, `transcribe.py`, `voice_check.py`, `spoken.py` | Not tried. Qwen3-TTS speaks ten languages, but `spoken.py` (numbers as words) and `voice_check.py` are English only |
| What counts as slow or fast talking | `SLOW` and `FAST` in `workers/timing.py` | Syllables a second. Set them so that about a quarter of your answers lie on either side |
| Which comments get picked | `Settings` in `workers/picker.py` | Stream delay, how much gifts count, how often trolls get an answer |
| The game | `games/lib/<name>.mjs` | See [TRAINING.md](TRAINING.md) |
| How human a player moves | `Hand`, `Key` and `Notice` in `games/play/hand.mjs` | A higher `pace` is snappier. 0.25 s is a normal reaction |
| What viewers can do | `EVENTS` in `games/play/viewers.mjs`, or your own list | See the starter game |
| A smaller graphics card | `qwen-talker-1.7b-customvoice-Q4_K_M.gguf` and a smaller language model | For speaking. Training a voice needs 12 GB |

Questions to ask somebody before you start: which part do they want, which game, is there a video card, whose voice is it and did they agree,
will it be public, and what must it never say?
