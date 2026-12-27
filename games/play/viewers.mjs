// Pretend viewers. They send exactly what Hype My Stream sends, through the same door, so the player can meet
// every event long before anyone is watching. The limits are the ones in the app's own command list.
const s = (gift, kind, least, most, usual) => ({ gift, kind, unit: "seconds", least, most, usual });
const n = (gift, kind, least, most, usual) => ({ gift, kind, unit: "amount", least, most, usual });
const one = (gift, kind) => ({ gift, kind, unit: "none" });

/** For the list of a new game: an event that lasts, one that comes in an amount, and one that just happens. `usual` is what most people send. */
export { s as lasting, n as counted, one as single };

export const EVENTS = {
  dropper: [
    s("Slow Down", "help", 3, 60, 10), s("Freeze Obstacles", "help", 3, 30, 8), s("Extra Leeway", "help", 5, 60, 15),
    n("Shield", "help", 1, 5, 1), one("Next Level", "help"), one("Reset Save", "help"),
    s("Speed Up", "hinder", 3, 60, 10), s("Black Fog", "hinder", 3, 30, 8), s("Blur", "hinder", 2, 30, 6), n("Push", "hinder", 1, 3, 2),
    s("Flip Controls", "hinder", 3, 30, 8), s("Spin Obstacles Faster", "hinder", 3, 40, 10), s("Wobble Camera", "hinder", 3, 30, 8),
    one("Previous Level", "hinder"), one("Restart Level", "hinder"), one("Restart Game", "hinder"), s("Reset Timer", "hinder", 5, 300, 30),
  ],
  strimmer: [
    n("Remove Grass", "help", 1, 1000, 10), s("Ride Mower", "help", 1, 3600, 12), s("Wider Blade", "help", 1, 3600, 7), s("Triple Strimmer", "help", 1, 3600, 7),
    s("Speed Boost", "help", 1, 3600, 7), n("Robot Mower", "help", 1, 1000, 4), n("Groundskeeper", "help", 1, 1000, 5), n("Balloon Drop", "help", 1, 1000, 20),
    n("Flamethrower", "help", 1, 1000, 8), n("Crop Duster", "help", 1, 1000, 15), n("Lawn Roller", "help", 1, 1000, 30), n("Scythe Sweep", "help", 1, 1000, 15),
    n("Golf Ball Rain", "help", 1, 1000, 12), n("Combine Harvester", "help", 1, 1000, 30), n("Tornado", "help", 1, 1000, 20), s("Remove Jail Time", "help", 1, 3600, 5),
    one("Remove From Jail", "help"), one("Reset Game Save", "help"),
    n("Add Grass", "hinder", 1, 1000, 10), s("Slow Player", "hinder", 1, 3600, 7), s("Stall Engine", "hinder", 1, 3600, 4), n("Sprinklers", "hinder", 1, 1000, 12),
    n("Rain Shower", "hinder", 1, 1000, 20), n("Seed Drop", "hinder", 1, 1000, 15), s("Regrow Trail", "hinder", 1, 3600, 7), s("Upside Down", "hinder", 1, 3600, 5),
    s("Spin Screen", "hinder", 1, 3600, 5), one("Teleport", "hinder"), s("Narrow Blade", "hinder", 1, 3600, 7), s("Reverse Controls", "hinder", 1, 3600, 5),
    s("Tall Grass", "hinder", 1, 3600, 7), s("Fog Bank", "hinder", 1, 3600, 7), n("Fertiliser Truck", "hinder", 1, 1000, 40), n("Meteor Garden", "hinder", 1, 1000, 21),
    s("Jail", "hinder", 1, 3600, 10), s("Reset Game Timer", "hinder", 1, 3600, 30), one("Reset Game", "hinder"),
  ],
  "leaf-blower": [
    n("Remove Leaves", "help", 1, 5000, 10), s("Bigger Blower", "help", 1, 3600, 7), s("Leaf Vacuum", "help", 1, 3600, 7), s("Faster Shredder", "help", 1, 3600, 7),
    s("Leaf Magnet", "help", 1, 3600, 6), s("Speed Boost", "help", 1, 3600, 7), n("Gardener", "help", 1, 5000, 8), n("Robot Vacuum", "help", 1, 5000, 6),
    n("Street Sweeper", "help", 1, 5000, 25), s("Flamethrower", "help", 1, 3600, 7), s("Extra Shredder", "help", 1, 3600, 15), s("Remove Jail Time", "help", 1, 3600, 5),
    one("Remove From Jail", "help"), one("Reset Game Save", "help"),
    n("Add Leaves", "hinder", 1, 5000, 10), n("Shake Trees", "hinder", 1, 100, 30), n("Grow Tree", "hinder", 1, 5000, 15), n("Leaf Truck", "hinder", 1, 5000, 30),
    n("Leaf Plane", "hinder", 1, 5000, 20), n("Balloon Drop", "hinder", 1, 5000, 20), n("Giant Leaf", "hinder", 1, 5000, 15), n("Leaf Fountain", "hinder", 1, 5000, 20),
    n("Leaf Cannon", "hinder", 1, 5000, 18), n("Exploding Pumpkin", "hinder", 1, 5000, 15), n("Leaf Monster", "hinder", 1, 5000, 10), s("Leaf Tornado", "hinder", 1, 3600, 6),
    s("Dog", "hinder", 1, 3600, 6), s("Reverse Blower", "hinder", 1, 3600, 7), s("Wind Gust", "hinder", 1, 3600, 6), n("Jam Shredders", "hinder", 1, 100, 20),
    one("Move Shredder", "hinder"), s("Stall Blower", "hinder", 1, 3600, 4), s("Smaller Blower", "hinder", 1, 3600, 7), s("Rain", "hinder", 1, 3600, 7),
    s("Slow Player", "hinder", 1, 3600, 7), s("Reverse Controls", "hinder", 1, 3600, 5), s("Upside Down", "hinder", 1, 3600, 5), s("Spin Screen", "hinder", 1, 3600, 5),
    one("Teleport", "hinder"), s("Fog Bank", "hinder", 1, 3600, 7), s("Jail", "hinder", 1, 3600, 10), s("Reset Game Timer", "hinder", 1, 3600, 30), one("Reset Game", "hinder"),
  ],
};

