import test from "node:test";
import assert from "node:assert/strict";
import * as lbLib from "../lib/leaf-blower.mjs";
import * as stLib from "../lib/strimmer.mjs";
import { MAP_SENSES, RAY_COUNT, labeledFeatures, exportStaticMap } from "../play/map_features.mjs";
import { LiveRewardTracker } from "../play/reward.mjs";

test("leaf-blower labels walls, fountain, trees, shredders, and pond dip accurately", async () => {
  const p = new lbLib.Practice(1, { crowd: "none" });
  await p.ready();
  p.begin({ fresh: true });
  const { me, tap } = p;

  // Stand right outside fountain facing north (yaw = 0 -> ahead is -Z), keeping dynamic shredders clear
  for (const s of tap.shredders) s.place?.(30, 30, 0);
  tap.body.position.set(0, 0, -4.4);
  tap.body.rotation.y = 0;
  const f1 = labeledFeatures("leaf-blower", me, tap);
  assert.equal(f1.obstacle_label, "fountain");
  assert.ok(Math.abs(f1.dist_obstacle_m - 0.7) < 0.25, `got ${f1.dist_obstacle_m}`);
  assert.ok(f1.obstacle_ahead > 0.9, `expected fountain ahead, got ${f1.obstacle_ahead}`);
  assert.equal(f1.rays.length, RAY_COUNT);
  assert.equal(f1.rays[0].label, "fountain");
  assert.equal(f1.rays[0].kind, "obstacle");

  // Stand near NW garden wall
  tap.body.position.set(-17, 0, -40);
  tap.body.rotation.y = 0;
  const f2 = labeledFeatures("leaf-blower", me, tap);
  assert.equal(f2.wall_label, "wall_nw");
  assert.ok(Math.abs(f2.dist_wall_m - (3.2 - 0.75)) < 0.25, `got ${f2.dist_wall_m}`);
  assert.equal(f2.rays[0].label, "wall_nw");
  assert.equal(f2.rays[0].kind, "wall");

  // Stand west of pond facing east (+X = 90 deg right = ray 4)
  tap.body.position.set(17, 0, -22);
  tap.body.rotation.y = 0;
  const f3 = labeledFeatures("leaf-blower", me, tap);
  assert.equal(f3.dip_label, "pond_dip");
  assert.ok(f3.dist_dip_m > 2.2 && f3.dist_dip_m < 3.4, `pond dist ${f3.dist_dip_m}`);
  assert.equal(f3.rays[4].label, "pond_dip");
  assert.equal(f3.rays[4].kind, "dip");

  // Verify SENSES integration and Practice step run cleanly without NaN
  const sensed = new Float32Array(lbLib.SENSES.length);
  me.sense(sensed);
  assert.ok(lbLib.SENSES.length > MAP_SENSES.length);
  for (let i = 0; i < sensed.length; i++) assert.ok(Number.isFinite(sensed[i]), `sense ${lbLib.SENSES[i]}`);
  const { reward } = p.step([0.8, 0, -1, 0, 1]);
  assert.ok(Number.isFinite(reward));

  const blueprint = exportStaticMap("leaf-blower", tap);
  assert.ok(blueprint.walls.length >= 8 && blueprint.obstacles.length >= 30 && blueprint.dips.length === 1);
});

test("strimmer labels borders, sidelines, Practice senses, and live reward tracker", async () => {
  const p = new stLib.Practice(2, { crowd: "none" });
  await p.ready();
  p.begin({ fresh: true });
  const { me, tap } = p;

  tap.body.position.set(44, 0, 0);
  tap.body.rotation.y = 0;
  const f = labeledFeatures("strimmer", me, tap);
  assert.equal(f.wall_label, "stadium_sideline_east");
  assert.ok(Math.abs(f.dist_wall_m - 4.1) < 0.25, `sideline dist ${f.dist_wall_m}`);
  assert.ok(f.wall_right > 0.9);
  assert.equal(f.rays[4].label, "stadium_sideline_east");

  const sensed = new Float32Array(stLib.SENSES.length);
  me.sense(sensed);
  for (let i = 0; i < sensed.length; i++) assert.ok(Number.isFinite(sensed[i]), `sense ${stLib.SENSES[i]}`);

  const tracker = new LiveRewardTracker("strimmer", tap);
  const res = p.step([1, 0, -1, 0]);
  assert.ok(Number.isFinite(res.reward));
  const live = tracker.step(me);
  assert.ok(Number.isFinite(live.reward_step) && typeof live.done === "boolean");

  const blueprint = exportStaticMap("strimmer", tap);
  assert.equal(blueprint.game, "strimmer");
  assert.ok(blueprint.walls.some((w) => w.label === "stadium_sideline_east"));
});
