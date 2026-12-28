// Many practice games in one process, for the trainer. First a line of JSON that says what the numbers mean, then
// raw float32: actions come in on stdin, and for each game its senses, reward, ended and extras go out on stdout.
// Any lib/<game>.mjs that exports those five names can be trained: see docs/TRAINING.md.
// A game that ends starts again at once, so the senses that go out are always the ones to act on next.
import { Live } from "./live.mjs";

const [game, count, seed, crowd] = [process.argv[2], Number(process.argv[3] ?? 32), Number(process.argv[4] ?? 1), process.argv[5] ?? "mixed"];
const { Practice, SENSES, ACTIONS, EXTRA, SCORE } = await import(`./lib/${game}.mjs`);
const games = [];
for (let i = 0; i < count; i++) { games.push(new Practice(seed * 1000 + i, { crowd, share: 8 })); await new Promise((r) => setTimeout(r)); }
for (const g of games) await g.ready?.();
const S = SENSES.length, A = ACTIONS.length, W = S + 2 + EXTRA.length;
const out = new Float32Array(count * W), bytes = Buffer.from(out.buffer), need = count * A * 4;

function report(i, reward, ended, extra) {
  games[i].me.sense(out.subarray(i * W, i * W + S));
  out[i * W + S] = reward;
  out[i * W + S + 1] = ended;
  out.set(extra, i * W + S + 2);
}
const send = () => process.stdout.write(Buffer.from(bytes));
process.stdout.write(JSON.stringify({ game, count, senses: SENSES, actions: ACTIONS, extra: EXTRA, score: SCORE }) + "\n");
for (let i = 0; i < count; i++) report(i, 0, 0, games[i].extra);
send();

const live = new Live(game, seed, games);
let held = Buffer.alloc(0);
process.stdin.on("data", (d) => {
  held = held.length ? Buffer.concat([held, d]) : d;
  while (held.length >= need) {
    const actions = new Float32Array(new Uint8Array(held.subarray(0, need)).buffer);
    held = held.subarray(need);
    for (let i = 0; i < count; i++) {
      const g = games[i], { reward, ended } = g.step(actions.subarray(i * A, i * A + A)), extra = Float32Array.from(g.extra);
      if (ended) { live.ended(i, g.result?.() ?? ""); g.begin(); }
      report(i, reward, ended, extra);
    }
    send();
    live.tick();
  }
});
process.stdin.on("end", () => process.exit(0));
