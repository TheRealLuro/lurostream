// A real gift's coins pick the event.   node --test games/tests/gifts.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { coinsOf, eventFor, giftList } from "../gifts.mjs";
import PRICES from "../play/prices.mjs";
import { serve } from "../watch.mjs";

test("a gift is known by its number, by its name if that is new, and otherwise counts as the cheapest", () => {
  assert.equal(coinsOf({ giftId: "5655", giftName: "whatever" }), 1);
  assert.equal(coinsOf({ giftId: "0", giftName: "galaxy" }), 1000);
  assert.equal(coinsOf({ giftName: "Not A Gift" }), 1);
  for (const [coins, names] of Object.entries(PRICES.gifts)) for (const n of names) assert.equal(coinsOf({ giftName: n }), Number(coins), n);
});

test("coins buy an event from the dearest row they can pay for", () => {
  const got = (coins, changes) => { const s = new Set(); for (let i = 0; i < 400; i++) s.add(eventFor("dropper", coins, changes)); return [...s].sort(); };
  assert.deepEqual(got(1), ["Blur", "Extra Leeway", "Wobble Camera"]);
  assert.deepEqual(got(29), ["Black Fog", "Freeze Obstacles"]);
  assert.deepEqual(got(30), ["Push"]);
  assert.deepEqual(got(44999), ["Reset Save", "Restart Game"]);
  assert.deepEqual(got(30, { Push: 0 }), ["Black Fog", "Freeze Obstacles"]); // off, so the row below
  assert.deepEqual(got(0), [null]);
});

test("a webhook for any gift reaches the game once, and other websites cannot send one", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "gifts-")), settings = path.join(dir, "events.json");
  fs.writeFileSync(settings, JSON.stringify({ coins: { dropper: { Blur: 0, "Wobble Camera": 0 } } }));
  const server = await serve("dropper", { port: 0, settings }), home = `http://127.0.0.1:${server.address().port}`, got = [];
  const ear = http.get(`${home}/_live`, (r) => r.on("data", (d) => { for (const l of String(d).split("\n")) if (l.startsWith("data: ")) { const m = JSON.parse(l.slice(6)); if (m.type === "gift") got.push(m); }; }));
  const post = (body, headers = {}) => fetch(`${home}/tiktok`, { method: "POST", headers: { "content-type": "application/json", ...headers }, body });
  try {
    await new Promise((r) => setTimeout(r, 150));
    const rose = JSON.stringify({ trigger: "gift", sender: "pixelpanda", giftId: "5655", giftName: "Rose", giftCount: 5 });
    assert.deepEqual(await (await post(rose, { "x-hypemystream-delivery-id": "a" })).json(), { coins: 1, event: "Extra Leeway" });
    await post(rose, { "x-hypemystream-delivery-id": "a" }); // sent again
    await post(JSON.stringify({ trigger: "follower", sender: "x" }));
    assert.equal((await post("nonsense")).status, 400);
    assert.equal((await post(rose, { origin: "https://example.com" })).status, 403);
    assert.equal((await (await fetch(`${home}/gift?coins=30&username=me`)).json()).event, "Push");
    await new Promise((r) => setTimeout(r, 150));
    assert.deepEqual(got, [{ type: "gift", username: "pixelpanda", giftName: "Extra Leeway", count: 1, coins: 1, sentGift: "Rose" }, { type: "gift", username: "me", giftName: "Push", count: 1, coins: 30 }]);
  } finally { ear.destroy(); server.closeAllConnections(); server.close(); fs.rmSync(dir, { recursive: true, force: true }); }
});

test("the best known gifts each do one thing, the same every time, and the list says so", async () => {
  for (const game of Object.keys(PRICES.events)) {
    const list = giftList(game); assert.equal(list.length, Object.keys(PRICES.events[game]).length);
    for (const { coins, gift, event } of list) { assert.ok(gift, `${game}: ${event} has no gift`); for (let i = 0; i < 20; i++) assert.equal(eventFor(game, coins, {}, Math.random, gift), event); }
  }
  assert.equal(eventFor("strimmer", 99, {}, () => 0.999, "Paper Crane"), "Flamethrower");
  assert.ok(new Set(Array.from({ length: 200 }, () => eventFor("strimmer", 99, {}, Math.random, "Some New Gift"))).size > 2); // any other gift: by chance
  assert.equal(eventFor("strimmer", 10, {}, () => 0, "Rose"), "Triple Strimmer"); // ten roses at once count as ten coins
  const server = await serve("strimmer", { port: 0 }), home = `http://127.0.0.1:${server.address().port}`;
  const [stream, gifts] = await Promise.all(["/stream", "/gifts"].map(async (p) => (await fetch(home + p)).text()));
  assert.match(stream, /<iframe.*\/_up/s); assert.match((await (await fetch(home + "/_up")).json()).src, /^\/\?stream=tall/); assert.match(gifts, /Paper Crane.*Flamethrower/s); assert.match(gifts, /Leaf Blower/);
  for (const [origin, status] of [["http://localtest.me", 200], ["http://evil.example", 403]]) assert.equal((await fetch(home + "/_facts", { method: "POST", body: "{}", headers: { origin: `${origin}:${server.address().port}` } })).status, status);
  server.closeAllConnections(); server.close();
});

test("the streamer's own choice of a gift comes first, and the other gifts share what is left", () => {
  const mine = { Satellite: "Spin Screen", Doughnut: "Jam Shredders" };
  for (let i = 0; i < 20; i++) { assert.equal(eventFor("leaf-blower", 30, {}, Math.random, "satellite", mine), "Spin Screen"); assert.equal(eventFor("leaf-blower", 30, {}, Math.random, "Doughnut", mine), "Jam Shredders"); assert.equal(eventFor("strimmer", 30, {}, Math.random, "Satellite", mine), "Spin Screen"); }
  const list = giftList("leaf-blower", {}, mine).filter((x) => x.coins === 30), gifts = list.map((x) => x.gift).filter(Boolean);
  assert.equal(list.find((x) => x.event === "Spin Screen").gift, "Satellite"); assert.equal(new Set(gifts).size, gifts.length); assert.ok(list.find((x) => x.event === "Leaf Vacuum").gift);
  const drop = { Rosa: "Speed Up", Cap: "Previous Level", Galaxy: "Reset Timer" }; // the event may usually cost something else
  for (const [g, e] of Object.entries(drop)) { assert.equal(eventFor("dropper", coinsOf({ giftName: g }), {}, Math.random, g, drop), e); const x = giftList("dropper", {}, drop).find((y) => y.event === e); assert.deepEqual([x.gift, x.coins], [g, coinsOf({ giftName: g })]); }
  assert.notEqual(eventFor("leaf-blower", 30, { "Spin Screen": 0 }, () => 0, "Satellite", mine), "Spin Screen"); // switched off stays off
  assert.equal(eventFor("leaf-blower", 1, {}, Math.random, "Rose", mine), "Remove Leaves");
});
