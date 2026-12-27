// How well do players do? Everyone gets the same games, so the numbers can be compared.
//   node games/try.mjs starter games/players/starter.json nothing random
//   node games/try.mjs dropper games/players/dropper.json --crowd storm --games 100
// "nothing" lets go of the controls and "random" waves them about. A trained player has to beat both.
import fs from "node:fs";
import { dice } from "./lib/page.mjs";
import { Brain } from "./play/brain.mjs";

const words = process.argv.slice(2), options = { games: "40", crowd: "normal", seed: "500" };
for (let i = 0; i < words.length; ) if (words[i].startsWith("--")) { options[words[i].slice(2)] = words[i + 1]; words.splice(i, 2); } else i++;
const [game = "starter", ...who] = words, { Practice, SENSES, ACTIONS, EXTRA, SCORE } = await import(`./lib/${game}.mjs`);
if (!who.length) who.push(`games/players/${game}.json`, "nothing", "random");

const rows = {};
for (const name of who) {
  const random = dice(9), senses = new Float32Array(SENSES.length);
  const brain = name === "nothing" || name === "random" ? null : new Brain(JSON.parse(fs.readFileSync(name, "utf8")), SENSES);
  const think = brain ? () => brain.think(senses) : name === "random" ? () => ACTIONS.map(() => random() * 2 - 1) : () => ACTIONS.map(() => 0);
  const p = new Practice(Number(options.seed), { crowd: options.crowd });
  await p.ready?.();
  const sum = new Float64Array(EXTRA.length), scores = [], at = EXTRA.indexOf(SCORE);
  for (let n = 0; n < Number(options.games); n++) {
    if (n) p.begin();
    for (let i = 0; i < 20000; i++) { p.me.sense(senses); if (p.step(think()).ended) break; }
    p.extra.forEach((v, i) => (sum[i] += v));
    scores.push(p.extra[at]);
  }
  const mean = scores.reduce((a, b) => a + b, 0) / scores.length, spread = Math.sqrt(scores.reduce((a, b) => a + (b - mean) ** 2, 0) / Math.max(1, scores.length - 1));
  const short = (v) => Number(v.toPrecision(3));
  rows[name] = { [`score: ${SCORE}`]: short(mean), "give or take": short((2 * spread) / Math.sqrt(scores.length)), ...Object.fromEntries(EXTRA.map((k, i) => [k, short(sum[i] / scores.length)]).filter(([k]) => k !== SCORE && k !== "ended")) };
}
console.log(`${game}, ${options.crowd} crowd, average of ${options.games} tries`);
console.table(rows);
process.exit(0);
