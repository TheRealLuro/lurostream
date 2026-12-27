// Which of two players is better? Both play exactly the same tries, so luck counts for as little as possible.
//   node games/judge.mjs dropper old.json new.json --seed 1 --tries 100 --crowd storm
// Prints one line of JSON: { game, crowd, old: [score of each try], new: [...] }. Without an old player that list is empty.
import fs from "node:fs";
import { pathToFileURL } from "node:url";
import { dice } from "./lib/page.mjs";
import { Brain } from "./play/brain.mjs";

/** Every try gets its own seed, and for games with levels its own level. */
export async function judge(game, players, { seed = 1, tries = 20, crowd = "normal" } = {}) {
  const { Practice, SENSES, EXTRA, SCORE, LEVELS = 1 } = await import(`./lib/${game}.mjs`), at = EXTRA.indexOf(SCORE), senses = new Float32Array(SENSES.length);
  const scores = players.map(() => []);
  // Each player has a game of its own. Sharing one gave whoever came second a head start.
  for (const [k, player] of players.entries()) {
    let p = null;
    for (let n = 0; n < tries; n++) {
      const s = seed * 100003 + n;
      if (!p?.reseed) { p = new Practice(s, { crowd }); await p.ready?.(); }
      if (p.reseed) { p.random = dice(s); p.reseed(s); }
      p.begin({ level: (n * 37 + seed) % LEVELS, place: false, streak: (n % 4) * 35 });
      for (let i = 0; i < 20000; i++) if (p.step(player.think(p.me.sense(senses))).ended) break;
      scores[k].push(+p.extra[at].toFixed(4));
    }
  }
  return scores;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const words = process.argv.slice(2), o = {};
  for (let i = 0; i < words.length; ) if (words[i].startsWith("--")) { o[words[i].slice(2)] = words[i + 1]; words.splice(i, 2); } else i++;
  const [game, old, now] = words, { SENSES } = await import(`./lib/${game}.mjs`);
  const load = (f) => { try { return new Brain(JSON.parse(fs.readFileSync(f, "utf8")), SENSES); } catch { return null; } };
  const before = load(old), after = load(now);
  if (!after) throw new Error(`${now} is not a player for ${game} as it is now`);
  const scores = await judge(game, before ? [before, after] : [after], { seed: Number(o.seed ?? 1), tries: Number(o.tries ?? 20), crowd: o.crowd });
  console.log(JSON.stringify({ game, crowd: o.crowd ?? "normal", old: before ? scores[0] : [], new: scores.at(-1) }));
  process.exit(0);
}
