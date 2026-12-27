// How well and how smoothly Dropper is played, on all 100 levels, by the trained player or the game's autopilot.
//   node games/score.mjs player normal      node games/score.mjs autopilot busy
import fs from "node:fs";
import { Practice, SENSES } from "./lib/dropper.mjs";
import { Brain } from "./play/brain.mjs";

const [who = "player", crowd = "normal", file = new URL("./players/dropper.json", import.meta.url), rounds = 2] = process.argv.slice(2);
const brain = who === "player" ? new Brain(JSON.parse(fs.readFileSync(file)), SENSES) : null, senses = new Float32Array(SENSES.length);
const p = new Practice(77, { crowd }), tap = p.tap;
let won = 0, tries = 0, passed = 0, clean = 0, snaps = 0, turns = 0, secs = 0, fastest = 0;
const lost = {};
if (!brain) tap.autopilot(true);
// Watch the steering the body really gets, 60 times a second.
let old = [0, 0], way = [0, 0];
const frame = p.frame.bind(p);
p.frame = () => {
  const alive = tap.mode === "falling", at = brain ? [...p.me.hand.at] : alive ? tap.bot() : [0, 0];
  frame();
  if (!alive) { old = at; return; }
  secs += 1 / 60;
  const step = Math.hypot(at[0] - old[0], at[1] - old[1]);
  fastest = Math.max(fastest, step);
  if (step > 0.1) snaps++;
  for (const i of [0, 1]) { const d = at[i] - old[i]; if (Math.abs(d) > 0.004) { const s = Math.sign(d); if (way[i] && s !== way[i]) turns++; way[i] = s; } }
  old = at;
};
for (let round = 0; round < Number(rounds); round++) for (let level = 0; level < 100; level++) {
  p.begin({ level, crowd, place: false });
  for (let n = 0; n < 3000; n++) if (p.step(brain ? brain.think(p.me.sense(senses)) : [0, 0, -1]).ended) break;
  tries++; won += p.extra[1]; passed += p.extra[2]; clean += p.extra[3];
  if (!p.extra[1]) { const on = [...tap.effects.timers.keys()].join("+") || "nothing on"; lost[on] = (lost[on] ?? 0) + 1; }
}
console.log(JSON.stringify({ who, crowd, finished: +(won / tries).toFixed(3), obstacles_each: +(passed / tries).toFixed(1), clean: +(clean / passed).toFixed(3), sudden_moves_a_second: +(snaps / secs).toFixed(3), changes_of_direction_a_second: +(turns / secs).toFixed(2), biggest_move_in_a_frame: +fastest.toFixed(2),
  lost_with: Object.entries(lost).sort((a, b) => b[1] - a[1]).slice(0, 6) }));
