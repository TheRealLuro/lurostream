// Is a game ready to be trained? Plays it with random moves and looks for the mistakes that waste a training.
//   node games/check.mjs starter
// PROBLEM has to be fixed. "Look at" is worth a look, and can be fine. Ends with an error when there is a problem.
import { pathToFileURL } from "node:url";
import { dice } from "./lib/page.mjs";

/** `game` is what a lib/<game>.mjs exports. Returns { problems, look, facts }. */
export async function check(game, { decisions = 1500, crowd = "busy" } = {}) {
  const problems = [], look = [], facts = {};
  for (const name of ["Practice", "SENSES", "ACTIONS", "EXTRA", "SCORE"]) if (!game[name]) problems.push(`it does not export ${name}`);
  if (problems.length) return { problems, look, facts };
  const { Practice, SENSES, ACTIONS, EXTRA, SCORE } = game;
  for (const [what, names] of [["SENSES", SENSES], ["ACTIONS", ACTIONS], ["EXTRA", EXTRA]]) if (new Set(names).size !== names.length) problems.push(`${what} has the same name twice`);
  if (!EXTRA.includes(SCORE)) problems.push(`SCORE is "${SCORE}", which is not in EXTRA`);

  const make = async (seed) => { const p = new Practice(seed, { crowd }); await p.ready?.(); return p; };
  /** Plays and writes down everything the trainer would get. */
  const play = async (p, move, n) => {
    const rows = [], ends = [], out = new Float32Array(SENSES.length);
    for (let i = 0; i < n; i++) {
      const { reward, ended } = p.step(move(i));
      if (ended) { ends.push({ at: i, extra: Float32Array.from(p.extra) }); p.begin(); }
      p.me.sense(out.fill(NaN));
      rows.push({ reward, ended, senses: Float32Array.from(out) });
    }
    return { rows, ends };
  };
  const moves = (seed) => { const r = dice(seed); let held = ACTIONS.map(() => 0); return (i) => (i % 5 === 0 ? (held = ACTIONS.map(() => r() * 3 - 1.5)) : held); };

  const p = await make(7), began = performance.now(), { rows, ends } = await play(p, moves(1), decisions), took = (performance.now() - began) / 1000;
  facts.senses = SENSES.length; facts.actions = ACTIONS.length;
  facts.decisions_a_second = Math.round(decisions / took);
  facts.tries_finished = ends.length;

  const bad = new Set(), wild = new Set(), still = new Set(SENSES);
  for (const { senses } of rows) senses.forEach((v, i) => {
    if (!Number.isFinite(v)) bad.add(SENSES[i]);
    if (Math.abs(v) > 20) wild.add(SENSES[i]);
    if (v !== rows[0].senses[i]) still.delete(SENSES[i]);
  });
  const some = (set) => [...set].slice(0, 8).join(", ") + (set.size > 8 ? ` and ${set.size - 8} more` : "");
  if (bad.size) problems.push(`senses that are not numbers, or were never filled in: ${some(bad)}`);
  if (wild.size) look.push(`senses beyond 20, which hide small changes: ${some(wild)}`);
  if (still.size) look.push(`senses that never changed with random play: ${some(still)}`);
  if (rows.some((r) => !Number.isFinite(r.reward))) problems.push("a reward was not a number");
  if (rows.every((r) => r.reward === rows[0].reward)) problems.push("the reward never changed, so there is nothing to learn from");
  if (rows.some((r) => Math.abs(r.reward) > 20)) look.push("a reward beyond 20. About -5 to 5 learns best");
  if (rows.some((r) => r.ended !== 0 && r.ended !== 1)) problems.push("ended has to be 0 or 1");
  if (!ends.length) problems.push(`no try ended in ${decisions} decisions. Give each try a time limit`);
  if (ends.some((e) => !e.extra.every(Number.isFinite))) problems.push("something in extra was not a number");

  const same = (a, b) => a.rows.every((r, i) => r.reward === b.rows[i].reward && r.senses.every((v, k) => Object.is(v, b.rows[i].senses[k])));
  const [a, b, c, d] = [await make(21), await make(21), await make(21), await make(22)], n = Math.min(300, decisions);
  const first = await play(a, moves(2), n);
  if (!same(first, await play(b, moves(2), n))) look.push("the same seed did not give the same game. Something uses real time or Math.random()");
  if (same(first, await play(c, () => ACTIONS.map(() => 1), n))) problems.push("other moves gave exactly the same game, so the actions do nothing");
  if (same(first, await play(d, moves(2), n))) look.push("another seed gave exactly the same game, so there is no variety to learn from");
  return { problems, look, facts };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const name = process.argv[2] ?? "starter", { problems, look, facts } = await check(await import(`./lib/${name}.mjs`));
  console.log(`${name}: ` + Object.entries(facts).map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`).join(", "));
  for (const l of look) console.log("Look at:", l);
  for (const l of problems) console.log("PROBLEM:", l);
  console.log(problems.length ? "Not ready to train." : "Ready to train.");
  process.exit(problems.length ? 1 : 0);
}
