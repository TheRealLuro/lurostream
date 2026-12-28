// What the game tells the talker, and what the page does with gifts while a talker listens.
import test from "node:test";
import assert from "node:assert/strict";
import { Moments, standing, timersOf } from "../play/moments.mjs";
import { serve } from "../watch.mjs";
import PRICES from "../play/prices.mjs";

const at = (o = {}) => ({ down: false, level: 3, streak: 2, best: 9, over: null, on: [], goal: { done: 5, all: 10, left: 40 }, ...o });
const kinds = (list) => list.map((m) => m.what);

test("every event of every game has a kind and says what it does", () => {
  for (const game of Object.keys(PRICES.events)) {
    const m = new Moments(game);
    for (const giftName of Object.keys(PRICES.events[game])) {
      const g = m.gift({ username: "a", giftName });
      assert.ok(g.does && g.gift && ["help", "hinder"].includes(g.kind) && g.coins > 0, `${game} ${giftName}`);
    }
    for (const [id, event, kind] of timersOf(game)) assert.ok(id && event && kind);
  }
  assert.ok(timersOf("strimmer").some(([id, event, kind]) => id === "reverse" && event === "Reverse Controls" && kind === "hinder"));
});

test("crashes, levels, records and streaks are noticed once", () => {
  const m = new Moments("dropper");
  assert.deepEqual(m.step(0.1, at()), []);
  assert.deepEqual(kinds(m.step(0.1, at({ streak: 3, level: 4 }))), ["level"]);
  assert.deepEqual(kinds(m.step(0.1, at({ streak: 10, best: 10 }))), ["record"]);
  const [over] = m.step(0.1, at({ streak: 0, best: 10, down: true, over: { levels: 10, by: { user: "mia", event: "Push" } } }));
  assert.equal(over.what, "streak over");
  assert.deepEqual([over.levels, over.by.user], [10, "mia"]);
  assert.deepEqual(m.step(0.1, at({ streak: 0, best: 10, down: true })), []);
  m.step(0.1, at({ streak: 0, best: 10 }));
  m.began(m.gift({ username: "bo", giftName: "Blur" }));
  const [crash] = m.step(0.1, at({ streak: 0, best: 10, down: true }));
  assert.deepEqual([crash.what, crash.by], ["crash", { user: "bo", event: "Blur" }]);
});

test("surviving an event, a pile of trouble and a close clock", () => {
  const m = new Moments("strimmer"), bad = (event, left) => ({ id: event, event, kind: "hinder", left });
  m.began(m.gift({ username: "mia", giftName: "Fog Bank" }));
  m.step(0.1, at({ on: [bad("Fog Bank", 0.4)] }));
  const [won] = m.step(0.1, at());
  assert.deepEqual([won.what, won.user, won.event], ["survived", "mia", "Fog Bank"]);
  assert.deepEqual(kinds(m.step(0.1, at({ on: ["a", "b", "c", "d"].map((e) => bad(e, 9)) }))), ["pile"]);
  assert.deepEqual(kinds(m.step(0.1, at({ on: ["a", "b", "c", "d"].map((e) => bad(e, 9)) }))), []);
  const n = new Moments("strimmer");
  n.step(0.1, at());
  assert.deepEqual(kinds(n.step(0.1, at({ goal: { done: 80, all: 100, left: 11 } }))), ["close"]);
  assert.deepEqual(kinds(n.step(0.1, at({ goal: { done: 81, all: 100, left: 10 } }))), []);
});

test("both kinds of numbers are understood", () => {
  const events = { speed_up: { on: true, seconds_left: 4 }, blur: { on: false, seconds_left: 0 } };
  const d = standing("dropper", { state: "dead", level: 5, streak: { now: 3, best: 4, last_ended: null }, progress: { obstacles_passed: 2, obstacles_total: 9 }, events, reset_in: null });
  assert.deepEqual([d.down, d.streak, d.goal.all, d.on.map((e) => e.event)], [true, 3, 9, ["Speed Up"]]);
  const s = standing("strimmer", { state: "playing", events: { fog: 3, wide: 0 }, jail_seconds: 6, reset_in: null, levels: { level: 2, goal: 100, done: 50, seconds_left: 9, streak: 1, best: 1, last_ended: null } });
  assert.deepEqual([s.level, s.goal, s.on.map((e) => e.event)], [2, { done: 50, all: 100, left: 9 }, ["Fog Bank", "Jail"]]);
});

test("the talker hears the game, and the game hears the talker", async () => {
  const server = await serve("strimmer", { port: 0 }), base = `http://127.0.0.1:${server.address().port}`;
  try {
    const read = async (path) => { const r = (await fetch(base + path)).body.getReader(), d = new TextDecoder(); let got = ""; return { until: async (text) => { while (!got.includes(text)) got += d.decode((await r.read()).value); return got; }, close: () => r.cancel() }; };
    const page = await read("/_live");
    await page.until('"listening":false');
    const talker = await read("/_moments");
    await talker.until('"what":"hello","game":"strimmer"');
    await page.until('"listening":true');
    await fetch(`${base}/_moments`, { method: "POST", body: JSON.stringify({ id: 1, what: "crash" }) });
    await talker.until('"what":"crash"');
    await fetch(`${base}/_talk`, { method: "POST", body: JSON.stringify({ release: [1], caption: { text: "Yo", seconds: 1 } }) });
    assert.match(await page.until('"release":[1]'), /"caption":\{"text":"Yo"/);
    assert.equal((await fetch(`${base}/_talk`, { method: "POST", headers: { origin: "http://evil.example" }, body: "{}" })).status, 403);
    const menu = await (await fetch(`${base}/_menu`)).json();
    assert.ok(menu.length > 3 && menu[0].coins < menu.at(-1).coins && menu.every((r) => r.events.length));
    await talker.close();
    await page.until('"listening":false');
    await page.close();
  } finally { server.close(); server.closeAllConnections(); }
});

test("a talker that was there before the page still hears the gifts", async () => {
  const { open } = await import("../lib/film.mjs"), heard = []; let feed;
  const film = await open("strimmer", "crowd=none&stream=tall&seed=3", { width: 540, height: 960, before: async (base) => {
    feed = (await fetch(`${base}/_moments`)).body.getReader();
    (async () => { const d = new TextDecoder(); for (;;) { const { value, done } = await feed.read(); if (done) return; heard.push(d.decode(value)); } })().catch(() => {});
    film0.base = base;
  } });
  try {
    await fetch(`${film0.base}/gift?giftName=Fog%20Bank&username=mia.plays`);
    for (let i = 0; i < 100 && !heard.join("").includes('"what":"gift"'); i++) await new Promise((r) => setTimeout(r, 50));
    assert.match(heard.join(""), /"what":"gift"[^\n]*"user":"mia\.plays"[^\n]*"event":"Fog Bank"/);
    assert.deepEqual(film.problems, []);
  } finally { await feed.cancel().catch(() => {}); await film.close(); }
});
const film0 = {};
