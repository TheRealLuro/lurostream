// The owner plays with real mouse and key events, and what they did is written down so that a player can learn from it.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { open } from "../lib/film.mjs";

for (const game of ["strimmer", "leaf-blower"]) test(`${game}: what the owner does is written down`, { timeout: 90000 }, async () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "mine-")), film = await open(game, "mine&seed=1&crowd=none&nopanel&plain", { mine: folder });
  const frames = (n) => film.run(`(() => { for (let i = 0; i < ${n}; i++) window.__harness.refresh(1000 / 60); })()`), wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const key = (type, code) => film.hands("dispatchKeyEvent", { type, code, key: code });
  try {
    // The owner reads the menu and presses its button, and nothing is written down until the game is theirs.
    for (let i = 0; i < 100 && !(await film.run("window.__harness.tap.playing && !!document.pointerLockElement")); i++) {
      const at = await film.run(`(() => { for (const id of ["how-close", "start"]) { const b = document.getElementById(id); if (b && !b.disabled && b.offsetParent) { const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; } } return null; })()`);
      if (at) for (const type of ["mousePressed", "mouseReleased"]) await film.hands("dispatchMouseEvent", { type, x: at[0], y: at[1], button: "left", clickCount: 1 });
      await frames(2); await wait(60);
    }
    assert.ok(await film.run("window.__harness.tap.playing && !!document.pointerLockElement"), "the owner could not start the game");
    const from = await film.run("[window.__harness.me.x, window.__harness.me.z, window.__harness.me.yaw]");
    await key("keyDown", "KeyW"); await key("keyDown", "Space"); await frames(120);
    for (let i = 0; i < 60; i++) { await film.hands("dispatchMouseEvent", { type: "mouseMoved", x: 640 + i * 8, y: 360 }); await frames(1); }
    await key("keyUp", "KeyW"); await key("keyDown", "KeyA"); await frames(60);
    await key("keyUp", "KeyA"); await key("keyUp", "Space"); await frames(60);
    const to = await film.run("[window.__harness.me.x, window.__harness.me.z, window.__harness.me.yaw]");
    await film.run("window.dispatchEvent(new Event('pagehide'))"); 
    for (let i = 0, was = -1, now = 0; i < 40 && (now !== was || i < 5); i++) { await wait(200); was = now; now = fs.readdirSync(folder).reduce((n, f) => n + fs.statSync(path.join(folder, f)).size, 0); }
    const files = fs.readdirSync(folder).sort(), about = JSON.parse(fs.readFileSync(path.join(folder, files.find((f) => f.endsWith(".json"))))), wide = about.senses.length + about.hands.length;
    assert.equal(files.length, 3);
    const raw = fs.readFileSync(path.join(folder, files.find((f) => f.endsWith(".bin")))), all = new Float32Array(raw.buffer, raw.byteOffset, raw.length / 4), rows = all.length / wide;
    const lines = fs.readFileSync(path.join(folder, files.find((f) => f.endsWith(".jsonl"))), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    assert.equal(rows, lines.length); assert.ok(rows >= 48 && rows <= 53, `${rows} moments in 5 seconds`);
    const hand = (i, h) => all[i * wide + about.senses.length + about.hands.indexOf(h)];
    assert.deepEqual([hand(10, "walk"), hand(10, "blow"), hand(10, "side")], [1, 1, 0]);
    assert.equal(hand(35, "side"), -1); assert.deepEqual([hand(rows - 2, "walk"), hand(rows - 2, "side"), hand(rows - 2, "blow")], [0, 0, -1]);
    assert.ok(hand(25, "turn") > 0.3, `turned ${hand(25, "turn")}`); assert.ok(to[2] < from[2] - 0.3, "the view turned right with the mouse");
    assert.ok(Math.hypot(to[0] - from[0], to[1] - from[1]) > 3, "the owner walked");
    const last = lines.at(-1); assert.ok(Math.abs(last.position.x - to[0]) < 0.6, "the place by name matches"); assert.equal(last.moment, rows - 1); assert.ok(last.levels && Array.isArray(last.gifts));
    assert.deepEqual(film.problems, []);
  } finally { await film.close(); fs.rmSync(folder, { recursive: true, force: true }); }
});