/**
 * Average seconds between donations. "raid" is far busier than a real chat, so a real one feels easy. "storm" is
 * the worst there can be: nearly everyone is a troll with a full purse, and the bad events never stop.
 */
export const CROWDS = { none: 0, quiet: 20, normal: 8, busy: 3, raid: 1.2, storm: 0.9 };
/**
 * The ten steps a player climbs in training. From 1 to 7 donations go from about one every 40 seconds to one every 3; step 5 is close to a
 * normal chat. From 8 to 10 events pile up: up to 4, 7 and then 10 of them are kept running at once, picked so that a player can still fight
 * back. Nearly all of them make it harder: only one in five may help, and shields are scarce, because a steady supply makes any crash harmless.
 */
export const STEPS = 10;
const PILES = { 8: 4, 9: 7, 10: 10 };
function kindOf(crowd) {
  if (crowd in CROWDS) return { gap: CROWDS[crowd], nasty: crowd === "storm" ? 1 : 0, pile: 0 };
  const step = Number(crowd);
  if (!(step >= 1 && step <= STEPS)) throw new Error(`there is no crowd called "${crowd}". Use ${Object.keys(CROWDS).join(", ")}, or a step from 1 to ${STEPS}`);
  return { gap: 40 * (CROWDS.busy / 40) ** ((step - 1) / 6), nasty: 0, pile: PILES[step] ?? 0 };
}
/** Is this a crowd for practice, which differs from try to try? */
export const varies = (crowd) => crowd === "mixed" || String(crowd).startsWith("upto");
/**
 * The crowd for one try. "upto4" is practice at step 4: mostly that step, some of all the easier ones so nothing is forgotten, and now
 * and then a look at the next. "mixed" draws from `mix`, a list of [crowd, share]. Anything else is used as it is.
 */
export function crowdFor(crowd, random, mix) {
  if (!varies(crowd)) return crowd;
  let at = random();
  if (crowd === "mixed") {
    for (const [name, share] of mix) if ((at -= share) <= 0) return name;
    return mix.at(-1)[0];
  }
  const top = Math.max(1, Math.min(STEPS, Number(crowd.slice(4))));
  if (at < 0.1) return Math.min(STEPS, top + 1);
  if (at < 0.4) return Math.floor(random() * top) || "none";
  return top;
}
const NAMES = ["pixelpanda", "moth_king", "sofa_goblin", "nightbus", "toast99", "zuzu", "cableguy", "lil_static", "bento", "raincheck", "ghostfry", "marblecat"];
/** These stop or restart the game rather than test how it is played, so they come less often. */
const RARE = new Set(["Next Level", "Previous Level", "Restart Level", "Restart Game", "Reset Timer", "Reset Save", "Reset Game", "Reset Game Timer", "Reset Game Save", "Jail", "Teleport"]);
/** Nobody can fight back against these, so they are never part of a pile-up: they stop, restart or skip the game, or switch the player's machine off. */
const UNFAIR = new Set([...RARE, "Stall Engine", "Stall Blower"]);
/** These undo each other: the longer one keeps the difference. The players' own code does that in the games, see cancelOut. */
const PAIRS = [["Slow Down", "Speed Up"], ["Freeze Obstacles", "Spin Obstacles Faster"], ["Speed Boost", "Slow Player"], ["Wider Blade", "Narrow Blade"], ["Bigger Blower", "Smaller Blower"]];
const OPPOSITE = Object.fromEntries(PAIRS.flatMap(([a, b]) => [[a, b], [b, a]]));
/** About how long an event that comes in an amount keeps a player busy, in seconds. */
const LASTS = 6;

/**
 * A crowd of people who donate. Each one has a side and a purse: trolls pile on when it is going well or when
 * something bad is already running, helpers step in when it is going badly, and a few big spenders send large
 * or repeated gifts. Now and then one donation sets off a burst of others.
 */
