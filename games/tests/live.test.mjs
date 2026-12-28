// The small pictures the hub shows, sent only while it looks.   node --test games/tests/live.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import dgram from "node:dgram";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const SERVE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../serve.mjs");
for (const [game, count] of [["dropper", 64], ["strimmer", 8], ["leaf-blower", 8]]) test(`${game}: every practice game sends its picture, and only while the hub looks`, { timeout: 60000 }, async () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "live-")), hub = dgram.createSocket("udp4"), got = [];
  hub.on("message", (m) => got.push(JSON.parse(m)));
  await new Promise((r) => hub.bind(0, "127.0.0.1", r));
  const p = spawn(process.execPath, [SERVE, game, String(count), "7", "10"], { env: { ...process.env, GAMES_DATA: home }, stdio: ["pipe", "pipe", "inherit"] });
  p.stdin.on("error", () => {}); // it is stopped in the middle of things
  let about = null, text = "", bytes = 0;
  const still = () => p.stdin.write(Buffer.alloc(count * about.actions.length * 4));
  p.stdout.on("data", (d) => {
    if (!about) { text += d.toString("latin1"); const end = text.indexOf("\n"); if (end < 0) return; about = JSON.parse(text.slice(0, end)); bytes = Buffer.byteLength(text.slice(end + 1), "latin1"); } else bytes += d.length;
    const size = count * (about.senses.length + 2 + about.extra.length) * 4;
    while (bytes >= size) { bytes -= size; still(); }
  });
  const wait = (ms) => new Promise((r) => setTimeout(r, ms)), until = async (f) => { for (let i = 0; i < 400 && !f(); i++) await wait(50); };
  try {
    await until(() => about); await wait(1500);
    assert.equal(got.length, 0);
    fs.writeFileSync(path.join(home, "live.port"), String(hub.address().port));
    await until(() => got.length > 20);
    const newest = new Map();
    for (const m of got) { assert.equal(m.game, game); assert.equal(m.seed, 7); assert.equal(m.of, count); assert.ok(JSON.stringify(m).length < 60000); m.views.forEach((v, i) => newest.set(m.from + i, v)); }
    assert.equal(newest.size, count);
    for (const v of newest.values()) {
      const cells = Buffer.from(v.cells, "base64");
      assert.equal(cells.length, v.side * v.side);
      assert.ok(cells.some((v) => v > 0), "an empty picture"); // in the middle of tall grass everything looks the same
      assert.ok(v.x >= 0 && v.x <= 1 && v.z >= 0 && v.z <= 1 && v.way.length === 2 && v.title && v.note && Array.isArray(v.on));
    }
    const said = () => got.flatMap((g) => g.views.flatMap((v) => v.said));
    await until(() => said().length > 5 && got.some((g) => g.views.some((v) => v.on.length)));
    assert.ok(got.some((g) => g.views.some((v) => v.on.length)), "no events on any picture");
    assert.ok(said().length > 5, "no gifts in the chat");
    assert.equal(new Set(said().map(([n]) => n)).size, said().length, "a gift was told twice");
    for (const [, who, gift, coins, event, harm] of said()) assert.ok(who && gift && coins >= 1 && event && (harm === 0 || harm === 1));
    if (game === "dropper") { await until(() => got.some((g) => g.views.some((v) => v.just === "crashed"))); assert.ok(got.some((g) => g.views.some((v) => v.just === "crashed"))); }
  } finally { p.kill(); hub.close(); fs.rmSync(home, { recursive: true, force: true }); }
});
