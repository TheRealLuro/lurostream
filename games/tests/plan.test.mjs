// The lines a player walks: around whatever is in the way, right next to each other on the lawn, and always towards a shredder with leaves.
import test from "node:test";
import assert from "node:assert/strict";
import { dice } from "../lib/page.mjs";
import { rows } from "../play/route.mjs";

async function begin(game, seed) {
  const { Practice, SENSES, ACTIONS } = await import(`../lib/${game}.mjs`), p = new Practice(seed, { crowd: "none" }), s = new Float32Array(SENSES.length);
  await p.ready();
  const drive = () => { p.me.sense(s); return ACTIONS.map((_, i) => p.me.plan.hint[i]); }; // what the plain driver would do
  return { p, s, drive, SENSES, ACTIONS };
}

test("the drive_ senses are in the order of the actions", async () => {
  for (const game of ["strimmer", "leaf-blower"]) {
    const { SENSES, ACTIONS } = await import(`../lib/${game}.mjs`), at = SENSES.indexOf("drive_walk");
    ["walk", "side", "run", "turn"].forEach((a, i) => { assert.equal(ACTIONS[i], a); assert.equal(SENSES[at + i], `drive_${a}`); });
    if (ACTIONS.length > 4) assert.equal(SENSES[at + 4], `drive_${ACTIONS[4]}`);
  }
});

for (const game of ["strimmer", "leaf-blower"]) test(`${game}: the way to a line goes around everything`, async () => {
  const { p, s } = await begin(game, 6), random = dice(3);
  let trips = 0, around = 0;
  for (let n = 0; n < 40; n++) {
    p.begin({ level: 0 });
    p.me.sense(s);
    assert.ok(s.every(Number.isFinite), "a sense is not a number");
    const { plan } = p.me;
    const to = plan.path[plan.i] ?? (() => { for (;;) { const x = (random() * 2 - 1) * 48, z = (random() * 2 - 1) * 48; if (plan.free[plan.cell(x, z)]) return { x, z }; } })();
    plan.head(to.x, to.z);
    let x, z; do { x = (random() * 2 - 1) * 48; z = (random() * 2 - 1) * 48; } while (!plan.free[plan.cell(x, z)] || plan.away[plan.cell(x, z)] > 1e5);
    const most = plan.metres(x, z) * 1.5 + 20; let walked = 0, straight = true;
    while (Math.hypot(to.x - x, to.z - z) > 2 && plan.away[plan.stand(x, z)] > 2 && walked < most) {
      const [wx, wz, open] = plan.way(x, z), far = Math.hypot(wx - x, wz - z) || 1; straight &&= open;
      x += ((wx - x) / far) * 0.5; z += ((wz - z) / far) * 0.5; walked += 0.5;
      assert.ok(!p.me.blocked(x, z), `walked into something at ${x.toFixed(1)}, ${z.toFixed(1)}`);
    }
    assert.ok(walked < most, `still ${plan.metres(x, z).toFixed(0)} m away after ${walked} m`);
    trips++; if (!straight) around++;
  }
  console.log(`${game}: ${trips} trips, ${around} of them around something`);
  assert.ok(trips > 25 && (game === "strimmer" || around > 3)); // nothing is in the way on the football pitch
});

test("rows leave nothing standing in a section", () => {
  const a = 26, b = 8.67, reach = 2.95, line = rows(a, b, 1.2, reach);
  let miss = 0, all = 0;
  for (let x = -a + 1; x < a - 1; x += 0.25) for (let z = -b + 1; z < b - 1; z += 0.25) { all++; if (!line.some((p) => Math.hypot(p.x + p.dx * reach - x, p.z + p.dz * reach - z) < 0.66)) miss++; }
  assert.ok(miss / all < 0.04, `${((100 * miss) / all).toFixed(1)}% is missed`);
});

