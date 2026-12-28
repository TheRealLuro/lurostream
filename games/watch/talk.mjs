// The game's side of the talking. When a talker (workers/talker.py) listens, a gift waits until its reaction is ready, so the event and
// the voice come together. Viewers see a stream seconds late anyway, so they cannot notice the wait. Without a talker nothing waits.
import { Moments, standing } from "/_play/moments.mjs";
const HOLD = 5; // seconds a gift waits at most, so a talker that hangs can never stop the game

export function talk(page, game, me, levels, happened = () => {}, caption = () => {}, moment = () => {}) {
  const moments = new Moments(game), held = new Map();
  let clock = 0, since = 0, listening = false, line = Promise.resolve();
  // One after another, so they arrive in the order in which they happened.
  const tell = (m) => { if (listening) line = line.then(() => fetch("/_moments", { method: "POST", body: JSON.stringify(m) })).catch(() => {}); };
  const now = () => standing(game, me.facts(), levels?.facts());
  const happen = ({ g, m }) => { held.delete(m.id); moments.began(m); page.live(g); happened(m); };
  return {
    held, now,
    enter(g) {
      const m = moments.gift(g);
      if (!listening) return happen({ g, m });
      held.set(m.id, { g, m, until: clock + HOLD });
      const { level, streak, best, goal } = now();
      tell({ ...m, level, streak, best, goal });
    },
    hear(d) {
      if ("listening" in d) { listening = d.listening; if (!listening) for (const h of [...held.values()]) happen(h); }
      for (const id of d.release ?? []) { const h = held.get(id); if (h) happen(h); }
      if (d.caption) caption(d.caption);
    },
    frame(dt) {
      clock += dt;
      for (const h of [...held.values()]) if (h.until <= clock) happen(h);
      if ((since += dt) < 0.1) return;
      for (const m of moments.step(since, now())) { tell(m); moment(m); }
      since = 0;
    },
  };
}
