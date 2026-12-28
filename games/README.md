# Games

A harness that trains players for games, with four games in it: `starter` (tiny, no download) and three from Hype My Stream's local version:
`dropper`, `strimmer` and `leaf-blower`. To add your own, read [docs/TRAINING.md](../docs/TRAINING.md).

**Trained players are not included.** Train one first, and it lands in `games/players/`.

## The starter game

    node games/check.mjs starter
    uv run --script games/train.py starter --minutes 1.5
    node games/try.mjs starter

## The three real games

    node games/get.mjs                                                      # once: downloads the games and checks them
    uv run --script games/train.py dropper --minutes 15
    uv run --script games/train.py strimmer --minutes 20 --each 16
    node games/try.mjs dropper games/players/dropper.json random --crowd storm
    node games/watch.mjs dropper --crowd normal                             # watch the player in the real game

`--crowd` is none, quiet, normal, busy, raid or storm: a donation about every 20, 8, 3, 1.2 or 0.9 seconds. Storm is
the worst case, nearly all trolls with large gifts. `--skip "Restart Game,Reset Timer"` leaves events out. H hides the
panel. While it runs, http://127.0.0.1:7410/_facts has every number, and
http://127.0.0.1:7410/gift?giftName=Push&username=someone sends an event. Only this PC can reach it.

What each event does, and what a player should do about it, is in [EVENTS.md](EVENTS.md). How good our players got is in
[HANDOFF.md](../HANDOFF.md). In short: all three learn. Leaf Blower still struggles when ten events run at once. The scores only count what the player does itself, never what viewers' events do (`tests/score.test.mjs`).

## How it works

| | |
|---|---|
| `lib/<game>.mjs` | The practice game: starting a try, the reward, the score. This is what the trainer talks to |
| `play/<game>.mjs` | Turns the game into numbers. `facts()` has everything by name: position, rotation on each axis, speed, steps, points, dangers, events and their seconds left. `sense()` is the part the player sees |
| `play/hand.mjs` | Why it moves like a person: a hand with weight, keys that stay down for a moment, 0.25 s to notice a surprise |
| `play/viewers.mjs` | The pretend crowd, with the app's own gifts and limits |
| `play/brain.mjs` | Runs a trained player |
| `lib/load.mjs`, `lib/page.mjs`, `taps/` | Run the game's own script with the drawing taken out, a stand-in for the browser, and readable names for the game's inner values |
| `serve.mjs`, `train.py` | Many games at once, and the trainer (PPO) that learns from them |
| `watch.mjs`, `watch/` | The same player in the real game on screen, with ordinary mouse and key events |

## Checking

    node --test games/tests/harness.test.mjs games/tests/play.test.mjs           # the harness, the smooth hand, the crowd
    node --test games/tests/events.test.mjs                                      # all 97 events, against the real games
    node --test games/tests/same.test.mjs games/tests/same-walk.test.mjs         # on screen = drawing off. Needs trained players
    node games/score.mjs player storm                                            # Dropper on every level, and how smoothly it moves
    node games/marathon.mjs dropper 4       # how long a streak a player keeps in the endless levels. Also strimmer, leaf-blower

The game files are not in git: the code is MIT, but the artwork keeps its owners' terms.

## What we changed in the games

The game files stay as they came. The changes are made while a game loads, by `taps/`, and count both in practice and on screen.

- **Opposite events cancel out.** The longer one keeps the difference, and two of the same length are both gone.
- **Dropper has no last level, and every start of a level is a new map.** The rings come from the game's own ring makers, and its
  own autopilot checks that a map can be finished. Practice shares a map between 8 drops and then throws it away.
- **Dropper gets 1% faster with every level in a row,** up to three times its own speed. A crash sets it back.
- **Strimmer and Leaf Blower have endless levels:** clear so much before the clock runs out. Every level asks for a little more, and
  more grows back or falls while you work. What viewers add takes away from what is done, but never puts anyone in debt.
  The numbers are in `play/levels.mjs`.
- **All three have a streak:** levels finished in a row. The screen says which viewer's event ended it.

## How the garden players find their way

`play/route.mjs` lays out where to walk, the way a person does a garden. `play/plan.mjs` finds the way there around walls and trees.

- **Strimmer:** the lawn is split into sections. Each one gets laps around its edge, closing in, and then straight rows up and down the
  middle. Every pass is right next to the last one.
- **Leaf Blower:** it gets behind the leaves, comes round in a half circle, and sweeps straight towards a shredder. Then it takes the lane
  beside it. It only blows while it faces the shredder.

The same file has `drive()`, a plain driver that follows these lines. The player gets the line and what the driver would do as senses
(`line_...` and `drive_...`). `train.py` has it copy the driver first and then lets go, so that it can learn what the driver cannot do,
like dealing with what viewers send. Any game can use this: give it senses called `drive_<action>`.

Practice pays for metres of line, and takes something away for being beside it, blowing the wrong way, walking backwards, swinging the
mouse, tapping keys and wasting time. The numbers are in `lib/walk.mjs`. They also count when two players are compared. Swinging the
strimmer from side to side cuts more grass a minute than a clean line, so the level goals are set for clean lines.

## Learning from how you play

