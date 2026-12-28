// Shows the hub what the practice games are doing: a small picture of every game, a few times a second. Nothing is worked out unless the
// hub is looking. While its Games screen is open it keeps data/games/live.port fresh, and the pictures go to that port on this PC.
import dgram from "node:dgram";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HOME = process.env.GAMES_DATA ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../data/games");
const EVERY = 200, LOOK = 1000; // milliseconds
const PART = 24; // games in one message, which must stay under 64 KB

export class Live {
  constructor(game, seed, games) {
    Object.assign(this, { game, seed, games, port: 0, next: 0, look: 0, recent: games.map(() => null), heard: games.map(() => 0) });
    if (!games[0]?.view) return void (this.next = Infinity);
    this.door = dgram.createSocket("udp4");
    this.door.on("error", () => {}); // the hub was closed a moment ago
    this.door.unref();
  }
  /** What became of the last try of game `i`. It stays on its picture for a moment. */
  ended(i, result) { this.recent[i] = { result, at: performance.now() }; }
  tick() {
    const now = performance.now();
    if (now < this.next) return;
    this.next = now + EVERY;
    if (now >= this.look) {
      this.look = now + LOOK;
      try { const f = path.join(HOME, "live.port"); this.port = Date.now() - fs.statSync(f).mtimeMs < 4000 ? Number(fs.readFileSync(f, "utf8")) : 0; } catch { this.port = 0; }
    }
    if (!(this.port > 0 && this.port < 65536)) return;
    const views = this.games.map((g, i) => {
      const v = g.view(), last = this.recent[i], just = last && now - last.at < 900 ? last.result : "";
      const said = (g.viewers?.said ?? []).filter(([n]) => n > this.heard[i]);
      if (said.length) this.heard[i] = said.at(-1)[0];
      return { ...v, cells: Buffer.from(v.cells).toString("base64"), just, said };
    });
    for (let from = 0; from < views.length; from += PART)
      this.door.send(JSON.stringify({ game: this.game, seed: this.seed, from, of: views.length, views: views.slice(from, from + PART) }), this.port, "127.0.0.1");
  }
}
/** The names of the events that are on, as the hub shows them: "slow_down" and "slowDown" become "Slow down". */
export const named = (id) => { const t = id.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase(); return t[0].toUpperCase() + t.slice(1); };
