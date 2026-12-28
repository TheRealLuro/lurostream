// Dropper's endless levels, where every start is a new map, and the streak.   node --test games/tests/maps.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { Practice } from "../lib/dropper.mjs";
import { Streak } from "../play/streak.mjs";

const p = new Practice(5, { crowd: "none" }), { tap } = p, { maps } = tap;
const map = () => JSON.stringify(tap.plan.layers);

test("every start of a level is a new map, and the same seed gives the same ones", () => {
  maps.seed(9); tap.go(30); const first = map(); tap.go(30); const second = map(); tap.go(31); tap.go(30); const third = map();
  assert.equal(new Set([first, second, third]).size, 3);
  assert.notEqual(first, JSON.stringify(maps.base[30].layers));
  maps.seed(9); tap.go(30); assert.equal(map(), first);
});

test("a map keeps the length of its level, brings what the level is the first to show, and never the same ring twice in a row", () => {
  for (const n of [1, 4, 24, 48, 76, 100]) for (let s = 0; s < 10; s++) {
    const was = maps.base[n - 1], is = maps.draw(n, s * 31 + n), kinds = is.layers.map((l) => l.kind);
    assert.deepEqual(is.layers.map((l) => l.y), was.layers.map((l) => l.y));
    if (n > 1) for (const k of was.introduces) assert.ok(kinds.includes(k), `level ${n} has no ${k}`);
    for (const k of kinds) assert.ok(maps.base.slice(0, n).some((l) => l.layers.some((y) => y.kind === k)), `${k} comes too early in level ${n}`);
    if (n > 1) kinds.forEach((k, i) => assert.ok(i < 2 || was.introduces.includes(k) || k !== kinds[i - 1], "twice in a row"));
  }
});

test("levels have no end, and every map can be finished", () => {
  for (const n of [101, 160, 400, 1500]) {
    tap.go(n - 1);
    assert.equal(tap.level, n - 1); assert.equal(tap.plan.n, n); assert.ok(maps.fair(tap.plan));
  }
});

test("a crash brings a new map of the same level", () => {
  p.begin({ level: 119, crowd: "none", place: false });
  const was = map();
  for (let i = 0; i < 9000 && tap.mode !== "dead"; i++) p.frame();
  assert.equal(tap.mode, "dead");
  for (let i = 0; i < 300 && tap.mode === "dead"; i++) p.frame();
  assert.equal(tap.level, 119); assert.notEqual(map(), was);
});

test("practice drops share a map, and then it is thrown away", () => {
  maps.share(3); const seen = []; for (let i = 0; i < 6; i++) { tap.go(70); seen.push(map()); } maps.share(1);
  assert.equal(new Set(seen).size, 2); assert.equal(seen[0], seen[2]); assert.notEqual(seen[2], seen[3]);
});

test("the streak counts finished levels, and only a crash ends it", () => {
  const t = { mode: "ready", trouble: null, effects: { timers: new Map() } }, s = new Streak(t), go = (...modes) => { for (const m of modes) { t.mode = m; s.frame(1); s.frame(1); } };
  go("falling", "won", "ready", "falling", "won", "ready", "falling");
  assert.deepEqual([s.now, s.best], [2, 2]);
  go("ready", "falling"); assert.equal(s.now, 2); // sent back or skipped
  t.trouble = { id: "push", label: "Push", user: "kai" }; s.frame(1);
  go("dead"); assert.deepEqual([s.now, s.best, s.over.levels, s.over.by], [0, 2, 2, { user: "kai", event: "Push" }]);
  go("ready", "falling", "won", "ready", "falling"); s.frame(30);
  go("dead"); assert.equal(s.over.by, null, "nobody did anything lately");
  go("ready", "falling", "won", "ready", "falling"); t.trouble = { id: "blur", label: "Blur", user: "mo" }; s.frame(1); t.effects.timers.set("blur", {}); s.frame(20);
  go("dead"); assert.equal(s.over.by.user, "mo");
});
