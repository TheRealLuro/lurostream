// The lines a player walks: around whatever is in the way, right next to each other on the lawn, and always towards a shredder with leaves.
import test from "node:test";
import assert from "node:assert/strict";
import { dice } from "../lib/page.mjs";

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
    const to = plan.row ?? (() => { for (;;) { const x = (random() * 2 - 1) * 48, z = (random() * 2 - 1) * 48; if (plan.free[plan.cell(x, z)]) return { x, z }; } })();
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

/** How much stands in strips between what is cut: standing spots with cut grass close by on both sides, as a part of what is cut. */
function strips(tap) {
  const { SIDE, CELL, HALF } = tap, cut = (x, z) => tap.field.mask[Math.floor((z + HALF) / CELL) * SIDE + Math.floor((x + HALF) / CELL)] !== 255;
  let left = 0, all = 0;
  for (let x = -47; x < 47; x += 0.4) for (let z = -47; z < 47; z += 0.2) {
    if (cut(x, z)) { all++; continue; }
    const near = (way) => [0.3, 0.6, 0.9].some((d) => cut(x, z + way * d));
    if (near(1) && near(-1)) left++;
  }
  return left / all;
}

test("strimmer: rows lie right next to each other, and the turn into the next one happens on the way", async () => {
  const { p, drive } = await begin("strimmer", 11);
  p.long = 90; p.begin({ fresh: true });
  const { me, tap } = p, turns = []; let on = 0, work = 0, off = 0, moved = 0;
  for (let i = 0; i < 880; i++) {
    const a = drive(), t = me.plan.now;
    if (t?.work) { work++; if (Math.abs(t.blade) < 0.2) on++; if (off > 5) turns.push(off / 10); off = 0; } else { off++; moved += Math.hypot(me.speed.x, me.speed.z) * 0.1; }
    p.step(a);
  }
  turns.sort((a, b) => a - b);
  assert.ok(on / work > 0.85, `the blade is on its line only ${((100 * on) / work).toFixed(0)}% of the time`);
  assert.ok(strips(tap) < 0.04, `${(100 * strips(tap)).toFixed(1)}% stands in strips`); // the owner leaves 8.5%
  assert.ok(turns.length > 5 && turns[turns.length >> 1] < 2.5, `turns take ${turns.join(", ")} s`);
  assert.ok(moved / turns.length > 3, `it stands still to turn round: ${(moved / turns.length).toFixed(1)} m`);
  assert.ok(me.cut > 36000, `only ${me.cut} tufts`);
  assert.ok(me.fuss.keys < 110 && me.fuss.swings < 35, `${me.fuss.keys} keys, ${me.fuss.swings} swings`);
  assert.ok(Math.abs(me.x) < tap.HALF + 2);
});

test("strimmer: it sees where the grass begins beside the blade, and what it left standing", async () => {
  const { p, s, SENSES } = await begin("strimmer", 3), at = (k) => s[SENSES.indexOf(k)];
  p.begin({ fresh: true });
  const { me, tap } = p, { field } = tap;
  tap.body.position.set(0, 0, 10); tap.body.rotation.y = 0; // looks along -z, so the blade is at z 7
  for (let z = 40; z > -40; z -= 0.2) for (let x = -20; x < 0.3 - 0.5; x += 0.3) field.cutCircle(x, z, 0.5); // cut on the left, up to x 0.3 or so
  me.sense(s);
  assert.equal(at("uncut_side"), 1);
  for (const k of ["edge_here", "edge_2m", "edge_5m"]) assert.ok(Math.abs(at(k) - 0.3) < 0.25, `${k} is ${at(k)}`); // the blade's middle is at -0.08
  assert.equal(at("strip_left"), 0);
  tap.body.position.set(1.5, 0, 10); for (let z = 30; z > 7; z -= 0.2) field.cutCircle(1.42, z, tap.CUT); // too far over: a strip stays behind
  me.sense(s);
  assert.ok(at("strip_left") > 0.5, `strip ${at("strip_left")}`);
});

