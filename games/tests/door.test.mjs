// The link for stream programs: open before any game runs, and everything that arrives there reaches the game.
import test from "node:test"; import assert from "node:assert/strict"; import http from "node:http";
import { door } from "../door.mjs"; import { serve } from "../watch.mjs";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const free = () => new Promise((ok) => { const s = http.createServer().listen(0, "127.0.0.1", () => { const { port } = s.address(); s.close(() => ok(port)); }); });

test("the link answers without a game, and finds each game that starts", async () => {
  const game = await free(), d = await door({ port: 0, game }), home = `http://127.0.0.1:${d.address().port}`;
  let s;
  try {
    const page = await fetch(home + "/stream"); assert.equal(page.status, 200); assert.match(await page.text(), /<iframe.*_up/s);
    assert.equal((await fetch(home + "/voice")).status, 200); assert.equal((await fetch(home + "/_watch/sound.mjs")).status, 200);
    assert.equal((await fetch(home + "/_up")).status, 503); // nothing runs yet, and the page asks again
    assert.equal((await fetch(home + "/tiktok", { method: "POST", body: "{}" })).status, 503);
    const boots = [];
    for (const [id, shape] of [["dropper", "tall"], ["strimmer", "wide"]]) {
      s = await serve(id, { port: game, page: `stream=${shape}&crowd=none` });
      const up = await (await fetch(home + "/_up")).json(); boots.push(up.boot);
      assert.equal(up.wide, shape === "wide"); assert.match(up.src, new RegExp(`^/\\?stream=${shape}`)); assert.match(up.boot, new RegExp(`^${id}`));
      assert.match(await (await fetch(home + up.src)).text(), /_watch\/first\.js/);
      s.closeAllConnections(); await new Promise((r) => s.close(r)); s = null;
      assert.equal((await fetch(home + "/_up")).status, 503);
    }
    assert.notEqual(boots[0], boots[1]);
  } finally { s?.closeAllConnections(); s?.close(); d.closeAllConnections(); d.close(); }
});

test("gifts, live events and the voice pass through the link, and other websites stay out", async () => {
  const game = await free(), d = await door({ port: 0, game }), s = await serve("dropper", { port: game }), home = `http://127.0.0.1:${d.address().port}`, heard = [], sound = [];
  const listen = (p, to) => http.get(home + p, (r) => r.on("data", (x) => to.push(x)).on("error", () => {})).on("error", () => {});
  const live = listen("/_live", heard), ear = listen("/_voice", sound);
  try {
    await wait(200);
    const post = (origin) => fetch(home + "/tiktok", { method: "POST", headers: { "content-type": "application/json", ...(origin ? { origin } : {}) }, body: JSON.stringify({ trigger: "gift", sender: "mia", giftName: "Rose", giftCount: 1 }) });
    assert.equal((await post()).status, 200); assert.equal((await post("https://example.com")).status, 403); assert.equal((await post("http://localtest.me:7410")).status, 200); // the page behind the link
    await fetch(home + "/_voice", { method: "POST", body: Buffer.from([1, 2, 3, 4]) }); await wait(150);
    assert.match(String(Buffer.concat(heard)), /"type":"hello".*"username":"mia"/s); assert.deepEqual([...Buffer.concat(sound)], [1, 2, 3, 4]);
  } finally { live.destroy(); ear.destroy(); for (const x of [s, d]) { x.closeAllConnections(); x.close(); } }
});
