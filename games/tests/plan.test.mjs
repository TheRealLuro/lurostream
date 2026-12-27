// The plan leads to a patch with work left, around whatever is in the way, and the player frees itself when it is stuck.
import test from "node:test";
import assert from "node:assert/strict";
import { dice } from "../lib/page.mjs";

for (const game of ["strimmer", "leaf-blower"]) test(`${game}: following the plan gets there, and leads to where something is left`, async () => {
  const { Practice, SENSES } = await import(`../lib/${game}.mjs`), p = new Practice(6, { crowd: "none" }), s = new Float32Array(SENSES.length), random = dice(3);
  await p.ready();
  let trips = 0, around = 0;
  for (let n = 0; n < 40; n++) {
    p.begin({ level: 0 });
    p.me.sense(s);
    assert.ok(s.every(Number.isFinite), "a sense is not a number");
    const { plan } = p.me;
    if (plan.target < 0) continue;
    assert.ok(plan.full[plan.target] > 0.05, "nothing is left at the patch it chose");
    // From anywhere that can be walked from.
    let x, z; do { x = (random() * 2 - 1) * 48; z = (random() * 2 - 1) * 48; } while (!plan.free[plan.cell(x, z)] || plan.away[plan.cell(x, z)] > 1e5);
    const most = plan.metres(x, z) * 1.5 + 20; let walked = 0, straight = true;
    while (Math.hypot(plan.x - x, plan.z - z) > 4 && plan.away[plan.stand(x, z)] > 4 && walked < most) {
      const [wx, wz, open] = plan.way(x, z), far = Math.hypot(wx - x, wz - z) || 1; straight &&= open;
      x += ((wx - x) / far) * 0.5; z += ((wz - z) / far) * 0.5; walked += 0.5;
      assert.ok(!p.me.blocked(x, z) || plan.away[plan.stand(x, z)] < 6, `walked into something at ${x.toFixed(1)}, ${z.toFixed(1)}`);
    }
    assert.ok(walked < most, `still ${plan.metres(x, z).toFixed(0)} m away after ${walked} m`);
    trips++; if (!straight) around++;
  }
  console.log(`${game}: ${trips} trips, ${around} of them around something`);
  assert.ok(trips > 25 && around > (game === "strimmer" ? 0 : 3));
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
