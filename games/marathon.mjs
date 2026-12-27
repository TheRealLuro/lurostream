// The whole run in one go: level 1 to 100 with viewers interfering all the way, dying and trying again like the
// real game does.   node games/marathon.mjs storm [player.json] [seed] [skip,these,events]
import fs from "node:fs";
import { Practice, SENSES } from "./lib/dropper.mjs";
import { Brain } from "./play/brain.mjs";
import { Viewers } from "./play/viewers.mjs";
import { dice } from "./lib/page.mjs";

const [crowd = "storm", file = new URL("./players/dropper.json", import.meta.url), seed = 1, skip = "", hours = 3] = process.argv.slice(2);
const p = new Practice(Number(seed), { crowd: "none" }), { tap, me } = p, brain = new Brain(JSON.parse(fs.readFileSync(file)), SENSES), senses = new Float32Array(SENSES.length);
p.begin({ level: 0, crowd: "none", place: false });
p.viewers = new Viewers("dropper", { crowd, random: dice(Number(seed) + 99), skip: skip.split(",") });
const tries = new Array(100).fill(0), first = new Array(100).fill(null);
let seconds = 0, deaths = 0, top = 0, mode = "", since = 0, sentBack = 0, level = 0;
while (seconds < hours * 3600 && !(tap.level === 99 && tap.mode === "won")) {
  if (tap.mode !== mode) {
    if (tap.mode === "dead") { deaths++; tries[tap.level]++; }
    if (tap.mode === "ready" && mode !== "ready") me.rest();
    mode = tap.mode;
  }
  if (tap.level < level) sentBack++;
  level = tap.level;
  if (level > top || first[level] === null) { top = Math.max(top, level); first[level] ??= seconds; }
  if (me.alive && since <= 0) { me.act(brain.think(me.sense(senses))); since = 6; }
  since--;
  p.frame();
  seconds += 1 / 60;
}
const hardest = tries.map((n, i) => [i + 1, n]).sort((a, b) => b[1] - a[1]).slice(0, 5);
console.log(JSON.stringify({ crowd, seed: Number(seed), reached: top + 1, finished: tap.level === 99 && tap.mode === "won", minutes: +(seconds / 60).toFixed(1), deaths, donations: p.viewers.sent, times_sent_back: sentBack, most_deaths_on_level: hardest }));
