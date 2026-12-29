// Opens the real game with the trained player in it:   node games/watch.mjs dropper --crowd normal
// Only this PC can reach it. Viewer events can be sent the way the app sends them:
//   http://127.0.0.1:7410/gift?giftName=Push&username=someone
// That address is the door (door.mjs), which stays open between games. The game itself is on 7412.
// With --stream tall (or wide), OBS and TikTok LIVE Studio can open http://127.0.0.1:7410/stream as a web source of 1080x1920 (or 1920x1080).
// With --tiktok <TikTok name> the gifts and comments of that LIVE come in, see tiktok.mjs. The coins of a gift pick the event.
// Hype My Stream can send gifts too, with a webhook for "any gift" to http://127.0.0.1:7410/tiktok.
// To try that without a stream:   http://127.0.0.1:7410/gift?coins=30&username=someone
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { files, GAMES } from "./lib/files.mjs";
import { tapped } from "./lib/load.mjs";
import { coinsOf, eventFor, chosen, giftList, wished, Once } from "./gifts.mjs";
import { PLAN } from "./events.mjs";
import { follow, nameOf } from "./tiktok.mjs";
import { door, DOOR, GAME, FRAME, VOICE } from "./door.mjs";
import PRICES from "./play/prices.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const TYPES = { js: "text/javascript", mjs: "text/javascript", css: "text/css", html: "text/html; charset=utf-8", json: "application/json", jpg: "image/jpeg", png: "image/png", glb: "model/gltf-binary", woff2: "font/woff2", svg: "image/svg+xml" };

/** Writes down what the owner did. Only this page can send it, and only to its own recording files. */
function keep(q, a, url, folder, give) {
  const file = url.searchParams.get("name") ?? "", kind = url.searchParams.get("kind") ?? "";
  if (q.method !== "POST" || !/^[a-z-]+-\d{14}$/.test(file) || !["json", "bin", "jsonl", "tabular", "map"].includes(kind)) { a.writeHead(400); return a.end(); }
  const got = []; let size = 0;
  q.on("data", (d) => { if ((size += d.length) < 2e7) got.push(d); });
  q.on("end", () => {
    const raw = Buffer.concat(got);
    if (kind === "map") {
      const mapsDir = path.join(path.dirname(folder), "maps");
      fs.mkdirSync(mapsDir, { recursive: true });
      let outName = `${file}.map.json`;
      try {
        const d = JSON.parse(raw.toString("utf8"));
        if (d.game) outName = `${d.game}_${d.map || "default"}.json`;
      } catch { /* fallback name */ }
      fs.writeFileSync(path.join(mapsDir, outName), raw);
      return give("ok");
    }
    if (kind === "tabular") {
      const tabDir = path.join(path.dirname(folder), "tabular-raw");
      fs.mkdirSync(tabDir, { recursive: true });
      fs.appendFileSync(path.join(tabDir, `${file}.tabular.jsonl`), raw);
      return give("ok");
    }
    fs.mkdirSync(folder, { recursive: true });
    fs.appendFileSync(path.join(folder, `${file}.${kind}`), raw);
    give("ok");
  });
}

