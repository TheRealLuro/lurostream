# What data you need

Nothing is included. **The game players need no data:** they make their own by playing. If one should play like you, record a few of your own games as well
(**Games**, **You play** in the hub, 10 minutes or more for each game). The voice and the words need recordings of one person,
all from the same sessions.

## What to record

Answer a pretend chat out loud, as if you were live. The **Collect** tab shows three messages at a time and you answer the one you would pick.
One recording then teaches three things: how you sound, what you say, and which comments you choose.

**55 minutes in total,** about 400 answers. Do it in parts:

| Part | Total so far | Good for |
|---|---|---|
| First try | 10 minutes, about 65 answers | A voice you recognise, with the wrong pace |
| Part 1 | 18 minutes | A usable voice |
| Parts 2 and 3 | 55 minutes | All moods, better pace and pauses |

| Mood | Minutes | How |
|---|---|---|
| chill | 16 | Relaxed, everyday talking |
| hype | 7 | Big win energy, loud and fast |
| laughing | 7 | Really laughing while you talk |
| annoyed | 7 | Fed up, but not shouting |
| sarcastic | 7 | Saying the opposite of what you mean |
| shocked | 6 | You can't believe what just happened |
| serious | 5 | Calm and honest, no jokes |

| You answer | Answers |
|---|---|
| Normal messages | 120 |
| Questions about your opinion | 80 |
| Gifts and follows | 40 |
| Something goes wrong in the game | 40 |
| Something goes well in the game | 40 |
| Trolls | 30 |
| Political bait, to learn how you dodge it | 30 |
| Suggestions for the game | 20 |

Also about 200 **picks**, where you chose one of three messages. Recording this way makes them by itself.

## How to record

- The same microphone, distance and room every time. Wear headphones, so that nothing leaks into the microphone.
- No music, and turn off noise removal and other effects.
- Mostly answers of 2 to 10 seconds, and about 20 longer stories.
- Do not read aloud. Pauses, "um" and repeats are part of how you talk, and they stay in the text.
- Nobody else's voice in the recording.

Then press **Write out** in the Checklist, and correct the text where it is wrong. A wrong text hurts more than a missing recording.
One answer in eleven is kept out of training, to test with.

## How it is stored

The hub does this for you. To bring recordings from elsewhere, make the same files:

    data/lines/<id>.wav       one answer, mono, 16 bit, 44.1 or 48 kHz
    data/lines/<id>.json      what it is

```json
{
  "id": "20270105-201500-001",
  "kind": "line",
  "file": "20270105-201500-001.wav",
  "added": "2027-01-05T20:15:00-05:00",
  "groups": ["voice-chill", "reaction-normal-chat"],
  "status": "kept",
  "line": {
    "seconds": 5.4,
    "sample_rate": 48000,
    "text": "Oh, that one's easy, it's gotta be pizza.",
    "text_checked": true,
    "chat_user": "toast99",
    "chat_message": "what would you eat every day",
    "passed_over": ["first time here", "do a flip"],
    "held_out": false,
    "session": "20270105-201500"
  }
}
```

`groups` has one `voice-<mood>` and one `reaction-<kind>`. The names are in `data/groups` after the hub has started once.

## Keep it private

Your voice, your words and your trained voice stay in `data/`, which git ignores. Back that folder up yourself. Anyone who has the trained
voice can make it say anything, so treat the `.gguf` like a password.
