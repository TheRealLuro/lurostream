// Pretend viewers. They send exactly what Hype My Stream sends, through the same door, so the player can meet
// every event long before anyone is watching. The limits are the ones in the app's own command list.
import PRICES from "./prices.mjs";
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
 * The ten steps a player climbs in training: from about one donation every 40 seconds to one every 3. Events pile up only by chance,
 * as in a real chat. From step RUSHES on, one donation in a hundred sets off a rush, where many people donate at the same moment.
 * "pile4" to "pile10" are for tests: they keep that many events running all the time, which no real chat does.
 */
export const STEPS = 10;
const RUSHES = 5;
/**
 * Some viewers want the player to lose, and more of them the busier it gets: one in ten at step 1, six in ten at step 10. They have found
 * out which gifts hurt. Now and then one of them attacks: the same gift again and again for 8 to 25 seconds.
 */
export const trollsAt = (step) => 0.1 + (0.5 * (step - 1)) / (STEPS - 1);
/** The chance that a donation is followed by an attack: about one in 17 minutes at step 4, one in 3 minutes at step 8 and one in 90 seconds at step 10. */
const attacksAt = (step) => 0.005 * step;
/** Average seconds between donations at a step. */
export const gapAt = (step) => 40 * (CROWDS.busy / 40) ** ((step - 1) / (STEPS - 1));
/**
 * Out of 100 gifts, how many cost 1 coin, 5 coins and so on. TikTok does not publish this, so it is an estimate: cheap gifts come all the
 * time and dear ones hardly ever. With these shares a typical live, which earns about 7,400 coins an hour, gets a gift every 15 seconds or so.
 */
const SHARE = Object.entries(PRICES.share).map(([coins, share]) => [Number(coins), share]);
const shareOf = (coins) => SHARE.findLast(([c]) => c <= coins)[1];
/**
 * A crowd is a name from CROWDS, a step or a pile, and after it come the streamer's own choices: how many events may run at once, and the
 * events whose price in coins differs from prices.mjs, where 0 is off. "7:4:Push=0,Blur=99" is step 7, at most 4 at once, no Push, and Blur for 99 coins.
 */
function kindOf(crowd) {
  const [name, most, changes = ""] = String(crowd).split(":"), coins = new Map();
  for (const c of changes.split(",").filter(Boolean)) {
    const [gift, price] = c.split("=");
    if (!(Number(price) >= 0)) throw new Error(`"${c}" should look like Push=99, where 0 turns it off`);
    coins.set(gift, Number(price));
  }
  const o = { gap: 0, trolls: 0, attacks: 0, nasty: 0, pile: 0, rushes: false, byCoins: false, most: most ? Math.max(1, Math.min(10, Number(most) || 10)) : 10, coins };
  if (name in CROWDS) return { ...o, gap: CROWDS[name], nasty: name === "storm" ? 1 : 0, most: most ? o.most : Infinity };
  const pile = /^pile(\d+)$/.exec(name), step = Number(name);
  if (pile) return { ...o, pile: Math.min(10, Number(pile[1])) };
  if (!(step >= 1 && step <= STEPS)) throw new Error(`there is no crowd called "${name}". Use ${Object.keys(CROWDS).join(", ")}, pile4 to pile10, or a step from 1 to ${STEPS}`);
  return { ...o, byCoins: true, trolls: trollsAt(step), attacks: attacksAt(step), gap: gapAt(step) * (1.28 + 0.035 * step), rushes: step >= RUSHES };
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
  const [name, ...choices] = crowd.split(":"), top = Math.max(1, Math.min(STEPS, Number(name.slice(4))));
  const step = at < 0.1 ? Math.min(STEPS, top + 1) : at < 0.4 ? Math.floor(random() * top) || "none" : top;
  return step === "none" ? step : [step, ...choices].join(":");
}
const NAMES = ["pixelpanda", "moth_king", "sofa_goblin", "nightbus", "toast99", "zuzu", "cableguy", "lil_static", "bento", "raincheck", "ghostfry", "marblecat"];
/** Nobody can fight back against these, so they are never part of a pile-up or a rush: they stop, restart or skip the game, or switch the player's machine off. */
const UNFAIR = new Set(["Next Level", "Previous Level", "Restart Level", "Restart Game", "Reset Timer", "Reset Save", "Reset Game", "Reset Game Timer", "Reset Game Save", "Jail", "Teleport", "Stall Engine", "Stall Blower"]);
/** These undo each other: the longer one keeps the difference. The players' own code does that in the games, see cancelOut. */
const PAIRS = [["Slow Down", "Speed Up"], ["Freeze Obstacles", "Spin Obstacles Faster"], ["Speed Boost", "Slow Player"], ["Wider Blade", "Narrow Blade"], ["Bigger Blower", "Smaller Blower"]];
const OPPOSITE = Object.fromEntries(PAIRS.flatMap(([a, b]) => [[a, b], [b, a]]));
/** About how long an event that comes in an amount keeps a player busy, in seconds. */
const LASTS = 6;
let told = 0;

