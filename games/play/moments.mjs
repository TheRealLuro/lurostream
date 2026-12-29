// What is worth talking about in a game: gifts, levels, crashes, records, close calls and quiet stretches. It only reads numbers, so
// it runs with drawing off too. The talker (workers/talker.py) turns these moments into what the streamer says.
import PRICES from "./prices.mjs";
import { PLAN } from "../events.mjs";

/** The timers of a game: [the name in its numbers, the event, "help" or "hinder"]. */
export const timersOf = (game) => [...Object.entries(PLAN[game] ?? {}).flatMap(([event, { shows }]) => (shows[0] === "on" && shows[1].startsWith("events.") ? [[shows[1].split(".")[1], event]] : [])),
  ...(game === "strimmer" ? [["ride", "Ride Mower"]] : [])].map(([id, event]) => [id, event, PRICES.events[game][event].kind]);

/** How it stands, from what the player reports. `events` lists what is going on now. */
export function standing(game, facts, levels = facts.levels) {
  const on = timersOf(game).flatMap(([id, event, kind]) => {
    const e = facts.events[id], left = typeof e === "number" ? e : e?.on ? e.seconds_left : 0;
    return left > 0 ? [{ id, event, kind, left }] : [];
  });
  if (facts.jail_seconds > 0) on.push({ id: "jail", event: "Jail", kind: "hinder", left: facts.jail_seconds });
  if (facts.reset_in > 0) on.push({ id: "reset", event: PRICES.events[game]["Reset Timer"] ? "Reset Timer" : "Reset Game Timer", kind: "hinder", left: facts.reset_in });
  const run = levels ?? { ...facts.streak, streak: facts.streak.now, level: facts.level };
  return { down: facts.state === "dead", level: run.level, streak: run.streak, best: run.best, over: run.last_ended, on,
    goal: levels ? { done: levels.done, all: levels.goal, left: levels.seconds_left } : { done: facts.progress.obstacles_passed, all: facts.progress.obstacles_total, left: null } };
}

export class Moments {
  constructor(game) { Object.assign(this, { game, id: 0, clock: 0, was: null, sent: new Map(), tally: new Map(), lastBad: null, warned: false, quiet: 0, piled: false }); }
  make(what, more = {}) { return { id: ++this.id, what, ...more }; }
  /** A viewer sent something. Kept until it happens, so the streamer can react at that very moment. */
  gift(g) {
    const row = PRICES.events[this.game]?.[g.giftName], coins = g.coins ?? row?.coins ?? 1, gifts = PRICES.gifts[row?.coins] ?? [], key = `${g.username}|${g.giftName}`, times = (this.tally.get(key) ?? 0) + 1;
    this.tally.set(key, times);
    this.quiet = 0;
    return this.make("gift", { user: g.username, event: g.giftName, kind: row?.kind ?? "hinder", does: PLAN[this.game]?.[g.giftName]?.does ?? "", gift: g.sentGift ?? gifts[(this.id * 7) % Math.max(1, gifts.length)] ?? "gift", coins, count: g.count ?? 1, seconds: g.amount ?? null, times });
  }
  /** It has now happened in the game. */
  began(m) { this.sent.set(m.event, m); if (m.kind === "hinder") this.lastBad = { ...m, at: this.clock }; }
  /** Lets `dt` seconds pass. `s` is how it stands (see `standing`). Returns what just happened, the most important first. */
  step(dt, s) {
    const out = [], w = this.was;
    this.clock += dt;
    this.quiet += dt;
    this.was = s;
    if (!w) return out;
    const recent = this.lastBad && this.clock - this.lastBad.at < 8 ? { user: this.lastBad.user, event: this.lastBad.event } : null;
    const where = { level: s.level, streak: s.streak, best: s.best };
    const ended = w.streak > 0 && s.streak === 0;
    if (ended) out.push(this.make("streak over", { ...where, levels: w.streak, by: s.over?.by ?? null, record: w.streak >= w.best }));
    else if (s.down && !w.down) out.push(this.make("crash", { ...where, by: recent }));
    if (s.streak > w.streak) out.push(this.make(s.best > w.best && w.best > 0 && s.streak > 2 && (!this.told || s.streak % 5 === 0) ? "record" : "level", { ...where, close: w.goal.left !== null && w.goal.left < 5, despite: w.on.filter((e) => e.kind === "hinder").map((e) => e.event) }));
    // Something bad has worn off and the run goes on: the best moment to tease whoever sent it.
    if (!ended && !s.down) for (const e of w.on) if (e.kind === "hinder" && e.left < 1 && !s.on.some((o) => o.id === e.id)) { const by = this.sent.get(e.event); if (by) out.push(this.make("survived", { ...where, user: by.user, event: e.event })); }
    const bad = s.on.filter((e) => e.kind === "hinder");
    if (bad.length >= 4 && !this.piled) { this.piled = true; out.push(this.make("pile", { ...where, events: bad.map((e) => e.event), users: [...new Set(bad.map((e) => this.sent.get(e.event)?.user).filter(Boolean))] })); }
    else if (bad.length <= 2) this.piled = false;
    const { left, done, all } = s.goal;
    if (left !== null && s.level === w.level && left < 12 && !this.warned && done < all) { this.warned = true; if (done / all > 0.6) out.push(this.make("close", { ...where, left: Math.round(left), missing: all - done, share: done / all })); }
    if (out.some((m) => m.what === "record")) this.told = true; // every level after that is one, too, and nobody shouts "new record" ten times in a row
    if (ended) this.told = false;
    if (s.level !== w.level || ended) this.warned = false;
    if (out.length) this.quiet = 0;
    return out;
  }
}