const text = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
/** Which gift does what, for all the games, as it is set right now. */
const giftPage = (coins, mine) => `<!doctype html><meta charset="utf-8"><title>What the gifts do</title><style>body{font:16px/1.35 system-ui;margin:28px;color:#16181d;background:#fff}h1{margin:0 0 4px}h2{margin:26px 0 8px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 10px;border-bottom:1px solid #e3e6ea;vertical-align:top}th{color:#5a6270;font-weight:600}.help{color:#0a7a3d}.hinder{color:#b3261e}td:first-child{white-space:nowrap;font-weight:600}</style><h1>What the gifts do</h1><p>Any other gift does one of the events for its number of coins, picked by chance.</p>${Object.keys(GAMES).map((g) => `<h2>${text(NAMED[g] ?? g)}</h2><table><tr><th>Gift</th><th>Coins</th><th>Event</th><th></th><th>What happens</th></tr>${giftList(g, coins[g], mine).map((r) => `<tr><td>${text(r.gift ?? "any")}</td><td>${r.coins}</td><td>${text(r.event)}</td><td class="${r.kind}">${r.kind === "help" ? "helps" : "hurts"}</td><td>${text(PLAN[g]?.[r.event]?.does ?? "")}</td></tr>`).join("")}</table>`).join("")}`;
const NAMED = { dropper: "Dropper", strimmer: "Strimmer", "leaf-blower": "Leaf Blower" };
/** This PC under other names. TikTok LIVE Studio refuses links with a number or localhost in them, and the last two are public names that lead back to the PC that asks. */
const NAMES = ["127.0.0.1", "localtest.me", "lvh.me"];
export function serve(game, { port = GAME, player = path.join(HERE, "players", `${game}.json`), settings, mine = path.join(HERE, "../data/games/mine"), page = "stream=tall&crowd=none" } = {}) {
  const boot = `${game}-${Date.now()}`; // tells an open page that it is looking at another start
  const held = files(game), live = new Set(), once = new Once();
  const send = (out) => { for (const l of live) l.write(`data: ${JSON.stringify(out)}\n\n`); };
  /** One gift of so many coins. The event it sets off, or null. */
  const pay = (coins, username, sentGift) => {
    const giftName = eventFor(game, coins, chosen(settings).coins?.[game], Math.random, sentGift, wished(settings && path.join(path.dirname(settings), "gifts.json")));
    if (giftName) {
      const user = String(username || "A viewer").slice(0, 32);
      send({ type: "gift", username: user, giftName, count: 1, coins, ...(sentGift ? { sentGift: String(sentGift).slice(0, 40) } : {}) });
      emitCollect({ what: "gift", user, gift: giftName, event: giftName, coins, count: 1, ...(sentGift ? { sentGift: String(sentGift).slice(0, 40) } : {}) });
    }
    return giftName;
  };
  let facts = "null";
  // The talker hears what happens here, and answers with what it says and which gifts may go ahead.
  // Collectors listen passively to the full live timeline without delaying gifts.
  const talkers = new Set(), ears = new Set(), collectors = new Set(), present = () => send({ type: "talk", listening: talkers.size > 0 });
  const emitCollect = (ev) => {
    const msg = `data: ${JSON.stringify({ timestamp_ms: Date.now(), ...ev })}\n\n`;
    for (const c of collectors) c.write(msg);
  };
  const body = (q, then) => { let got = ""; q.on("data", (d) => { if (got.length < 1e5) got += d; }); q.on("end", () => then(got)); };
  /** What each price does, with the changes from the hub, the cheapest first. */
  const menu = () => {
    const rows = new Map(), changes = chosen(settings).coins?.[game] ?? {};
    for (const [event, { coins }] of Object.entries(PRICES.events[game] ?? {})) { const c = changes[event] ?? coins; if (c > 0) rows.set(c, [...(rows.get(c) ?? []), event]); }
    return [...rows].sort((a, b) => a[0] - b[0]).map(([coins, events]) => ({ coins, events: events.slice(0, 4), kinds: Object.fromEntries(events.slice(0, 4).map((e) => [e, PRICES.events[game][e].kind])) }));
  };
  const server = http.createServer((q, a) => {
    const url = new URL(q.url, "http://127.0.0.1"), name = decodeURIComponent(url.pathname).slice(1);
    const give = (body, type) => { a.writeHead(200, { "content-type": TYPES[type] ?? "application/octet-stream", "cache-control": "no-store" }); a.end(body); };
    try {
      // Another website open in the browser must not be able to press buttons here.
      if (q.headers.origin && !NAMES.some((n) => [server.address().port, DOOR].some((p) => q.headers.origin === `http://${n}:${p}`))) { a.writeHead(403); return a.end(); }
      if (name === "" || name === "index.html") return give(held.get("index.html").toString("utf8").replace(/<script type="module"/, `<script>window.__game="${game}";window.__map="${GAMES[game].map ?? ""}"</script><script src="/_watch/first.js"></script><script type="module"`).replace("</body>", `<script type="module" src="/_watch/play.mjs"></script></body>`), "html");
      if (name === GAMES[game].script) return give(tapped(game, false), "js");
      // The same link for every game, so a stream program has to be set up only once.
      if (name === "stream") return give(FRAME, "html");
      // Another stream wants to start here. Only one can run, and the newest one counts.
      if (name === "_leave" && q.method === "POST") { give("ok"); return void server.emit("leave"); }
      if (name === "_up") return give(JSON.stringify({ boot, src: `/?${page}`, wide: /(^|&)stream=wide/.test(page) }), "json");
      if (name === "gifts") return give(giftPage(chosen(settings).coins ?? {}, wished(settings && path.join(path.dirname(settings), "gifts.json"))), "html");
      if (name === "voice") return give(VOICE, "html");
      if (name === "_player.json") return give(fs.readFileSync(player), "json");
      const own = /^_(watch|play)\/([\w-]+\.m?js)$/.exec(name);
      if (own) return give(fs.readFileSync(path.join(HERE, own[1], own[2])), "js");
      if (name === "_live") { a.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" }); a.write(`data: ${JSON.stringify({ type: "hello", boot })}\n\n`); live.add(a); present(); return void q.on("close", () => live.delete(a)); }
      if (name === "_menu") return give(JSON.stringify(menu()), "json");
      if (name === "events.mjs") return give(fs.readFileSync(path.join(HERE, "events.mjs")), "mjs");
      if (name === "_moments" && q.method === "POST") return void body(q, (got) => {
        const clean = got.replaceAll("\n", " ");
        for (const t of talkers) t.write(`data: ${clean}\n\n`);
        try { const m = JSON.parse(clean); emitCollect({ what: "moment", ...m }); } catch { emitCollect({ what: "moment", raw: clean }); }
        give("ok");
      });
      if (name === "_moments") { a.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" }); a.write(`data: ${JSON.stringify({ what: "hello", game })}\n\n`); talkers.add(a); present(); return void q.on("close", () => { talkers.delete(a); present(); }); }
      if (name === "_collect_events") { a.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" }); a.write(`data: ${JSON.stringify({ timestamp_ms: Date.now(), what: "hello", game })}\n\n`); collectors.add(a); return void q.on("close", () => collectors.delete(a)); }
      if (name === "comment" || name === "_comment") {
        if (q.method === "POST") return void body(q, (got) => {
          let d = {}; try { d = JSON.parse(got); } catch { a.writeHead(400); return a.end(); }
          server.comment({ user: String(d.user ?? "viewer").slice(0, 32), text: String(d.text ?? "").slice(0, 200) });
          give(JSON.stringify({ ok: true }), "json");
        });
        server.comment({ user: String(url.searchParams.get("user") ?? "viewer").slice(0, 32), text: String(url.searchParams.get("text") ?? "").slice(0, 200) });
        return give(JSON.stringify({ ok: true }), "json");
      }
      if (name === "_talk" && q.method === "POST") return void body(q, (got) => { let d; try { d = JSON.parse(got); } catch { a.writeHead(400); return a.end(); } send({ type: "talk", release: d.release, caption: d.caption }); give("ok"); });
      // The voice goes from the talker to the page as it is made.
      if (name === "_voice" && q.method === "POST") { q.on("data", (d) => { for (const e of ears) e.write(d); }); return void q.on("end", () => give("ok")); }
      if (name === "_voice") { a.writeHead(200, { "content-type": "application/octet-stream", "cache-control": "no-store" }); a.flushHeaders(); ears.add(a); return void q.on("close", () => ears.delete(a)); }
      if (name === "_facts") {
        if (q.method !== "POST") return give(facts, "json");
        let got = ""; q.on("data", (d) => { if (got.length < 1e5) got += d; }); q.on("end", () => { facts = got; give("ok"); });
        return;
      }
      if (name === "_mine") return void keep(q, a, url, mine, give);
      if (name === "tiktok") {
        if (q.method !== "POST") { a.writeHead(405); return a.end(); }
        let got = ""; q.on("data", (d) => { if (got.length < 1e5) got += d; });
        q.on("end", () => {
          let g; try { g = JSON.parse(got); } catch { a.writeHead(400); return a.end(); }
          const coins = coinsOf(g), wanted = g?.trigger === "gift" && once.first(q.headers["x-hypemystream-delivery-id"]);
          give(JSON.stringify({ coins, event: wanted ? pay(coins, g.sender, g.giftName) : null }), "json");
        });
        return;
      }
      if (name === "gift" && url.searchParams.has("coins")) return give(JSON.stringify({ event: pay(Number(url.searchParams.get("coins")) || 0, url.searchParams.get("username")) }), "json");
      if (name === "gift") {
        const g = Object.fromEntries(url.searchParams), out = { type: "gift", username: String(g.username ?? g.nickname ?? "A viewer").slice(0, 32), giftName: String(g.giftName ?? ""), count: Math.min(1000, Number(g.count) || 1) };
        const amount = Number(g.amount ?? g.seconds ?? g.blocks);
        if (Number.isFinite(amount) && amount > 0) out.amount = Math.min(10000, amount);
        send(out);
        emitCollect({ what: "gift", user: out.username, gift: out.giftName, event: out.giftName, coins: PRICES.events[game]?.[out.giftName]?.coins ?? 0, count: out.count });
        return give(JSON.stringify({ sent: live.size > 0 }), "json");
      }
      if (held.has(name)) return give(held.get(name), name.split(".").pop());
      a.writeHead(404); a.end();
    } catch (e) { a.writeHead(500); a.end(String(e.message)); }
  });
  server.pay = pay;
  /** A real comment, for the talker. */
  /** Somebody came in. */
  server.joined = ({ user, viewers }) => { const p = { what: "join", user, viewers }; for (const t of talkers) t.write(`data: ${JSON.stringify(p)}\n\n`); emitCollect(p); };
  /** Somebody followed the owner. */
  server.followed = ({ user, viewers }) => { const p = { what: "follow", user, viewers }; for (const t of talkers) t.write(`data: ${JSON.stringify(p)}\n\n`); emitCollect(p); };
  server.comment = ({ user, text }) => { const p = { what: "comment", kind: "chat", user, text }; for (const t of talkers) t.write(`data: ${JSON.stringify(p)}\n\n`); emitCollect({ ...p, what: "chat" }); };
  return new Promise((ok, bad) => server.once("error", bad).listen(port, "127.0.0.1", () => ok(server)));
}

export const CHROME = ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find((p) => fs.existsSync(p));

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [game = "dropper", ...rest] = process.argv.slice(2), ask = new URLSearchParams();
  for (let i = 0; i < rest.length; i += 2) ask.set(rest[i].replace(/^--/, ""), rest[i + 1] ?? "");
  if (game === "dropper" && !ask.has("level")) ask.set("level", "1");
  const shown = new URLSearchParams(ask); for (const k of ["port", "player", "mine", "noopen", "phone", "tiktok", "session", "live"]) shown.delete(k); // the stand-ins for TikTok are only for the window here
  if (ask.has("mine")) shown.set("passive", "1");
  const port = Number(ask.get("port") ?? GAME);
  const mineDir = ask.has("mine") ? ask.get("mine") : path.join(HERE, "../data/games/mine");
  const start = () => serve(game, { port, ...(ask.has("player") ? { player: ask.get("player") } : {}), ...(ask.has("mine") ? { mine: ask.get("mine") } : {}), ...(ask.has("stream") ? { page: String(shown) } : {}) });
  const server = await start().catch(async (e) => {
    if (e.code !== "EADDRINUSE") throw e;
    await fetch(`http://127.0.0.1:${port}/_leave`, { method: "POST" }).catch(() => {}); // one that was left running must not stop the owner from going live
    for (let i = 0; ; i++) { await new Promise((r) => setTimeout(r, 250)); try { return await start(); } catch (again) { if (again.code !== "EADDRINUSE" || i > 20) throw again; } }
  });
  const exportTabular = () => {
    if (!ask.has("mine")) return;
    try { spawn("uv", ["run", path.join(HERE, "../workers/game_export.py"), mineDir], { detached: true, stdio: "ignore" }).unref(); } catch { /* best-effort export */ }
  };
  server.on("leave", () => { exportTabular(); setTimeout(() => process.exit(0), 100); });
  if (!ask.has("port")) await door().catch(() => {}); // the hub has it open already
  if (nameOf(ask.get("tiktok"))) {
    const note = path.join(HERE, "../data/games/tiktok.json"); fs.mkdirSync(path.dirname(note), { recursive: true });
    follow(nameOf(ask.get("tiktok")), { gift: (g) => server.pay(g.coins, g.user, g.gift), comment: server.comment, join: server.joined, followed: server.followed, tell: (s) => { try { fs.writeFileSync(note, JSON.stringify(s)); } catch { /* the hub is reading it */ } } });
  }
  ask.delete("tiktok");
  if (ask.has("mine")) ask.set("mine", "1"); // the page only has to know that the owner plays
  const url = `http://127.0.0.1:${server.address().port}/${ask.has("stream") && !ask.has("mine") ? `stream?window=1${ask.has("phone") ? "&phone=1" : ""}` : `?${ask}`}`;
  console.log(url);
  if (!ask.has("noopen")) spawn(CHROME, [`--app=${url}`, ask.get("stream") === "tall" ? "--window-size=576,1064" : "--window-size=1280,760", `--user-data-dir=${path.join(HERE, "../data/games/browser")}`, "--no-first-run", "--no-default-browser-check", ...(ask.has("stream") ? ["--autoplay-policy=no-user-gesture-required", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-features=CalculateNativeWinOcclusion"] : [])], { detached: true, stdio: "ignore" }).unref();
}
