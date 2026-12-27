// One long run through the endless levels with viewers interfering all the way. How many levels in a row does it finish
// before a crash?   node games/marathon.mjs normal [player.json] [seed] [skip,these,events] [hours of game time]
import fs from "node:fs";
import { Practice, SENSES } from "./lib/dropper.mjs";
import { Brain } from "./play/brain.mjs";
import { Viewers } from "./play/viewers.mjs";
import { dice } from "./lib/page.mjs";

const [crowd = "normal", file = new URL("./players/dropper.json", import.meta.url), seed = 1, skip = "", hours = 3] = process.argv.slice(2);
const p = new Practice(Number(seed), { crowd: "none" }), { tap, me } = p, brain = new Brain(JSON.parse(fs.readFileSync(file)), SENSES), senses = new Float32Array(SENSES.length);
p.begin({ level: 0, crowd: "none", place: false });
p.viewers = new Viewers("dropper", { crowd, random: dice(Number(seed) + 99), skip: skip.split(",") });
let seconds = 0, crashes = 0, finished = 0, top = 0, mode = "", since = 0;
while (seconds < hours * 3600) {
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
console.log(JSON.stringify({ crowd, seed: Number(seed), best_streak: me.streak.best, usual_streak: +(finished / Math.max(1, crashes)).toFixed(1), levels_finished: finished, crashes, highest_level: top, minutes: +(seconds / 60).toFixed(1), donations: p.viewers.sent }));
process.exit(0);
