import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { SENSES, Player } from "../play/leaf-blower.mjs";
import { notebook, flattenTabularRow, HANDS } from "../watch/mine.mjs";
import { serve } from "../watch.mjs";

test("notebook writes .json, .bin, .jsonl, .tabular.jsonl, and static map blueprint cleanly", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "luro-tab-"));
  const sent = [];
  const book = notebook(
    "leaf-blower",
    SENSES,
    1.8,
    async (kind, body, name) => {
      sent.push({ kind, name, bytes: typeof body === "string" ? body.length : body.byteLength });
      return "ok";
    },
    { sessionId: "session-test-1", isLiveStream: true },
  );

  const sensed = new Float32Array(SENSES.length);
  sensed[0] = 0.25;
  const hands = [1, 0, -1, 0.2, 1];
  const facts = {
    map: "garden",
    position: { x: 1.5, y: 0, z: -2.0 },
    rotation: { yaw: 12.5, turning: 0.3 },
    speed: { metres_a_second: 3.1 },
    hand: { keys: ["KeyW", "Space"] },
    machine: { carrying_shredder: false, riding: false },
    danger: { in_jail: false },
    levels: { level: 2, streak: 1 },
    events: { wind: 2.5 },
    map_features: {
      dist_wall_m: 14.2, wall_label: "wall_nw", wall_ahead: 0.8, wall_right: -0.6, wall_type: 0.5,
      dist_obstacle_m: 3.1, obstacle_label: "fountain", obstacle_ahead: 1.0, obstacle_right: 0.0, obstacle_type: 0.2,
      dist_dip_m: 20.0, dip_label: "pond_dip", dip_ahead: 0.2, dip_right: 0.9, dip_depth_here: 0.1, dip_depth_ahead: 0.3,
      dist_boundary_m: 3.1, boundary_label: "fountain",
      dist_goal_m: 5.5, goal_label: "deepest_pile", goal_ahead: 0.9, goal_right: 0.1,
      rays: Array.from({ length: 16 }, (_, i) => ({ angle_deg: i * 22.5, dist_m: i === 0 ? 3.1 : 15, label: i === 0 ? "fountain" : "clear", kind: i === 0 ? "obstacle" : "clear", kind_id: i === 0 ? 2 : 0 })),
    },
    gifts: [{ event: "Leaf Truck", by: "viewer1", coins: 5 }],
  };
  const rl = { reward_step: 0.42, reward_points: 0.3, reward_plan: 0.2, penalty_fuss: 0.08, score_cum: 1.25, done: true, terminal_reason: "won" };
  book.write(sensed, hands, facts, rl);
  await new Promise((r) => setTimeout(r, 30));

  const row = flattenTabularRow({
    sessionId: "session-test-1", episodeId: 1, stepIdx: 0, timestampMs: 123456,
    game: "leaf-blower", sensed, hands, facts, rl, gifts: facts.gifts, isLiveStream: true,
  });
  assert.equal(row.wall_label, "wall_nw");
  assert.equal(row.obstacle_label, "fountain");
  assert.equal(row.dip_label, "pond_dip");
  assert.equal(row.ray_00_label, "fountain");
  assert.equal(row.reward_step, 0.42);
  assert.equal(row.gift_event, "Leaf Truck");
  assert.equal(row.sense_vec.length, SENSES.length);
  assert.ok(sent.some((s) => s.kind === "tabular"));
  fs.rmSync(dir, { recursive: true, force: true });
});

test("watch.mjs serves passive _collect_events and /comment without blocking gifts", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "luro-watch-"));
  const server = await serve("strimmer", { port: 0, mine: path.join(dir, "mine") });
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    // Open passive collector stream
    const ac = new AbortController();
    const res = await fetch(`${base}/_collect_events`, { signal: ac.signal });
    assert.equal(res.status, 200);
    const reader = res.body.getReader();
    const dec = new TextDecoder();

    // Send manual test comment + simulated gift
    const cr = await fetch(`${base}/comment`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ user: "tester99", text: "dodge the sideline!" }),
    });
    assert.equal(cr.status, 200);

    await fetch(`${base}/gift?giftName=Speed%20Boost&username=gifter1`);

    let buf = "";
    for (let i = 0; i < 6; i++) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      if (buf.includes("tester99") && buf.includes("gifter1")) break;
    }
    assert.match(buf, /"what":"chat".*"user":"tester99".*"text":"dodge the sideline!"/);
    assert.match(buf, /"what":"gift".*"user":"gifter1".*"gift":"Speed Boost"/);
    ac.abort();

    // Check /_mine kind=tabular and kind=map
    const tabPost = await fetch(`${base}/_mine?name=strimmer-20261229120000&kind=tabular`, { method: "POST", body: "{\"step_idx\":0}\n" });
    assert.equal(tabPost.status, 200);
    const mapPost = await fetch(`${base}/_mine?name=strimmer-20261229120000&kind=map`, { method: "POST", body: JSON.stringify({ game: "strimmer", map: "stadium", walls: [] }) });
    assert.equal(mapPost.status, 200);
    assert.ok(fs.existsSync(path.join(dir, "tabular-raw", "strimmer-20261229120000.tabular.jsonl")));
    assert.ok(fs.existsSync(path.join(dir, "maps", "strimmer_stadium.json")));
  } finally {
    server.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
