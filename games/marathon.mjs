// One long run through the endless levels with viewers interfering all the way. How many levels in a row does the player finish?
//   node games/marathon.mjs [dropper|strimmer|leaf-blower] normal [player.json] [seed] [skip,these,events] [hours of game time]
import fs from "node:fs";
import { Brain } from "./play/brain.mjs";
import { Viewers } from "./play/viewers.mjs";
import { Levels } from "./play/levels.mjs";
import { dice } from "./lib/page.mjs";

const words = process.argv.slice(2), game = ["dropper", "strimmer", "leaf-blower"].includes(words[0]) ? words.shift() : "dropper";
const [crowd = "normal", file = new URL(`./players/${game}.json`, import.meta.url), seed = 1, skip = "", hours = 3] = words;
const { Practice, SENSES } = await import(`./lib/${game}.mjs`), brain = new Brain(JSON.parse(fs.readFileSync(file)), SENSES), senses = new Float32Array(SENSES.length);
const p = new Practice(Number(seed), { crowd: "none", fps: 30 }), { tap, me } = p;
await p.ready?.();
p.begin({ level: 0, crowd: "none", place: false, fresh: true });
p.viewers = new Viewers(game, { crowd, random: dice(Number(seed) + 99), skip: [...skip.split(","), ...(tap.maps ? [] : ["Reset Game", "Reset Game Timer", "Reset Game Save"])] });
let seconds = 0, crashes = 0, finished = 0, top = 0;
const long = hours * 3600, report = (best) => {
  console.log(JSON.stringify({ game, crowd, seed: Number(seed), best_streak: best, usual_streak: +(finished / Math.max(1, crashes)).toFixed(1), levels_finished: finished, crashes, highest_level: top, minutes: +(seconds / 60).toFixed(1), donations: p.viewers.sent }));
  process.exit(0);
};

if (!tap.maps) {
  // The garden games. Running out of time counts as a crash.
  const l = (p.levels = new Levels(game, tap, { random: dice(Number(seed) + 7) })), gift = tap.gift;
  tap.gift = (g) => { l.note(g); gift(g); };
  for (let was = 0; seconds < long; ) {
    me.act(brain.think(me.sense(senses)));
    for (let f = 0; f < p.frames; f++) p.frame();
    seconds += p.frames * p.dt;
    if (l.now > was) finished += l.now - was;
    was = l.now; crashes = l.misses; top = Math.max(top, l.level);
  }
  report(l.best);
}

let mode = "", since = 0;
while (seconds < long) {
  if (tap.mode !== mode) {
    if (tap.mode === "dead") crashes++;
    if (tap.mode === "won") finished++;
    if (tap.mode === "ready") me.rest();
    mode = tap.mode;
  }
  top = Math.max(top, tap.level + 1);
  if (me.alive && since <= 0) { me.act(brain.think(me.sense(senses))); since = 6; }
  since--;
  p.frame();
  seconds += 1 / 60;
}
report(me.streak.best);
