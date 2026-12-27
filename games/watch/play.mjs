// Puts the trained player into the real game on screen.
import { Brain } from "/_play/brain.mjs";
import { Viewers } from "/_play/viewers.mjs";
import { controls } from "/_watch/controls.mjs";
import { panel } from "/_watch/panel.mjs";
import { badge } from "/_watch/streak.mjs";
import { Levels } from "/_play/levels.mjs";

const page = window.__harness, game = window.__game, ask = new URLSearchParams(location.search);
const { Player, SENSES, EVERY } = await import(`/_play/${game}.mjs`);
const saved = await (await fetch("/_player.json")).json();
const me = new Player(page.tap, controls()), brain = new Brain(saved, SENSES), senses = new Float32Array(SENSES.length);
const dice = (seed) => { let t = seed >>> 0; return () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; }; };
const viewers = new Viewers(game, { crowd: ask.get("crowd") ?? "none", random: ask.has("seed") ? dice(Number(ask.get("seed")) + 7) : Math.random, skip: (ask.get("skip") ?? "").split(",") });
const show = panel(page, me);

let last = null, since = EVERY, told = 0;
// The walking games open on a menu. Its Start button wakes up once everything is loaded, and the first time it
// shows how to play, which has a Start of its own.
if (page.tap.play) {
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
// Gifts from outside. With as many events on as the streamer allows, the next one waits its turn.
const waiting = [];
page.arrive = (g) => waiting.push(g);
// The garden games get their levels from us.
const levels = me.streak ? null : new Levels(game, page.tap);
const streak = levels ? badge(levels, `our-best-streak-${game}`, true) : badge(me.streak);
if (levels) { const send = page.live; page.live = (g) => { levels.note(g); send(g); }; }
page.levels = levels;
page.before = (t) => {
  const dt = last === null ? 1 / 60 : Math.min(0.1, (t - last) / 1000);
  last = t;
  for (const g of viewers.wait(dt, me.progress)) page.live(g);
  while (waiting.length && viewers.fits(waiting[0])) { viewers.note(waiting[0]); page.live(waiting.shift()); }
  if (viewers.pile) page.tap.hurry?.();
  since += dt;
  if (since >= EVERY - 0.004) { since = since > 2 * EVERY ? 0 : since - EVERY; if (me.alive) me.act(brain.think(me.sense(senses))); }
  levels?.frame(dt);
  me.frame(dt);
  show();
  streak();
  if (!page.steady && (told += dt) > 0.2) { told = 0; fetch("/_facts", { method: "POST", body: JSON.stringify(levels ? { ...me.facts(), levels: levels.facts() } : me.facts()) }).catch(() => {}); }
};
page.ready = true;