`node games/watch.mjs strimmer --mine data/games/mine` (or `leaf-blower`) opens the game for you instead of the player. In the hub it is
**Games**, **You play**. From the moment you start until you close it, `watch/mine.mjs` writes down ten moments a second:

- **`<name>.bin`:** everything the player would sense, and what your hands did: walk, side, run, turn, blow. This is what it learns from.
- **`<name>.jsonl`:** the same moments by name, one line each: position, rotation, speed, steps, points, dangers, the nearest grass or
  leaves, the shredders, the wind and every event with its time left.
- **`<name>.json`:** what the numbers in the `.bin` mean.

Nothing is written while the game is paused. The files stay in that folder on this PC and out of git.

They are used in two ways:

- **What you do** became the plan the players follow (`play/route.mjs`): long rows side by side in Strimmer, and in Leaf Blower circles
  around a shredder that is then carried to the next patch. A new player gets this plan as lessons first (`train.py --lessons`).
- **How your hands do it** is mixed into every round of practice (`mine.py`, `train.py --mine --like-me`), and more so while it is new.

Copying recordings move by move and going on from there was tried first and played far worse: half an hour of play does not show the way
out of every mess. Recordings from before the plan still work. `mine.py` sees from what you did next whether you were going round a
shredder, fetching or carrying one, or mowing a row, and leaves out the rest.

## The picture for viewers, and talking over it

`node games/watch.mjs strimmer --stream tall` opens the game upright, as on a phone (`wide` for a normal window). On top: the streak and goal, the newest gift or what is active, the keys, and a mouse with a rounded line around it that shows where it really moves. `--phone 1` adds stand-ins for TikTok's own buttons, to see what they cover.

**OBS and TikTok LIVE Studio** open the page themselves. Start it with `--noopen 1` and add `http://127.0.0.1:7410/stream` as a browser source (OBS) or web source (LIVE Studio), 1080 x 1920. The link always leads to the game that is running, and the page loads again by itself when another game is started. It carries the picture, the game's sound and the voice. Every page that is open plays a game of its own, so keep only one open.

**Two inputs in OBS**, so that each has its own volume and music can go next to them: one browser source with `http://127.0.0.1:7410/stream?sound=game` (picture and game sound) and one with `http://127.0.0.1:7410/voice` (only the voice, no picture). Tick "Control audio via OBS" for both. Nothing else makes a sound: no tones for gifts, no wind, no noise between the lines. Dropper has no sound of its own.

**Strimmer is always on the football pitch**, on the stream, when you play and in practice (`map` in `lib/files.mjs`). Whatever is picked in the menu changes nothing.

`workers/talker.py <data> <voice.gguf> --page` talks over it: it hears what happens (`GET /_moments`), lets Luro write a line, and sends the voice into the page (`POST /_voice`). Gifts wait up to 8 seconds, so that the event and the reaction come together. Comments are not all answered: the language model says how much everybody would react to each one (`Brain.matters`), people who say the same count together, and only the best one above a bar gets an answer. The bar is low in a quiet chat and high in a busy one (`bar` in `picker.py`). `--out "CABLE Input"` sends the voice to a virtual cable instead.

## Ten steps of events

Practice goes from rare to many: from one gift every 40 seconds at step 1 to one every 3 at step 10. A typical TikTok live is close to
step 4. Events pile up only by chance, as they do in a real chat, so ten at once hardly ever happens. Some viewers
are trolls, from one in ten at step 1 to six in ten at step 10. They pay for the gifts that mostly do harm, and now and then one attacks with
the same gift again and again. The names `pile4` to `pile10` keep
that many running all the time, for tests. `--crowd` takes a step, `upto6` for practice at step 6 with the easier ones mixed in, or a
name like `normal`. The streamer's choices go after it: `7:4:Push=0,Blur=99` is step 7, at most 4 at once, no Push, and Blur for 99 coins.

## Gifts, coins and events

Viewers send whatever gift they like. Its price in coins picks a row in `play/prices.mjs`, and chance picks an event from that row, so
nobody has to tie events to gift names.

**A real TikTok LIVE:** `node games/watch.mjs strimmer --stream tall --crowd none --tiktok <TikTok name>` lets the gifts and comments of that
LIVE in (`tiktok.mjs`). It can be started before the LIVE, waits for it, and comes back after a break. A combo counts as its first gift at
once, and as all the others together when it is over. Comments go to the talker. It only reads and needs no login. The connector is installed
once with `npm install --ignore-scripts --prefix tools/tiktok tiktok-live-connector@2.4.0` (MIT; later versions have another licence). It asks
Euler Stream, a free service, to sign the connection, and that service gets the TikTok name. `node games/tiktok.mjs <TikTok name>` only prints what comes in.

**Hype My Stream** can send gifts as well, with a webhook for "any gift" (POST) to `http://127.0.0.1:7410/tiktok`. It sends no comments.
`gifts.json` has the coins of every gift in the app's own list.

The hub writes its choices to `data/games/events.json`: `goal` is the busiest step to train for, `most` how many events may run at once,
and `coins` the prices that differ. Practice takes them over at the start of the next round.

`python games/nonstop.py` trains all three games until `python games/nonstop.py --stop`. A new player only takes over after it beat the
old one on exactly the same tries (`judge.mjs`).
