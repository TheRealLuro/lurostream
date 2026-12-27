# How the voice and the words work

    chat message -> picker.py -> brain.py -> spoken.py + pacing.py -> voice.py -> headphones or OBS
                    which one    what to say  how it is said          the sound

`picker.py` works, but nothing calls it yet. The rest runs from the **Live** tab: start the voice, and **React like me** answers a message.

## Train a voice

1. Record in the **Collect** tab. [DATA.md](DATA.md) says how much.
2. Press **Write out** in the **Checklist** tab, and correct wrong text.
3. `uv run --script workers/get_models.py train`, once.
4. **Train** tab, **Train My voice**. Close games first: it needs about 9 GB of graphics memory. With 25 minutes of recordings, count on about 20 minutes.
5. Listen to the old and the new voice without seeing which is which, pick the one that is more like you, and only then look at the scores.

The button runs `workers/voice_make.py <data folder> <new name> [older voice]`, which calls these in order. Each also works alone:

| Step | What it does |
|---|---|
| `voice_clips.py` | Cuts the answers into clips and evens out the loudness. Recordings are only read |
| `voice_check.py` | A second listener writes down what it hears. Clips whose text does not match are left out. Marks pauses with "..." and slow or fast talking |
| `voice_train.py` | Trains a LoRA and one new speaker on Qwen3-TTS 1.7B, with clips of the stock voices mixed in to keep the moods |
| `voice_pack.py` | Puts the result into one file for the live engine |
| `voice_try.py` | Speaks test lines with each voice, among them your own answers that were kept out of training |
| `voice_score.py` | Compares those with your recordings |

## The score

From 0, somebody else, to 1, as close as you are to yourself from day to day:

| Part | What it checks |
|---|---|
| voice | Who is speaking (cosine similarity of speaker embeddings) |
| range, melody, energy | How high and low, how the pitch moves, how the loudness moves |
| pace | Length next to your own recording of the same line |
| pauses | Whether it stops where you stop |
| words | Whether a listener understands every word |

Our voices reached 0.91. Voice, melody and words were near 1 early on. Pauses were the hardest, at about 0.6. Trust your ears over the score.

## The words

`corpus.py` lists every answer with the message it was a reaction to. For a new message, `brain.py` finds the most similar ones and shows them to
the language model, which answers with a mood, a speed and a text. New recordings count at once, without training.

`uv run --script workers/wording_score.py data http://127.0.0.1:<port>` scores the wording, 0 for the plain model and 1 for the person. It also
reports the longest piece copied from a recording: long pieces mean it repeats instead of reacting.

## Moods

chill, hype, laughing, annoyed, sarcastic, shocked, serious. `workers/moods.json` says how each is acted. Write `...` where the voice should pause.

## As a microphone in OBS

Install [VB-CABLE](https://vb-audio.com/Cable/), restart, and choose it for the voice in the **Live** tab. In OBS add an Audio Input Capture and pick **CABLE Output**.

## Choosing comments

`picker.py` ranks comments by emotion, by whether they fit the topic and by whether they are new, and learns from how chat reacts afterwards. It
counts the stream delay in: viewers react to an answer seconds after it was spoken. Trolls and politics get at most one answer in ten, however
well they do. It speaks JSON lines like the other workers, described at the top of the file.
