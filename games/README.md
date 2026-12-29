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
- **Running in Strimmer looks like running:** the camera bounces and sees a little wider while Shift is down. Only the picture changes, the blade
  cuts where it always did. It is in `watch/running.mjs`.
- **All three have a streak:** levels finished in a row. The screen says which viewer's event ended it.

## How the garden players find their way

`play/route.mjs` lays out where to walk, the way a person does a garden. `play/plan.mjs` finds the way there around walls and trees.

- **Strimmer** (`Lawn`): one block of the pitch after the other, in rows that all lie the same way. A row is laid when it is needed, from where
  the standing grass really begins, 0.12 m over the last one. So a row that went wrong leaves no strip, and a wider blade gets wider rows.
  At the end of a row the player keeps running and turns round on the way, so the blade is in line when the next row begins. It senses how
  far the blade is off its line, where the grass begins beside it now, 2 m and 5 m further on, and whether a strip stayed behind
  (`blade_off`, `edge_...`, `uncut_side`, `strip_left`).
- **Leaf Blower** (`Herd`): circles around a shredder that push the leaves in. Then the shredder is carried to the next patch. It only blows
  while it faces the shredder.

Both also say what the owner's hands would do, as far as a few rules can tell. The player gets the line and that as senses (`row_...`,
`ring_...` and `drive_...`). `train.py` has it copy the rules first and then lets go, so that it can learn what they cannot do, like
dealing with what viewers send. Any game can use this: give it senses called `drive_<action>`.

Practice pays for metres of line, and takes something away for being beside it, blowing the wrong way, walking backwards, swinging the
mouse, tapping keys, wasting time and leaving strips. The numbers are in `lib/walk.mjs`. They also count when two players are compared. Swinging the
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
out of every mess.

Older recordings still work when the player gets new senses. For Leaf Blower, `mine.py` sees from what you did next whether you were going
round a shredder, or fetching or carrying one, and leaves out the rest. For Strimmer, `node games/replay.mjs data/games/mine <new folder>`
plays your game once more on a lawn: it cuts where you cut, finds your rows, and writes down what the player would have sensed. Moments in
which the lawn looks different from what you saw, because viewers let grass grow, are left out. `nonstop.py` does this by itself.

## The picture for viewers, and talking over it

`node games/watch.mjs strimmer --stream tall` opens the game upright, as on a phone (`wide` for a normal window). On top: the streak and goal, the newest gift or what is active, the keys, and a mouse with a rounded line around it that shows where it really moves. `--phone 1` adds stand-ins for TikTok's own buttons, to see what they cover.

**OBS and TikTok LIVE Studio** open the page themselves. Start it with `--noopen 1` and add `http://127.0.0.1:7410/stream` as a browser source (OBS) with 1080 x 1920. LIVE Studio refuses links with a number or "localhost" in them, but takes `http://localtest.me:7410/stream`, a free name that points back to your own PC. There the box should be 720 x 1280, because it opens pages no higher than the screen. The page fills whatever box it gets. The link always leads to the game that is running, and the page loads again by itself when another game is started. It carries the picture, the game's sound and the voice. Every page that is open plays a game of its own, so keep only one open.

**The link stays open** (`door.mjs`): the hub keeps it up as long as it runs, and shows whichever game is running by itself. A stream program opens its link once, and LIVE Studio stays black for good if nothing answers then. The game itself runs on port 7412 behind it. Without the hub, `watch.mjs` opens the door itself.

**Two inputs in OBS**, so that each has its own volume and music can go next to them: one browser source with `http://127.0.0.1:7410/stream?sound=game` (picture and game sound) and one with `http://127.0.0.1:7410/voice` (only the voice, no picture). Tick "Control audio via OBS" for both. Dropper comes without sound, so `watch/sound.mjs` adds a whoosh for each ring, a thud for a crash and a splash. Nothing sounds all the time: wind was heard as a drone.

**TikTok LIVE Studio through OBS** is what works best. As a link, the page froze in LIVE Studio about once a second; as OBS's camera it is smooth. In OBS, make a profile and a scene collection that are both called `lurostream`, 1080 x 1920 at 60 pictures a second, with the two inputs above set to "Monitor and Output", the cable ("CABLE Input") as the monitoring device, and the folder for recordings at `stream` in the hub's data folder (that is how the hub knows they belong together). **Quick start** then opens OBS with its camera on. In LIVE Studio, add a camera, pick "OBS Virtual Camera", and pick "CABLE Output" as the microphone. Do not add the link as well: it would play a second game.

**Music** comes from the hub (**Live**, **Music**): it takes the sound of one program, like Spotify, and plays it into VB-CABLE. Pick "CABLE Output" as the microphone in the stream program, with noise reduction off.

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
`games/gifts.json` has the coins of every gift in the app's own list. While a stream runs, `http://127.0.0.1:7410/gifts` lists which gift does what.

**A gift that always does the same:** put it in `data/games/gifts.json`, such as `{"Galaxy": "Reset Timer"}`. It then trades places with the gift that did that before.

The hub writes its choices to `data/games/events.json`: `goal` is the busiest step to train for, `most` how many events may run at once,
and `coins` the prices that differ. Practice takes them over at the start of the next round.

`python games/nonstop.py` trains all three games until `python games/nonstop.py --stop`. A new player only takes over after it beat the
old one on exactly the same tries (`judge.mjs`).
