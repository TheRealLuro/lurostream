# Games

The three games in Hype My Stream's local version (Dropper, Strimmer, Leaf Blower) as numbers, players trained on
those numbers, and pretend viewers who donate events. What each event does is in [EVENTS.md](EVENTS.md).

## Try it

    node games/get.mjs                                   # once: downloads the games and checks them
    node games/watch.mjs dropper --crowd normal          # watch the player in the real game
    node games/watch.mjs strimmer --crowd busy
    node games/watch.mjs leaf-blower --crowd none

`--crowd` is none, quiet, normal, busy, raid or storm: a donation about every 20, 8, 3, 1.2 or 0.9 seconds. Storm is
the worst case, nearly all trolls with large gifts. `--skip "Restart Game,Reset Timer"` leaves events out. H hides the
panel. While it runs, http://127.0.0.1:7410/_facts has every number, and
http://127.0.0.1:7410/gift?giftName=Push&username=someone sends an event. Only this PC can reach it.

## How it works

- `lib/load.mjs` runs the game's own script with the drawing taken out, so the rules are always the real ones.
  `taps/` gives the game's internals readable names. `lib/page.mjs` stands in for the browser.
- `play/<game>.mjs` turns the game into numbers. `facts()` has everything by name (position, rotation on each axis,
  speed, steps, points, dangers, events and their seconds left). `sense()` is the part the model sees.
- `play/hand.mjs` is why it moves like a person: the model only says where it wants the mouse or which keys, ten
  times a second. A hand with weight gets there, keys stay down for a moment, and a surprise takes 0.25 s to notice.
  Training happens with this hand in place, so nothing is smoothed afterwards.
- `play/viewers.mjs` is the pretend crowd. It uses the app's own gifts and limits.
- `train.py` practises hundreds of games at once: `uv run --script games/train.py dropper --minutes 10`.
- `watch/` puts the same player into the real game on screen, using ordinary mouse and key events.

## Checking

    node --test games/tests/play.test.mjs         # smooth hand, reaction time, crowd limits
    node --test games/tests/events.test.mjs       # all 97 events, against the real games
    node --test games/tests/same.test.mjs games/tests/same-walk.test.mjs     # on screen = drawing off
    node games/score.mjs player storm             # Dropper: how often it finishes a level, and how smoothly
    node games/marathon.mjs storm games/players/dropper.json 1 "Restart Game,Reset Timer"     # level 1 to 100

The game files are not in git: the code is MIT, but the artwork keeps its owners' terms.
