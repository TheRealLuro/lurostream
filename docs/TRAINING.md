# Train a player for a game

The harness teaches a small network to play by trying, thousands of games at once. It works with any game that can be stepped forward by a
program and described in numbers. You write one file, `games/lib/<name>.mjs`. The trainer, the checker and the comparer do the rest.

## In five steps

1. Copy `games/lib/starter.mjs` to `games/lib/mygame.mjs`. It is a whole game in about 100 lines, with the parts to change numbered 1 to 5.
2. Put your game in: what the player sees, what it can do, and what is good.
3. `node games/check.mjs mygame` until there is no PROBLEM left.
4. `uv run --script games/train.py mygame --minutes 5`
5. `node games/try.mjs mygame`. If the trained player does not clearly beat `nothing` and `random`, it has not learned.

## What your file exports

| Name | What |
|---|---|
| `SENSES` | Names of the numbers the player sees |
| `ACTIONS` | Names of what it can do. Each is a number, about -1 to 1. It can go beyond, so limit it yourself |
| `EXTRA` | Names of what is written down about a try, such as points or seconds |
| `SCORE` | The one in `EXTRA` that says how good a try was. Training keeps the player that does best on it |
| `Practice` | The game itself |

```js
class Practice {
  constructor(seed, { crowd })   // the same seed must give the same game
  async ready()                  // optional: wait for something to load
  begin()                        // start the next try
  step(action)                   // play one decision, about 0.1 s of game time. Returns { reward, ended }
  me.sense(out)                  // fill a Float32Array with the SENSES
  extra                          // a Float32Array with the EXTRA of this try
}
```

`ended` is 1 when the try is over. The trainer then reads `extra` and calls `begin()`. Every try has to end some time, so give it a limit.

## Senses

- **Numbers of about -3 to 3.** Divide metres by the size of the map, and seconds by how long is long.
- **Seen from the player:** "4 metres ahead, 1 to the left" is far easier to learn from than two positions on a map.
- **Angles** as sine and cosine, so that 359 and 1 degree are close together.
- **What is about to happen:** where a danger will be when the player gets there beats where it is now.
- **Only what a person could see.** Otherwise it plays like a cheat, and it cannot run on the real screen.
- Tell it about active events and the seconds they have left.

## Reward

- Say what you want, not how to get it. Points made, damage taken, progress.
- Small and often is better than one big reward at the end. About -5 to 5 for one decision.
- Take off a little for sudden changes in what it wants, and it learns calm play.
- It will find any loophole. Always judge by `SCORE` in `try.mjs`, and by watching.

## Moving like a person

Put the player's wishes through `games/play/hand.mjs`, and do it during training:

- `Hand`: a mouse or stick with weight. It speeds up, slows down and never jumps.
- `Key`: a key stays down or up for a moment, so it never flickers.
- `Notice`: a surprise is seen after 0.25 s.

## Viewers who interfere

`new Viewers(name, { crowd, random, events })` in `games/play/viewers.mjs` is a pretend crowd. It has trolls, helpers and big spenders, and
sometimes one gift sets off a burst. List what they can do with `lasting(name, side, least, most, usual)`, `counted(...)` and
`single(name, side)`, where side is `"help"` or `"hinder"`. Call `viewers.wait(seconds)` and carry out the gifts it returns.

Crowds: `none`, `quiet`, `normal`, `busy`, `raid`, `storm`: a gift about every 20, 8, 3, 1.2 or 0.9 seconds. Practise with `mixed`, and test
on each one apart. A player that only met a quiet chat falls apart in a raid.

For a game with a price list in `games/play/prices.mjs` there are also steps `1` to `10`, which are closer to a real stream: a viewer only
picks a gift, its coins pick a row of events, and chance picks one of them. Steps go from a gift every 40 seconds to one every 3, and from
one troll in ten viewers to six. Trolls pay for the rows that do most harm, and now and then one attacks with the same gift over and over.
Practise with `upto5`: mostly step 5, with easier ones mixed in. Move up when the player keeps most of its score. `games/nonstop.py` does
that by itself.

