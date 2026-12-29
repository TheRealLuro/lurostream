// Puts the trained player into the real game on screen. With ?mine the owner plays instead, and what they do is written down.
import { Brain } from "/_play/brain.mjs";
import { Viewers } from "/_play/viewers.mjs";
import { controls } from "/_watch/controls.mjs";
import { panel } from "/_watch/panel.mjs";
import { badge } from "/_watch/streak.mjs";
import { Levels } from "/_play/levels.mjs";
import { LiveRewardTracker } from "/_play/reward.mjs";
import { exportStaticMap } from "/_play/map_features.mjs";
import { mirror, notebook } from "/_watch/mine.mjs";
import { talk } from "/_watch/talk.mjs";
import { stream } from "/_watch/stream.mjs";
import { phone } from "/_watch/phone.mjs";
import { running } from "/_watch/running.mjs";

const page = window.__harness, game = window.__game, ask = new URLSearchParams(location.search);
const passive = ask.get("passive") === "1";
const { Player, SENSES, EVERY } = await import(`/_play/${game}.mjs`);
const mine = page.mine && !passive, nothing = () => {};
const me = new Player(page.tap, mine ? { now: () => performance.now(), key: nothing, turn: nothing } : controls()), senses = new Float32Array(SENSES.length);
const brain = mine || passive ? null : new Brain(await (await fetch("/_player.json")).json(), SENSES), hands = mine ? mirror(me) : null;
const book = mine ? notebook(game, SENSES, me.turns, undefined, { sessionId: ask.get("session"), isLiveStream: ask.has("live") }) : null;
let rewardTracker = null, sentMap = false;
const dice = (seed) => { let t = seed >>> 0; return () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; }; };
const viewers = new Viewers(game, { crowd: ask.get("crowd") ?? "none", random: ask.has("seed") ? dice(Number(ask.get("seed")) + 7) : Math.random, skip: (ask.get("skip") ?? "").split(",") });
const show = panel(page, me, book);

let last = null, since = EVERY, told = 0;
// How evenly the picture really comes in whatever program shows it, over the last five seconds.
const smooth = { gaps: [], at: 0, drawn: [], facts() { const g = [...this.gaps].sort((a, b) => a - b), all = g.reduce((a, b) => a + b, 0), d = [...this.drawn].sort((a, b) => a - b); return g.length ? { per_second: Math.round(1000 * g.length / all), usual_ms: +g[g.length >> 1].toFixed(1), slow_ms: +g[Math.floor(g.length * 0.99)].toFixed(1), longest_ms: +g.at(-1).toFixed(1), work_ms: +(d[d.length >> 1] ?? 0).toFixed(1), size: [innerWidth, innerHeight, devicePixelRatio, document.getElementById("game")?.width ?? 0, parent.innerWidth, parent.innerHeight], chip: (this.chip ??= (() => { const g = document.createElement("canvas").getContext("webgl"), e = g?.getExtension("WEBGL_debug_renderer_info"), n = e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : "?"; g?.getExtension("WEBGL_lose_context")?.loseContext(); return n; })()) } : null; } };
if (!page.steady) { const tick = (t) => { if (smooth.at) { smooth.gaps.push(t - smooth.at); while (smooth.gaps.length > 20 && smooth.gaps.reduce((a, b) => a + b, 0) > 5000) smooth.gaps.shift(); } smooth.at = t; smooth.drawn.push(performance.now() - t); if (smooth.drawn.length > 300) smooth.drawn.shift(); requestAnimationFrame(tick); }; requestAnimationFrame(tick); }
// The walking games open on a menu. Its Start button wakes up once everything is loaded, and the first time it
// shows how to play, which has a Start of its own.
if (page.tap.play && !mine) {
  for (let i = 0; i < 600 && !page.tap.playing; i++) {
    for (const id of ["how-close", "start"]) { const b = document.getElementById(id); if (b && !b.disabled && b.offsetParent && !page.tap.playing) b.click(); }
    if (page.steady) page.refresh(1000 / 60);
    await new Promise((r) => setTimeout(r, 50));
  }
}
if (page.tap.maps) {
  if (ask.has("seed")) page.tap.maps.seed(Number(ask.get("seed")));
  page.tap.go(page.tap.level); // the game opened on a level it came with, and this makes a new one
}
me.rest();
page.me = me;
if (page.tap.camera) running(page.tap);
const gifts = []; // what viewers have sent since the last moment that was written down
function decide() {
  if (passive) return;
  me.sense(senses);
  if (!mine) return me.act(brain.think(senses));
  if (!sentMap && page.tap.field) { sentMap = true; book.writeMap(exportStaticMap(game, page.tap)); }
  rewardTracker ??= new LiveRewardTracker(game, page.tap);
  const rl = rewardTracker.step(me);
  book.write(senses, hands(), { ...me.facts(), levels: levels?.facts(), gifts: gifts.splice(0) }, rl);
  me.decisions++;
}
if (mine) addEventListener("pagehide", () => book.send(true));
// Gifts from outside. With as many events on as the streamer allows, the next one waits its turn.
const waiting = [];
page.arrive = (g) => (g.type === "talk" ? link.hear(g) : waiting.push(g));
// The garden games get their levels from us.
const levels = me.streak ? null : new Levels(game, page.tap);
// With ?stream the picture is made for viewers, and the small panel makes room for it.
const over = ask.has("stream") ? stream(page, game, me, levels, ask.get("stream") === "tall") : null;
const app = over && ask.has("phone") ? phone() : null; // what a phone would draw on top
const streak = over ? nothing : levels ? badge(levels, `our-best-streak-${game}`, true) : badge(me.streak);
if (levels) { const send = page.live; page.live = (g) => { levels.note(g); if (mine) gifts.push({ event: g.giftName, by: g.username, coins: g.coins ?? 0 }); send(g); }; }
page.levels = levels;
const link = (page.link = talk(page, game, me, levels, (m) => { over?.happened(m); app?.gift(m); }));
if (page.early) page.arrive(page.early); // the talker was there before the game was loaded
page.before = (t) => {
  // The owner is reading the menu or has paused: the clock, the viewers and the notebook wait too.
  if (mine && !(page.tap.playing && document.pointerLockElement)) { last = t; return; }
  const dt = last === null ? 1 / 60 : Math.min(0.1, (t - last) / 1000);
  last = t;
  for (const g of viewers.wait(dt, me.progress)) link.enter(g);
  while (waiting.length && viewers.fits(waiting[0])) { viewers.note(waiting[0]); link.enter(waiting.shift()); }
  if (viewers.pile) page.tap.hurry?.();
  since += dt;
  if (since >= EVERY - 0.004) { since = since > 2 * EVERY ? 0 : since - EVERY; if (me.alive) decide(); }
  levels?.frame(dt);
  me.frame(dt);
  link.frame(dt);
  over?.frame(dt);
  app?.frame(dt);
  show();
  streak();
  if (!passive && !page.steady && (told += dt) > 0.2) { told = 0; fetch("/_facts", { method: "POST", body: JSON.stringify({ ...me.facts(), ...(levels ? { levels: levels.facts() } : {}), picture: smooth.facts() }) }).then((r) => r.text()).catch(() => {}); } // an answer that nobody reads stays open. Five a second, and after an hour the page died in the middle of a stream
};
page.ready = true;