export class Viewers {
  /** `skip` leaves events out by name. `events` is the list of a game that is not in EVENTS. `random` makes the same crowd every time for the same seed. */
  constructor(game, { crowd = "normal", random = Math.random, skip = [], events: own = EVENTS[game] } = {}) {
    const events = own.filter((e) => !skip.includes(e.gift));
    this.byKind = { help: events.filter((e) => e.kind === "help"), hinder: events.filter((e) => e.kind === "hinder") };
    this.random = random;
    const { gap, nasty, pile } = kindOf(crowd);
    this.gap = gap;
    this.nasty = nasty;
    this.pile = pile;
    this.running = new Map(); // in a pile-up: what is going on, and when it ends
    this.clock = 0;
    this.relief = 10 + random() * 20; // when the next shield or undoing event may come
    this.people = NAMES.map((name) => {
      const troll = 0.15 + random() * 0.7;
      return { name, troll: troll + (0.9 - troll) * nasty, purse: random() < 0.2 + 0.8 * nasty ? 3 : random() < 0.5 ? 1.5 : 1 };
    });
    this.sent = 0;
    this.burst = 0;
    this.next = pile ? 0 : this.pause();
  }
  pause() {
    const { gap } = this;
    if (!gap) return Infinity;
    if (this.burst > 0) { this.burst--; return 0.1 + this.random() * 0.6; }
    return -Math.log(1 - this.random() * 0.999) * gap;
  }
  pick(kind) {
    const from = this.byKind[kind];
    for (;;) {
      const e = from[Math.floor(this.random() * from.length)];
      if (!RARE.has(e.gift) || this.random() < 0.2) return e;
    }
  }
  /** One donation as the app would send it. `mood` runs from -1 (going badly) to 1 (going well). */
  donate(mood = 0) {
    const who = this.people[Math.floor(this.random() * this.people.length)];
    return this.gift(this.pick(this.random() < who.troll + mood * 0.25 ? "hinder" : "help"), who);
  }
  gift(e, who = this.people[0]) {
    const often = 0.1 * who.purse, big = this.random() < often + (0.7 - often) * this.nasty;
    const out = { type: "gift", username: who.name, giftName: e.gift, count: big && this.random() < 0.5 ? 2 + Math.floor(this.random() * 3) : 1 };
    if (e.unit !== "none") {
      const size = big ? who.purse * (1 + this.random()) : this.random() < 0.7 ? 1 : 0.4 + this.random();
      out.amount = Math.max(e.least, Math.min(e.most, Math.round(e.usual * size)));
    }
    return out;
  }
  /** Lets `dt` seconds pass and returns the donations that came in. */
  wait(dt, mood = 0) {
    if (this.pile) return this.pileUp(dt);
    const out = [];
    for (this.next -= dt; this.next <= 0; this.next += this.pause()) {
      out.push(this.donate(mood));
      this.sent++;
      if (this.burst === 0 && this.random() < 0.08) this.burst = 2 + Math.floor(this.random() * 4);
    }
    return out;
  }
  /** Keeps up to `pile` different events running. As soon as one ends, somebody sends another. */
  pileUp(dt) {
    this.clock += dt;
    for (const [gift, ends] of this.running) if (ends <= this.clock) this.running.delete(gift);
    const out = [];
    for (this.next -= dt; this.next <= 0 && this.running.size < this.pile; this.next += this.clock < 1 ? 0.05 : 0.1 + this.random() * 0.4) {
      // A shield, or an event that undoes a running one, comes only now and then. Otherwise nothing would be left of the trouble.
      const scarce = (e) => e.gift === "Shield" || this.running.has(OPPOSITE[e.gift]);
      const free = (kind) => this.byKind[kind].filter((e) => !UNFAIR.has(e.gift) && !this.running.has(e.gift) && (this.clock >= this.relief || !scarce(e)));
      const helping = this.byKind.help.filter((e) => this.running.has(e.gift)).length < Math.max(1, Math.floor(this.pile / 5));
      const who = this.people[Math.floor(this.random() * this.people.length)], hinder = free("hinder"), help = helping ? free("help") : [];
      const from = (this.random() < 0.8 && hinder.length) || !help.length ? hinder : help;
      if (!from.length) break;
      const e = from[Math.floor(this.random() * from.length)], out1 = { type: "gift", username: who.name, giftName: e.gift, count: 1 };
      if (e.unit !== "none") out1.amount = Math.max(e.least, Math.min(e.most, Math.round(e.usual * (e.unit === "seconds" ? 1 + this.random() : 1))));
      if (scarce(e)) this.relief = this.clock + 20 + this.random() * 20;
      const foe = OPPOSITE[e.gift], more = (e.unit === "seconds" ? out1.amount : LASTS) - Math.max(0, (this.running.get(foe) ?? 0) - this.clock);
      this.running.delete(foe);
      if (more > 0) this.running.set(e.gift, this.clock + more); else if (more < 0) this.running.set(foe, this.clock - more);
      this.sent++;
      out.push(out1);
    }
    this.next = Math.max(this.next, 0);
    return out;
  }
}