## Getting your game in

**It is JavaScript.** The best case: run the game's own code, so the rules are always the real ones. `lib/load.mjs` does this for the three
Hype My Stream games. It takes out the drawing, `lib/page.mjs` stands in for the browser, and a small file in `taps/` hands over the
game's inner values. Look at `lib/dropper.mjs` for a game that is done in one go, and `lib/walk.mjs` for walking around a map.

**It is in another language.** `Practice.step()` can pass on the move and wait for the answer, for example over a pipe to a game that runs
without a window. Or skip JavaScript: `train.py mygame --serve "python mygame.py"` starts your own program instead of `serve.mjs`.
[games/examples/follow.py](../games/examples/follow.py) is a whole game in Python that does this. The program gets
`<game> <how many> <seed> <crowd>` as its arguments, and only has to do this:

1. One line of JSON: `{"game", "count", "senses": [...], "actions": [...], "extra": [...], "score"}`.
2. Then for each game, as 32 bit floats: its senses, `reward`, `ended`, its extras.
3. It gets back one float for each action of each game, plays one decision, and writes step 2 again. It stops when its input ends.

When a try is over, send `ended` 1 with that try's extras, start the next try at once, and send the senses of the new one.

`check.mjs` and `try.mjs` need a `lib` file. Without one, compare the score with the trainer's first line, which is close to random play.

**It cannot be opened up.** Write a simple copy of its rules, train on that, and vary the numbers you are unsure of from try to try. Expect the
player to do worse in the real game, and measure how much. Do not use this with online games or anti-cheat.

## Training settings

| Setting | Default | When to change it |
|---|---|---|
| `--minutes` | 10 | Simple games need 1 or 2, walking around a map 15 or more |
| `--processes`, `--each` | up to 6, 64 | More games at once until the processor is full. Slow games: `--each 16` |
| `--steps` | 128 | Decisions between two lessons |
| `--gamma` | 0.985 | How far ahead it plans: 0.985 is about 7 seconds. Use 0.995 when the prize comes late |
| `--entropy` | 0.002 | Higher keeps it trying new things for longer |
| `--loose` | | How freely it tries things at the start of a resumed training |
| `--crowd` | mixed | |
| `--resume` | | Goes on from a saved player. Its `SENSES` have to be the same |
| `--score` | your `SCORE` | |
| `--mine` | | A folder with games a person played, to learn from: see `games/README.md` |
| `--lessons` | a tenth of `--minutes` for a new player, 0 for one that goes on | Minutes of learning from the game's own driver (`drive_` senses) before it practises. For games without one it does nothing |
| `--like-me` | 0.1 | How much playing like that person still counts afterwards |

It prints a line now and then. `reward` should rise, your score should rise with it, and `loose` should slowly fall.

| What you see | Likely reason |
|---|---|
| Reward rises, score does not | It found a loophole in the reward |
| Nothing rises | The reward comes too rarely. Reward progress, or start tries close to the goal |
| It stands still | Moving costs more than it brings, or dangers cost too much |
| Good in training, bad on screen | Something runs differently there. Write a test like `tests/same.test.mjs`, which plays both and compares |
| It got worse later | The best one is kept in `<game>.json`. The newest is `<game>-last.json` |

## Using the player

`games/players/<name>.json` is the whole player, about 1 MB. To play:

```js
import { Brain } from "./play/brain.mjs";
const brain = new Brain(JSON.parse(text), SENSES);   // refuses a player that was trained on other senses
const action = brain.think(me.sense(senses));        // ten times a second
```

It is a small network in plain JavaScript, needs no graphics card, and also runs in a browser. `games/watch/` shows how it plays the real
games on screen with ordinary mouse and key events.