test("strimmer: a wider blade gets wider rows, and turned controls the opposite keys", async () => {
  const { p, drive } = await begin("strimmer", 8);
  p.begin({ fresh: true });
  const { me, tap } = p;
  for (let i = 0; i < 60; i++) p.step(drive());
  assert.ok(me.plan.on); const before = me.plan.row.v, r = me.plan.row.r;
  tap.events.left.wide = 30; for (let i = 0; i < 12; i++) p.step(drive());
  assert.ok(me.plan.row.r > r * 1.3 && Math.abs(me.plan.row.v - before) > 0.2, "the row stayed where it was");
  tap.events.left.reverse = 30; for (let i = 0; i < 12; i++) p.step(drive());
  const cut = me.cut; for (let i = 0; i < 100; i++) p.step(drive());
  assert.ok(me.cut - cut > 3000, `only ${me.cut - cut} tufts with turned controls`);
});

test("strimmer: the owner's recordings are played once more with today's senses", async () => {
  const { replay } = await import("../replay.mjs"), { mkdtempSync, writeFileSync, readdirSync, readFileSync, rmSync } = await import("node:fs"), { join } = await import("node:path"), { tmpdir } = await import("node:os");
  const { p, s, drive, SENSES } = await begin("strimmer", 11), HANDS = ["walk", "side", "run", "turn", "blow"], dir = mkdtempSync(join(tmpdir(), "mow-")), held = (k) => (p.me.keys[k].down ? 1 : 0), bin = [], lines = [];
  p.begin({ fresh: true });
  const known = SENSES.filter((k) => !/^(row_|drive_|edge_|blade_off|uncut|strip)/.test(k)); // what a player had before
  for (let i = 0; i < 400; i++) {
    const a = drive(), hands = [held("KeyW") - held("KeyS"), held("KeyD") - held("KeyA"), 1, p.me.mouse.at[0] * 1.5, 1];
    bin.push(...known.map((k) => s[SENSES.indexOf(k)]), ...hands); lines.push(JSON.stringify(p.me.facts())); p.step(a);
  }
  writeFileSync(join(dir, "strimmer-1.json"), JSON.stringify({ game: "strimmer", every: 0.1, senses: known, hands: HANDS }));
  writeFileSync(join(dir, "strimmer-1.bin"), Buffer.from(new Float32Array(bin).buffer)); writeFileSync(join(dir, "strimmer-1.jsonl"), lines.join("\n"));
  const r = await replay(dir, "strimmer-1", join(dir, "now")), files = readdirSync(join(dir, "now")).filter((f) => f.endsWith(".bin"));
  assert.ok(r.agree > 0.9 && r.used > 250, `${r.used} moments, the lawn looks the same in ${r.agree}`);
  let near = 0, n = 0;
  for (const f of files) { const b = readFileSync(join(dir, "now", f)), x = new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)), wide = SENSES.length + 5; for (let i = 0; i < x.length; i += wide) if (x[i + SENSES.indexOf("row_work")]) { n++; if (Math.abs(x[i + SENSES.indexOf("blade_off")]) < 0.3) near++; } }
  assert.ok(near / n > 0.8, `the blade is on the owner's row in ${near} of ${n} moments`);
  rmSync(dir, { recursive: true });
});

test("leaf-blower: the plain driver goes round a shredder, faces it, and carries it on", async () => {
  const { p, drive } = await begin("leaf-blower", 11);
  p.begin({ fresh: true });
  const { me, tap } = p; let right = 0, busy = 0, on = 0, carried = 0, was = false;
  for (let i = 0; i < 740; i++) {
    p.step(drive());
    const now = !!tap.carrying; if (was && !now) carried++; was = now;
    if (me.plan.mode !== "round") continue; // on the way to another place it looks where it goes
    busy++; if (me.keys.Space.down) on++;
    if (tap.shredders.some((s) => { const [ahead, side] = me.toMe(s.group.position.x, s.group.position.z); return ahead > 0 && ahead < 14 && Math.abs(Math.atan2(side, ahead)) < 0.8; })) right++;
  }
  assert.ok(right / busy > 0.75, `faces a shredder only ${((100 * right) / busy).toFixed(0)}% of the time`);
  assert.ok(on / busy > 0.95, `blows only ${((100 * on) / busy).toFixed(0)}% of the time`); // the owner never lets go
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