test("strimmer: the plain driver mows one section in clean lines", async () => {
  const { p, drive } = await begin("strimmer", 11);
  p.begin({ fresh: true });
  const { me, tap } = p; let on = 0, work = 0;
  for (let i = 0; i < 590; i++) { const a = drive(), t = me.plan.now; if (t?.work) { work++; if (Math.abs(t.off) < 0.5) on++; } p.step(a); }
  assert.ok(on / work > 0.6, // turning into the next row counts too
     `only ${((100 * on) / work).toFixed(0)}% of the time on the line`);
  assert.ok(me.fuss.swings < 25 && me.fuss.keys < 70, `${me.fuss.swings} swings, ${me.fuss.keys} keys`);
  assert.ok(me.cut > 25000, `only ${me.cut} tufts`);
  assert.ok(Math.abs(me.x) < tap.HALF + 2);
});

test("leaf-blower: the plain driver goes round a shredder, faces it, and carries it on", async () => {
  const { p, drive } = await begin("leaf-blower", 11);
  p.begin({ fresh: true });
  const { me, tap } = p; let right = 0, busy = 0, carried = 0, was = false;
  for (let i = 0; i < 740; i++) {
    p.step(drive());
    const now = !!tap.carrying; if (was && !now) carried++; was = now;
    if (!me.keys.Space.down) continue;
    busy++;
    if (tap.shredders.some((s) => { const [ahead, side] = me.toMe(s.group.position.x, s.group.position.z); return ahead > 0 && ahead < 14 && Math.abs(Math.atan2(side, ahead)) < 0.8; })) right++;
  }
  assert.ok(right / busy > 0.9, `faces a shredder only ${((100 * right) / busy).toFixed(0)}% of the time`);
  assert.ok(carried >= 1, "never carried one on");
  assert.ok(tap.field.removed > 45000, `only ${tap.field.removed} leaves`);
  assert.ok(me.fuss.keys < 170 && me.fuss.swings < 45, `${me.fuss.keys} keys, ${me.fuss.swings} swings`);
});

test("leaf-blower: a jammed shredder is cleared, and one that is carried is put down before a cage comes", async () => {
  const { p, drive } = await begin("leaf-blower", 5);
  p.begin({ fresh: true });
  const { me, tap } = p;
  for (let i = 0; i < 300 && me.plan?.mode !== "round"; i++) p.step(drive());
  me.plan.mill.jammed = true;
  for (let i = 0; i < 120 && me.plan.mill?.jammed; i++) p.step(drive());
  assert.ok(!tap.shredders.some((s) => s.jammed), "it is still jammed");
  for (let i = 0; i < 740 && !tap.carrying; i++) p.step(drive());
  assert.ok(tap.carrying); tap.gift({ type: "gift", giftName: "Jail", username: "tester", count: 1, amount: 5 });
  let caged = 0;
  for (let i = 0; i < 60; i++) { p.step(drive()); if (tap.events.mods.jail) { caged++; assert.ok(!tap.carrying, "it carries one inside the cage"); } }
  assert.ok(caged > 3, "the cage never came");
});

test("leaf-blower: walking backwards into a tree does not hold it there", async () => {
  const { Practice } = await import("../lib/leaf-blower.mjs"), p = new Practice(1, { crowd: "none" });
  await p.ready(); p.begin({ fresh: true });
  const { me, tap } = p, free = (x, z) => !me.blocked(x, z);
  const t = tap.trees.find((t) => free(t.x, t.z + 1.5) && free(t.x, t.z + 4) && free(t.x + 3, t.z + 3));
  tap.body.position.set(t.x, 0, t.z + 1.6); tap.body.rotation.y = Math.PI; me.rest(); // its back to the tree
  let away = 0;
  for (let i = 0; i < 40; i++) { me.act([-1, 0, 0, 0, 0]); for (let f = 0; f < 6; f++) p.frame(); away = Math.max(away, Math.hypot(me.x - t.x, me.z - t.z)); }
  assert.ok(away > 2.5, `never more than ${away.toFixed(1)} m from the tree`);
});

test("strimmer: it runs whatever the player says about it, as the owner does", async () => {
  const { p } = await begin("strimmer", 4);
  p.begin({ fresh: true });
  let down = 0;
  for (let i = 0; i < 60; i++) { p.step([1, 0, -1, 0]); down += p.me.keys.ShiftLeft.down ? 1 : 0; }
  assert.ok(down > 55, `Shift was down for only ${down} of 60 decisions`);
});
