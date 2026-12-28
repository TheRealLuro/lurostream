---
name: train-a-player
description: Use when someone wants an AI that plays a game, wants to add their own game to the harness, or has a trained player that plays badly, jerkily or not at all.
---

# Train a player

Read `docs/TRAINING.md` first. `games/lib/starter.mjs` is the example to copy.

## A new game

Find out, by asking or from the game's code: can a program step it forward without its picture? What can the player press? What is winning?
What can go wrong? Can viewers interfere? Is it local or single-player? Do not do this for online games or games with anti-cheat.

1. Copy `starter.mjs` to `games/lib/<name>.mjs` and change parts 1 to 5. Run the game's own code when you can, rather than a copy of its rules.
2. `node games/check.mjs <name>` until nothing says PROBLEM. Look into each "Look at" too.
3. Train for 2 minutes, then `node games/try.mjs <name>`. Fix senses and reward now. A long training does not repair them.
4. Train longer. Then test on every crowd, not only the one it practised with.
5. Watch it play, or film it for the person. Numbers do not show that it looks strange.

## One of ours

`node games/get.mjs`, then the commands in `games/README.md`. `python games/nonstop.py --only strimmer` goes on training in the background until
`--stop`. To make a player play like the person, let them record their own games first (**Games**, **You play** in the hub).

## Before you say it works

- It beats `nothing` and `random` in `try.mjs` by more than "give or take". If not, say that it has not learned.
- The score rose, not only the reward.
- It moves through `Hand` and `Key`, so it is as smooth as a person.
- If it runs on screen: a test shows that it plays the same there.
