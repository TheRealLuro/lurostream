// Viewers send whatever gift they like, and its price in coins decides what happens in the game. Hype My Stream sends every gift here with
// a webhook for "any gift", but only its name and number, so the coins are looked up in the app's own list.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import PRICES from "./play/prices.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url)), LIST = JSON.parse(fs.readFileSync(path.join(HERE, "gifts.json"), "utf8"));
/** What was set in the hub, or nothing. */
export function chosen(file = path.join(HERE, "../data/games/events.json")) { try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch { return {}; } }

/** The price of a gift. One that is newer than the list counts as the cheapest, so that nobody can get a big event for a small gift. */
export const coinsOf = ({ giftId, giftName }) => LIST.ids[String(giftId ?? "")] ?? LIST.names[String(giftName ?? "").toLowerCase()] ?? 1;
const RESCUE = /^Remove .*Jail|Save$/; // does nothing unless somebody is in jail or a reset is counting down
/** Every price with its events, the cheapest first. */
function rowsOf(game, changes = {}) {
  const rows = new Map();
  for (const [event, { coins: usual }] of Object.entries(PRICES.events[game] ?? {})) { const price = changes[event] ?? usual; if (price > 0) rows.set(price, [...(rows.get(price) ?? []), event]); }
  return [...rows].sort((a, b) => a[0] - b[0]).map(([price, events]) => [price, events.sort((a, b) => RESCUE.test(a) - RESCUE.test(b))]);
}
/** What a gift does: one event from the dearest row it can pay for. The best known gifts of a price each have an event of their own, any other is picked by chance. Nothing if every event is off or costs more. */
export function eventFor(game, coins, changes = {}, random = Math.random, gift = "") {
  const [price, row] = rowsOf(game, changes).filter(([p]) => p <= coins).at(-1) ?? [];
  if (!row) return null;
  const own = (PRICES.gifts[price] ?? []).findIndex((g) => g.toLowerCase() === String(gift ?? "").toLowerCase());
  return row[own] ?? row[Math.floor(random() * row.length)];
}
/** The list for the streamer: which gift does what in a game, with what each event does. */
export const giftList = (game, changes = {}) => rowsOf(game, changes).flatMap(([coins, events]) => events.map((event, i) => ({ coins, gift: PRICES.gifts[coins]?.[i] ?? null, event, kind: PRICES.events[game][event].kind })));
/** Remembers what was delivered, because the app sends again when it gets no answer in time. */
export class Once {
  seen = new Set();
  first(id) {
    if (!id) return true;
    if (this.seen.has(id)) return false;
    this.seen.add(id);
    if (this.seen.size > 5000) this.seen.delete(this.seen.values().next().value);
    return true;
  }
}