/**
 * A crowd of people who donate. Each one has a side and a purse: trolls pile on when it is going well or when
 * something bad is already running, helpers step in when it is going badly, and a few big spenders send large
 * or repeated gifts. Now and then one donation sets off a burst of others. At the numbered steps, as on a real
 * stream, a viewer only picks a gift: its coins and chance decide what happens. Trolls there pick the gifts that mostly do harm.
 */
export class Viewers {
  /** `skip` leaves events out by name. `events` is the list of a game that is not in EVENTS. `random` makes the same crowd every time for the same seed. */
  constructor(game, { crowd = "normal", random = Math.random, skip = [], events: own = EVENTS[game] } = {}) {
    const { gap, nasty, pile, rushes, most, coins, byCoins, trolls, attacks } = kindOf(crowd), price = (e) => coins.get(e.gift) ?? PRICES.events[game]?.[e.gift]?.coins ?? 1;
    const events = own.filter((e) => !skip.includes(e.gift) && price(e) > 0), rivals = (e) => events.filter((o) => shareOf(price(o)) === shareOf(price(e))).length;
    this.weight = new Map(events.map((e) => [e.gift, shareOf(price(e)) / rivals(e)])); // events at the same price share its gifts
    this.byKind = { any: events, help: events.filter((e) => e.kind === "help"), hinder: events.filter((e) => e.kind === "hinder") };
    this.rows = new Map(); // the events at each price
    for (const e of events) { const c = SHARE.findLast(([c]) => c <= price(e))[0]; this.rows.set(c, [...(this.rows.get(c) ?? []), e]); }
    this.price = price;
    this.said = []; // the last few gifts, for the hub to show
    this.trolls = trolls;
    this.attacks = attacks;
    this.attack = { row: [], who: null, until: 0 };
    this.random = random;
    this.gap = gap;
    this.coins = byCoins; // people pick a gift, its coins pick the row, and chance picks the event
    this.nasty = nasty;
    this.pile = pile;
    this.rushes = rushes;
    this.most = most;
    this.rush = { size: 0, until: 0 }; // many people donating at the same moment
    this.running = new Map(); // what is going on, and when it ends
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
  /** One event of a kind, cheap ones far more often than dear ones. Nothing if there is none left to pick. */
  pick(kind, fits = () => true) {
    const from = this.byKind[kind].filter(fits);
    let at = this.random() * from.reduce((sum, e) => sum + this.weight.get(e.gift), 0);
    for (const e of from) if ((at -= this.weight.get(e.gift)) <= 0) return e;
    return from.at(-1);
  }
  /** The row of events a troll pays for: one where most do harm. In an attack they spend more, but not on what nobody can fight back against. */
  worst(attack = false) {
    const from = [];
    for (const [coins, row] of this.rows) {
      const events = attack ? row.filter((e) => !UNFAIR.has(e.gift)) : row, harm = events.filter((e) => e.kind === "hinder").length / row.length;
      if (harm >= (attack ? 0.5 : 0.01)) from.push([events, shareOf(coins) * harm ** 2 * (attack ? Math.sqrt(coins) : 1)]);
    }
    let at = this.random() * from.reduce((sum, [, w]) => sum + w, 0);
    for (const [events, w] of from) if ((at -= w) <= 0) return events;
    return from.at(-1)?.[0] ?? [];
  }
  /** One donation as the app would send it. `mood` runs from -1 (going badly) to 1 (going well). */
  donate(mood = 0) {
    const who = this.people[Math.floor(this.random() * this.people.length)];
    if (this.coins) {
      const row = this.random() < this.trolls * (1 + 0.3 * mood) ? this.worst() : [], e = row.length ? row[Math.floor(this.random() * row.length)] : this.pick("any");
      return e && this.gift(e, who);
    }
    const troll = this.random() < who.troll + mood * 0.25;
    const e = this.pick(troll ? "hinder" : "help") ?? this.pick(troll ? "help" : "hinder");
    return e && this.gift(e, who);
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
    this.clock += dt;
    for (const [gift, ends] of this.running) if (ends <= this.clock) this.running.delete(gift);
    for (this.next -= dt; this.next <= 0; this.next += this.clock < this.rush.until ? 0.1 + this.random() * 0.4 : this.clock < this.attack.until ? 1 + this.random() * 2.5 : this.pause()) {
      const { rush, attack } = this, rushing = this.clock < rush.until, attacking = !rushing && this.clock < attack.until, room = Math.min(this.most, rushing ? rush.size : Infinity);
      let g;
      if (rushing) {
        const e = this.pick("any", (e) => !UNFAIR.has(e.gift) && !this.running.has(e.gift));
        g = e && this.gift(e, this.people[Math.floor(this.random() * this.people.length)]);
      } else g = attacking ? this.gift(attack.row[Math.floor(this.random() * attack.row.length)], attack.who) : this.donate(mood);
      // With as many events going on as the streamer allows, the next one waits its turn.
      if (!g || !this.fits(g, room)) { this.next = 0.3; break; }
      this.note(g);
      this.tell(g);
      out.push(g);
      this.sent++;
      if (rushing || attacking) continue;
      if (this.random() < this.attacks * (1 + mood)) {
        const row = this.worst(true);
        if (row.length) { this.attack = { row, who: this.people[Math.floor(this.random() * this.people.length)], until: this.clock + 8 + this.random() * 17 }; continue; }
      }
      if (this.burst === 0 && this.random() < 0.08) this.burst = 2 + Math.floor(this.random() * 4);
      if (this.rushes && this.random() < 0.01) this.rush = { size: 3 + Math.floor(this.random() * 8), until: this.clock + 6 + this.random() * 8 };
    }
    return out;
  }
  /** Remembers who sent what: [number, viewer, TikTok gift, coins, event, 1 if it does harm]. */
  tell(g) {
    const e = this.byKind.any.find((e) => e.gift === g.giftName), coins = this.price(e), gifts = PRICES.gifts[coins] ?? ["gift"];
    this.said = [...this.said.slice(-2), [++told, g.username, gifts[told % gifts.length], coins, g.giftName, e.kind === "hinder" ? 1 : 0]];
  }
  /** Is there room for one more? An event that is on already, or that undoes one, always fits. */
  fits(g, room = this.most) { return this.running.size < room || this.running.has(g.giftName) || this.running.has(OPPOSITE[g.giftName]); }
  /** Keeps track of what is going on. The same event twice adds up, and opposite ones cancel out. */
  note(g) {
    const e = [...this.byKind.help, ...this.byKind.hinder].find((e) => e.gift === g.giftName);
    if (!e) return;
    const foe = OPPOSITE[e.gift], left = (gift) => Math.max(0, (this.running.get(gift) ?? 0) - this.clock);
    const more = (e.unit === "seconds" ? (g.amount ?? e.usual) : LASTS) * g.count + left(e.gift) - left(foe);
    this.running.delete(foe); this.running.delete(e.gift);
    if (more > 0) this.running.set(e.gift, this.clock + more); else if (more < 0) this.running.set(foe, this.clock - more);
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
      this.tell(out1);
      out.push(out1);
    }
    this.next = Math.max(this.next, 0);
    return out;
  }
}
