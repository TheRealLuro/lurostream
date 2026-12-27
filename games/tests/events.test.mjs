// Sends every event to the real game and checks that the harness's numbers show it the way the plan says.
import test from "node:test";
import assert from "node:assert/strict";
import { PLAN } from "../events.mjs";
import { EVENTS } from "../play/viewers.mjs";

const only = process.env.GAME, games = only ? [only] : Object.keys(PLAN);
const get = (o, path) => path.split(".").reduce((v, k) => v?.[k], o);
const on = (v) => v !== null && v !== undefined && v !== false && v !== 0;
const shredders = (f) => new Set((f.shredders ?? []).map((s) => `${s.x.toFixed(1)},${s.z.toFixed(1)}`));

/** Whether `now` shows the change the plan promised, next to the facts from just before the event. */
function shown([how, path, size], was, now) {
  const a = path && get(was, path), b = path && get(now, path);
  switch (how) {
    case "on": return !on(a) && on(b);
    case "off": return on(a) && !on(b);
    case "up": return b > a;
    case "down": return b < a;
    case "jump": return b - a > size;
    case "more": return b.length > a.length;
    case "jam": return b.filter((s) => s.jammed).length > a.filter((s) => s.jammed).length;
    case "moved": return [...shredders(now)].some((s) => !shredders(was).has(s));
    case "move": return Math.hypot(b.x - a.x, b.z - a.z) > 3;
    case "visitor": return now.visitors.length > was.visitors.length;
    default: throw new Error(`unknown check "${how}"`);
  }
}

for (const game of games) {
  test(`${game}: the plan covers every event the app can send`, () => {
    assert.deepEqual(Object.keys(PLAN[game]).sort(), EVENTS[game].map((e) => e.gift).sort());
  });
  test(`${game}: every event shows up in the numbers`, async (t) => {
    const { Practice } = await import(`../lib/${game}.mjs`);
    const p = new Practice(11, { crowd: "none" });
    await p.ready?.();
    // Nobody is playing here, so only the viewers change anything.
    const wait = async (seconds, each) => {
      for (let f = 0; f < seconds * 60; f++) {
        if (f % 6 === 0) await null; // animals and machines arrive a moment later, as they do on screen
        p.me.want = [0, 0, 0, 0, -1];
        p.frame();
        if (each?.(f)) return true;
      }
      return false;
    };
    for (const e of EVENTS[game]) await t.test(e.gift, async () => {
      const plan = PLAN[game][e.gift], amount = e.usual;
      p.begin({ level: 40, crowd: "none", place: false, fresh: true });
      if (game === "dropper") { p.tap.effects.shield = 5; p.me.notice.rest(); }
      for (const [giftName, n] of plan.after ?? []) { p.tap.gift({ type: "gift", username: "first", giftName, count: 1, amount: n }); await wait(2); }
      // Let a drop get going, or the shredders finish the leaves they already stand in.
      await wait(game === "leaf-blower" ? 9 : 4);
      const was = p.me.facts();
      p.tap.gift({ type: "gift", username: "tester", giftName: e.gift, count: 1, ...(amount ? { amount } : {}) });
      let best = 0;
      const seen = await wait(plan.by ? 45 : 14, (f) => {
        if (f % 6) return false;
        const now = p.me.facts();
        if (!plan.by) return shown(plan.shows, was, now);
        best = Math.max(best, Math.abs(get(now, plan.shows[1]) - get(was, plan.shows[1])) * (shown(plan.shows, was, now) ? 1 : 0));
        return best >= amount * 1000 * plan.by;
      });
      assert.ok(seen, plan.by ? `only ${best} of ${amount * 1000} arrived` : `${plan.shows.join(" ")} never happened`);
    });
  });
}
