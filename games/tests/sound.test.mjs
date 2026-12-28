// The games start silent. On the stream page they must be heard.   node --test games/tests/sound.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { open } from "../lib/film.mjs";

const trained = (game) => fs.existsSync(new URL(`../players/${game}.json`, import.meta.url)), untrained = ["strimmer", "leaf-blower"].every(trained) ? false : "train both garden players first";

test("the games are heard on the stream page, and your own setting stays", { skip: untrained }, async () => {
  const { open } = await import("../lib/film.mjs");
  for (const game of ["strimmer", "leaf-blower"]) {
    const film = await open(game, "stream=tall&crowd=none&level=2", { width: 270, height: 480 });
    const [heard, stored, mine] = JSON.parse(await film.run(`JSON.stringify([localStorage.getItem("hms-${game}-volume"), Object.keys(localStorage).includes("hms-${game}-volume"), localStorage.getItem("hms-${game}-fps")])`));
    await film.close();
    assert.equal(heard, "1"); assert.equal(stored, false); assert.notEqual(mine, "1");
  }
});

test("OBS can take the game and the voice as two inputs", async () => {
  const { spawn } = await import("node:child_process");
  const port = 7431, page = spawn(process.execPath, ["games/watch.mjs", "strimmer", "--stream", "tall", "--crowd", "none", "--port", String(port), "--noopen"], { stdio: "ignore" });
  try {
    const get = async (path) => { for (let i = 0; i < 40; i++) { try { return await fetch(`http://127.0.0.1:${port}${path}`); } catch { await new Promise((ok) => setTimeout(ok, 250)); } } };
    const game = await get("/stream?sound=game"), voice = await get("/voice"), text = await voice.text();
    assert.match(game.url + (await game.text()), /sound=game/);
    assert.equal(voice.status, 200);
    assert.match(text, /voice\(\)/); assert.doesNotMatch(text, /strimmer/i); // it plays the voice, and no second game
  } finally { page.kill(); }
});

test("every ring, crash and splash in Dropper is heard once, and nothing in between", async () => {
  let made = 0; const node = () => ({ connect() {}, start() { made++; }, stop() {}, getChannelData: () => new Float32Array(4), gain: knob, frequency: knob }), knob = { setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} };
  for (const n of ["AudioBuffer", "AudioBufferSourceNode", "BiquadFilterNode", "GainNode", "OscillatorNode"]) globalThis[n] = function () { return node(); };
  const { falls } = await import("../watch/sound.mjs"), tap = { mode: "ready", me: { next: 0 }, plan: { layers: Array(3) } }, step = falls(tap, { sampleRate: 4, currentTime: 0, destination: {} });
  const is = (mode, next, wanted) => { tap.mode = mode; tap.me = { next }; const before = made; assert.equal(step(), wanted); assert.equal(made > before, wanted !== null); };
  is("falling", 0, null); is("falling", 1, "ring"); is("falling", 1, null); is("dead", 1, "crash"); is("dead", 1, null);
  is("ready", 0, null); is("falling", 0, null); is("falling", 2, "ring"); is("frozen", 2, null); is("falling", 2, null); is("falling", 3, "ring"); is("won", 3, "splash"); is("won", 3, null); is("ready", 0, null);
});
