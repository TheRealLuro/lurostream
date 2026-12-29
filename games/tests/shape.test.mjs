// What looks solid is solid: the 3D models of Dropper's platforms against its hit test, in the real page. And the plates' holes keep apart.
import test from "node:test"; import assert from "node:assert/strict"; import fs from "node:fs";
import { open } from "../lib/film.mjs"; import { Practice } from "../lib/dropper.mjs";

test("holes never cut into each other, and touching an edge is a crash", () => {
  const p = new Practice(3, { crowd: "none" }), { tap } = p; let plates = 0;
  for (let n = 1; n <= 160; n++) for (const l of tap.maps.draw(n, n * 31).layers) if (l.kind === "plate") {
    plates++;
    l.holes.forEach((a, i) => { assert.ok(Math.hypot(a.x, a.z) + a.r < 9.3 && a.r > 1.5, `level ${n}: a hole of ${a.r} m`); for (const b of l.holes.slice(0, i)) assert.ok(Math.hypot(a.x - b.x, a.z - b.z) >= a.r + b.r + 0.99, `level ${n}: two holes touch`); });
    const h = l.holes[0], d = Math.hypot(h.x, h.z) || 1, at = (m) => tap.passes({ ...l, holes: [h] }, h.x + (h.x / d || 1) * m, h.z + (h.z / d) * m, 0); // straight outwards
    if (!l.spin) { assert.ok(at(h.r - tap.BODY - 0.02)); assert.ok(!at(h.r - tap.BODY + 0.02)); }
  }
  assert.ok(plates > 100); assert.equal(tap.edge, 0);
});

test("nothing solid is drawn over a hole", async () => {
  const f = await open("dropper", "seed=5&level=1", { width: 320, height: 480 });
  try {
    await f.run(fs.readFileSync(new URL("model.js", import.meta.url), "utf8"));
    const got = JSON.parse(await f.run(`(() => { const t = __harness.tap, by = {}, out = {}; __harness.me.act = () => {};
      for (let n = 1; n <= 160; n++) for (const l of t.maps.draw(n, n * 100).layers) (by[l.kind + (l.holes?.length ?? "")] ??= []).push(l);
      t.maps.fixed(true); const base = t.levels[3];
      for (const [id, all] of Object.entries(by)) if (id !== "lasers") out[id] = [0, 0.5].map((k) => { const l = all[Math.floor(k * all.length)]; // lasers are see-through light
        t.levels[3] = { ...base, layers: base.layers.map((b, i) => (i === 2 ? { ...l, y: b.y } : { kind: "bands", bands: [[9.6, 10]], y: b.y })) };
        t.go(0); t.go(3); t.calm(); t.place(2, 0, 0); for (let i = 0; i < 30; i++) __harness.refresh(1000 / 60); const c = __compare(); return [c.covered, c.hidden]; });
      return JSON.stringify(out); })()`));
    assert.ok(Object.keys(got).length > 20);
    for (const [id, all] of Object.entries(got)) for (const [covered, hidden] of all) { assert.ok(covered <= 1, `${id}: ${covered}% of its open space is drawn solid`); assert.ok(hidden <= 1, `${id}: ${hidden}% of its walls cannot be seen`); }
  } finally { await f.close(); }
});
