// Gifts and comments of a real LIVE, with a made-up connection.   node --test games/tests/tiktok.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { EventEmitter } from "node:events";
import { Combos, commentOf, follow, giftOf, joinOf, nameOf, reason } from "../tiktok.mjs";
import { serve } from "../watch.mjs";

const user = (nickname) => ({ id: "7" + nickname, nickname, displayId: nickname.toLowerCase() });
const rose = (n, end, msgId) => ({ common: { msgId }, giftId: "5655", groupId: "17", repeatCount: n, repeatEnd: end, gift: { name: "Rose", type: 1, diamondCount: 1 }, user: user("Mia") });
const lion = { common: { msgId: "900" }, giftId: "6369", repeatCount: 1, repeatEnd: 0, gift: { name: "Lion", type: 2, diamondCount: 29999 }, user: user("Toast") };
const soon = () => new Promise((r) => setTimeout(r, 30));

test("a name works with @, as a link, and with spaces around it", () => {
  for (const n of ["mia.plays", " @mia.plays ", "https://www.tiktok.com/@mia.plays/live?x=1"]) assert.equal(nameOf(n), "mia.plays");
});

test("one big gift counts once, and a combo counts as its first gift and then as all the others together", () => {
  const got = [], c = new Combos((g) => got.push([g.user, g.gift, g.coins]));
  c.gift(giftOf(lion));
  c.gift(giftOf(rose(1, 0, "1"))); assert.deepEqual(got, [["Toast", "Lion", 29999], ["Mia", "Rose", 1]]);
  c.gift(giftOf(rose(20, 0, "2"))); c.gift(giftOf(rose(50, 1, "3")));
  assert.deepEqual(got.slice(2), [["Mia", "Rose", 49]]); assert.equal(c.open.size, 0);
  c.gift(giftOf(rose(1, 1, "4"))); assert.equal(got.length, 4); // a single rose
  c.gift({ ...giftOf(rose(5, 0, "5")), key: "b" }, 0); c.tick(5000); assert.equal(got.length, 5); c.tick(7000); assert.deepEqual(got[5], ["Mia", "Rose", 4]); // the end was never sent
});

test("comments from before the connection and empty ones are left out", () => {
  const now = Date.now(), say = (content, createTime) => commentOf({ common: { msgId: "1", createTime: String(createTime) }, content, user: user("Mia") }, now);
  assert.deepEqual(say("  are you   real ", now), { user: "Mia", text: "are you real", id: "1" });
  assert.equal(say("old", now - 60000), null); assert.equal(say("old", Math.floor(now / 1000) - 60), null); assert.equal(say(" ", now), null);
  assert.equal(say("x".repeat(900), now).text.length, 200);
});

test("it waits until the owner is live, comes back after a break, and hears nothing twice", async () => {
  const tries = [], waits = [], gifts = [], comments = [], states = []; let c;
  const connect = async () => { c = new EventEmitter(); const n = tries.push(c); c.connect = async () => { if (n === 1) throw Object.assign(new Error("The requested user isn't online :("), { name: "UserOfflineError" }); }; c.disconnect = async () => {}; return c; };
  const f = follow("mia", { gift: (g) => gifts.push(g), comment: (t) => comments.push(t), tell: (s) => states.push(s.state), connect, wait: async (s) => { waits.push(s); await soon(); } });
  await soon(); await soon(); await soon();
  assert.equal(f.at.state, "live"); assert.ok(states.includes("waiting")); assert.equal(waits[0], 20);
  const hi = { common: { msgId: "5", createTime: String(Date.now()) }, content: "hi there", user: user("Zuzu") };
  c.emit("chat", hi); c.emit("chat", hi); c.emit("gift", lion); c.emit("gift", null); c.emit("error", new Error("x"));
  assert.deepEqual(comments, [{ user: "Zuzu", text: "hi there" }]); assert.deepEqual(gifts, [{ user: "Toast", gift: "Lion", coins: 29999 }]);
  c.emit("disconnected"); await soon(); await soon(); await soon();
  assert.equal(tries.length, 3); assert.equal(f.at.state, "live"); c.emit("gift", lion); assert.equal(gifts.length, 1);
  f.stop(); await f.done;
});

test("whoever comes in is told with how many are watching, but not the owner", async () => {
  assert.deepEqual(joinOf({ common: { msgId: "3" }, action: 1, user: user("Mia") }, "zoe"), { user: "Mia", id: "3" });
  assert.equal(joinOf({ action: 1, user: user("Zoe") }, "zoe"), null); assert.equal(joinOf({ action: 3, user: user("Mia") }), null); assert.equal(joinOf({ action: 1 }), null);
  const c = new EventEmitter(), joined = []; c.connect = async () => {}; c.disconnect = async () => {};
  const f = follow("zoe", { gift() {}, comment() {}, join: (j) => joined.push(j), connect: async () => c }); await soon();
  const come = (name, msgId) => c.emit("member", { common: { msgId }, action: 1, user: user(name) });
  come("Mia", "1"); c.emit("roomUser", { total: "4" }); come("Kai", "2"); come("Kai", "2");
  assert.deepEqual(joined, [{ user: "Mia", viewers: null }, { user: "Kai", viewers: 4 }]);
  f.stop(); await f.done;
});

test("a follow is told once", async () => {
  const c = new EventEmitter(), fans = []; c.connect = async () => {}; c.disconnect = async () => {};
  const f = follow("zoe", { gift() {}, comment() {}, followed: (x) => fans.push(x.user), connect: async () => c }); await soon();
  c.emit("follow", { common: { msgId: "1" }, user: user("Mia") }); c.emit("follow", { common: { msgId: "1" }, user: user("Mia") }); c.emit("follow", { common: { msgId: "2" }, user: user("Mia") });
  c.emit("follow", { common: { msgId: "3" }, user: user("Kai") }); c.emit("follow", {}); c.emit("follow", null);
  assert.deepEqual(fans, ["Mia", "Kai"]); f.stop(); await f.done;
});

test("trouble is told in plain words", () => {
  assert.equal(reason(new Error("Failed to retrieve Room ID from all sources."))[0], "offline");
  assert.equal(reason(Object.assign(new Error("[Rate Limited] Too many connections started"), { name: "SignatureRateLimitError" }))[0], "busy");
  assert.match(reason(new Error("getaddrinfo ENOTFOUND webcast.tiktok.com"))[1], /internet/);
});

test("a real gift reaches the game with its coins, and a real comment reaches the talker", async () => {
  const server = await serve("dropper", { port: 0, settings: "nothing" }), home = `http://127.0.0.1:${server.address().port}`, heard = [];
  const ears = ["_live", "_moments"].map((n) => http.get(`${home}/${n}`, (r) => r.on("data", (d) => { for (const l of String(d).split("\n")) if (l.startsWith("data: ")) heard.push(JSON.parse(l.slice(6))); })));
  try {
    await new Promise((r) => setTimeout(r, 150));
    assert.equal(server.pay(30, "Mia", "Doughnut"), "Push"); server.comment({ user: "Zuzu", text: "you're bad" });
    await new Promise((r) => setTimeout(r, 150));
    assert.deepEqual(heard.find((m) => m.type === "gift"), { type: "gift", username: "Mia", giftName: "Push", count: 1, coins: 30, sentGift: "Doughnut" });
    assert.deepEqual(heard.find((m) => m.what === "comment"), { what: "comment", kind: "chat", user: "Zuzu", text: "you're bad" });
  } finally { for (const e of ears) e.destroy(); server.closeAllConnections(); server.close(); }
});
