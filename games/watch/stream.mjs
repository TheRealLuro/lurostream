// What viewers see on top of the game: the keyboard and mouse as they are really used, the goal, what is going on and who did it,
// and what gifts do. Everything is drawn from the player's own hands and numbers.
import { timersOf } from "/_play/moments.mjs";
import { sound } from "/_watch/sound.mjs";
const make = (tag, name, text) => { const e = document.createElement(tag); if (name) e.className = name; if (text !== undefined) e.textContent = text; return e; };
const STYLE = `#stream{--u:min(1vw,1.7778vh);--bad:#ff5a6e;--good:#35e0a1;--sun:#ffe14d;position:fixed;inset:0;z-index:60;pointer-events:none;color:#fff;font:700 calc(1.12*var(--u))/1.35 system-ui,"Segoe UI",sans-serif}
#stream .card{position:absolute;background:#0b1020c7;border-radius:calc(1.1*var(--u));padding:calc(.8*var(--u)) calc(1.1*var(--u))}
#stream small{font-size:.86em;font-weight:600;opacity:.85}
#stream .goal{left:calc(1.5*var(--u));top:calc(1.5*var(--u));width:calc(23*var(--u))}
#stream .goal .top{display:flex;justify-content:space-between;align-items:baseline}#stream .goal b{font-size:1.75em;color:var(--sun);font-variant-numeric:tabular-nums}
#stream .bar{height:calc(.85*var(--u));border-radius:99px;background:#ffffff2b;overflow:hidden;margin:calc(.45*var(--u)) 0}#stream .bar i{display:block;height:100%;width:0;border-radius:99px;background:var(--sun);transition:width .18s linear}
#stream.pipe .goal{left:auto;right:calc(5.6*var(--u));top:calc(6.6*var(--u))}#stream.pipe .keys{grid-template-columns:repeat(2,calc(3.3*var(--u)))}#stream.pipe .now,#stream.pipe .sent{display:none}#stream .now em{font-style:normal;font-weight:600;opacity:.75;margin-left:.6em}
#stream .goal.late .bar i{background:var(--bad)}#stream .goal.over{background:#c71c40e6}
#stream .hands{left:calc(1.5*var(--u));bottom:calc(1.5*var(--u));display:flex;gap:calc(1.3*var(--u));align-items:flex-end}
#stream .keys{display:grid;grid-template-columns:repeat(4,calc(3.3*var(--u)));gap:calc(.42*var(--u))}
#stream .key{height:calc(3.1*var(--u));border-radius:calc(.65*var(--u));display:grid;place-items:center;background:#ffffff1c;box-shadow:inset 0 0 0 calc(.13*var(--u)) #ffffff42,0 calc(.28*var(--u)) 0 #0007;transition:transform .07s,background .07s}
#stream .key.on{background:var(--sun);color:#131a2e;transform:translateY(calc(.24*var(--u)));box-shadow:inset 0 0 0 calc(.13*var(--u)) #fff}
#stream .mouse{position:relative;width:calc(9*var(--u));height:calc(10.4*var(--u))}#stream .mouse .pad{position:absolute;inset:0;border-radius:calc(.8*var(--u));background:#ffffff14}
#stream .mouse .body{position:absolute;left:50%;top:50%;width:calc(3.9*var(--u));height:calc(6*var(--u));margin:calc(-3*var(--u)) 0 0 calc(-1.95*var(--u));border-radius:calc(2*var(--u));background:#e9eefb;overflow:hidden;box-shadow:0 calc(.2*var(--u)) calc(.8*var(--u)) #0008}
#stream .mouse .left{position:absolute;left:0;top:0;width:50%;height:43%;border-right:calc(.12*var(--u)) solid #0b102066;border-bottom:calc(.12*var(--u)) solid #0b102066}#stream .mouse .left.on{background:var(--sun)}
#stream .mouse .wheel{position:absolute;left:50%;top:14%;width:calc(.55*var(--u));height:calc(1.2*var(--u));margin-left:calc(-.28*var(--u));border-radius:99px;background:#0b1020}
#stream .mouse svg{position:absolute;left:50%;top:50%;width:calc(8.2*var(--u));height:calc(8.2*var(--u));margin:calc(-4.1*var(--u)) 0 0 calc(-4.1*var(--u));overflow:visible}#stream .mouse circle{fill:none;stroke:var(--sun);stroke-width:4.4;stroke-linecap:round;filter:drop-shadow(0 0 1.5px #000a)}#stream.tall .mouse svg{width:calc(5.6*var(--u));height:calc(5.6*var(--u));margin:calc(-2.8*var(--u)) 0 0 calc(-2.8*var(--u))}
#stream .now{right:calc(1.5*var(--u));top:calc(1.5*var(--u));width:calc(21*var(--u));display:grid;gap:calc(.5*var(--u))}#stream .now .card{position:relative;padding:calc(.5*var(--u)) calc(.9*var(--u))}
#stream .now .row{display:flex;justify-content:space-between;gap:1em}#stream .now .row>span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#stream .now .bar{height:calc(.42*var(--u));margin:calc(.25*var(--u)) 0 0}
#stream .hurts .bar i{background:var(--bad)}#stream .helps .bar i{background:var(--good)}#stream .hurts .row>span:first-child::before{content:"\\25BC  ";color:var(--bad)}#stream .helps .row>span:first-child::before{content:"\\25B2  ";color:var(--good)}
#stream .menu{right:calc(1.5*var(--u));bottom:calc(1.5*var(--u));display:flex;align-items:center;gap:.4em;font-size:1.15em}#stream .menu b{color:var(--sun);font-variant-numeric:tabular-nums}#stream .menu .helps{color:#7df0c2}#stream .menu .hurts{color:#ff9aa6}
#stream .coin{width:1.05em;height:1.05em;border-radius:50%;background:radial-gradient(circle at 50% 50%,#ffd54a 0 38%,#e8a800 42% 58%,#ffe58a 62%);box-shadow:inset 0 0 0 .07em #b97f00}
#stream .sent{left:50%;top:26%;transform:translate(-50%,-.6em) scale(.96);opacity:0;transition:opacity .18s,transform .18s;text-align:center;font-size:1.5em;white-space:nowrap;max-width:80%;overflow:hidden;text-overflow:ellipsis}
#stream .sent.on{opacity:1;transform:translate(-50%,0)}#stream .sent.hurts{box-shadow:inset 0 0 0 calc(.2*var(--u)) var(--bad)}#stream .sent.helps{box-shadow:inset 0 0 0 calc(.2*var(--u)) var(--good)}
#stream .clock{display:none}
/* Upright, for phones. TikTok covers the top 12%, the bottom 36% and the right edge of the lower half, so everything stays between those. The game's
   own numbers would sit under TikTok's, so they make room for ours. */
#stream.tall{--u:2.6vw}#stream.tall .card{background:#0b1020a6;border-radius:99px}
/* One slim line for the streak. */
#stream.tall .goal{left:5vw;right:5vw;width:auto;top:12.8vh;padding:calc(.42*var(--u)) calc(1.1*var(--u));display:flex;align-items:center;gap:calc(.55*var(--u));line-height:1.2;white-space:nowrap}#stream.tall .goal small{display:none}
#stream.tall .goal b{font-size:1.45em}#stream.tall .goal .bar{flex:1;height:calc(.5*var(--u));margin:0 calc(.4*var(--u))}#stream.tall .goal .clock{display:block;font-size:1.15em;font-variant-numeric:tabular-nums}
/* One line for what is going on: a gift that just came in, or else what is active, or else what a gift would do. */
#stream.tall .now{left:3vw;right:3vw;width:auto;top:17.4vh;display:flex;justify-content:center;gap:calc(.4*var(--u));transition:opacity .15s}#stream.tall .now .card{padding:calc(.22*var(--u)) calc(.75*var(--u));font-size:.95em;white-space:nowrap}#stream.tall .now .bar,#stream.tall .now em{display:none}#stream.tall .now .row{gap:.5em}#stream.tall .now .row>span:last-child{opacity:.75;font-variant-numeric:tabular-nums}
#stream.tall .sent,#stream.tall .menu{left:50%;right:auto;bottom:auto;top:17.4vh;width:max-content;max-width:90vw;padding:calc(.3*var(--u)) calc(1.1*var(--u));white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transform:translateX(-50%)}
#stream.tall .menu{font-size:1.05em;transition:opacity .25s}#stream.tall.busy .menu,#stream.tall.fresh .now{opacity:0}
#stream.tall .sent{z-index:2;font-size:1.12em;background:#0b1020e0}#stream.tall .sent br{display:none}#stream.tall .sent b{margin-left:.45em}#stream.tall .sent.hurts b{color:#ff8d9b}#stream.tall .sent.helps b{color:var(--good)}#stream.tall .sent.hurts,#stream.tall .sent.helps{box-shadow:none}
/* The hands, small and without a box. */
#stream.tall .hands{left:5vw;bottom:37vh;background:none;padding:0;gap:calc(1*var(--u));opacity:.92}#stream.tall .keys,#stream.tall.pipe .keys{grid-template-columns:repeat(4,calc(2.05*var(--u)));gap:calc(.28*var(--u))}#stream.tall.pipe .keys{grid-template-columns:repeat(2,calc(2.05*var(--u)))}
#stream.tall .key{height:calc(1.8*var(--u));font-size:.68em;border-radius:calc(.45*var(--u));background:#0b102094}#stream.tall .key.on{background:var(--sun)}
#stream.tall .mouse{width:calc(6*var(--u));height:calc(6.6*var(--u));margin:0 0 calc(-.3*var(--u)) calc(-.5*var(--u))}#stream.tall .mouse .pad{display:none}#stream.tall .mouse .body{scale:.6}
body.upright #hud>*:not(.rescue):not(#flash):not(#jail),body.upright .hms-chips,body.upright .hms-toasts,body.upright #hint{display:none!important}
body.upright #jail{top:44vh!important;bottom:auto!important}`;
const CODES = { W: "KeyW", A: "KeyA", S: "KeyS", D: "KeyD", F: "KeyF", SHIFT: "ShiftLeft", SPACE: "Space" };

export function stream(page, game, me, levels, tall = false) {
  const garden = !!levels, run = levels ?? me.streak, KEPT = garden ? `our-best-streak-${game}` : "our-best-streak", box = make("div");
  run.best = Math.max(run.best, Number(localStorage.getItem(KEPT)) || 0);
  // Lying down, Dropper shows its events and who sent them by itself. Upright, all of that is ours.
  box.id = "stream"; box.classList.toggle("pipe", !garden); box.classList.toggle("tall", tall); document.body.classList.toggle("upright", tall);
  box.append(make("style", "", STYLE));
  const card = (name, ...inside) => { const c = make("div", `card ${name}`); c.append(...inside); box.append(c); return c; };
  // The goal.
  const top = make("div", "top"), streakIs = make("b"), title = make("span"), bar = make("div", "bar"), fill = make("i"), under = make("small"), clockIs = make("span", "clock"), hear = sound(page, game, me);
  top.append(title, streakIs); bar.append(fill); const goal = tall ? card("goal", title, streakIs, bar, clockIs) : card("goal", top, bar, under);
  // The hands.
  const keys = make("div", "keys"), at = { W: "1/2", A: "2/1", S: "2/2", D: "2/3", F: "1/4", SHIFT: "3/1/4/3", SPACE: "3/3/4/5" }, shown = garden ? ["W", "A", "S", "D", ...(game === "leaf-blower" ? ["F"] : []), "SHIFT", "SPACE"] : ["SHIFT"];
  const caps = shown.map((k) => { const c = make("div", "key", k); c.style.gridArea = garden ? at[k] : "1/1/2/3"; keys.append(c); return [k, c]; });
  const mouse = make("div", "mouse"), body = make("div", "body"), left = make("div", "left"); body.append(left, make("div", "wheel")); mouse.append(make("div", "pad"), body);
  // A rounded line circles the mouse and sits where the mouse is really going. The faster, the longer and brighter.
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), arc = document.createElementNS("http://www.w3.org/2000/svg", "circle"), go = [0, 0];
  svg.setAttribute("viewBox", "0 0 100 100"); for (const [k, v] of [["cx", 50], ["cy", 50], ["r", 44], ["pathLength", 360]]) arc.setAttribute(k, v); svg.append(arc); mouse.append(svg); card("hands", keys, mouse);
  // What is going on, what gifts do, and who just sent something.
  const now = make("div", "now"), menu = card("menu"), sent = card("sent"); now.style.position = "absolute"; box.append(now);
  document.body.append(box);
  const timers = timersOf(game), rows = new Map(), by = new Map();
  let clock = 0, slow = 1, sentUntil = 0, menuAt = -99, prices = [], page_ = 0;
  fetch("/_menu").then((r) => r.json()).then((p) => { prices = p.map((r) => ({ ...r, events: r.events.filter((e) => e !== "Remove Jail Time") })).filter((r) => r.events.length); }).catch(() => {});

  const put = (e, text) => { if (e.textContent !== text) e.textContent = text; }, n = (v) => Math.floor(v).toLocaleString("en");
  function goals() {
    const lost = run.over && run.now === 0 && run.clock - run.over.at < 6;
    goal.classList.toggle("over", !!lost);
    if (run.best > (Number(localStorage.getItem(KEPT)) || 0)) localStorage.setItem(KEPT, String(run.best));
    if (lost) { put(clockIs, ""); put(title, tall ? "Streak over at" : "STREAK OVER AT"); put(streakIs, String(run.over.levels)); put(under, run.over.by ? `${run.over.by.user} did it with ${run.over.by.event}` : "Starting again"); return; }
    put(title, tall ? "Streak" : `STREAK  (best ${run.best})`); put(streakIs, String(run.now));
    if (garden) {
      const s = Math.max(0, Math.ceil(run.left)), done = Math.min(run.done, run.goal);
      fill.style.width = `${(100 * done) / run.goal}%`; goal.classList.toggle("late", s <= 12 && done < run.goal);
      const left = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; put(clockIs, left);
      put(under, `Level ${run.level}: ${n(done)} of ${n(run.goal)} ${game === "strimmer" ? "tufts" : "leaves"}, ${left} left`);
    } else {
      const { tap } = me, all = tap.plan.layers.length;
      fill.style.width = `${(100 * tap.me.next) / all}%`;
      const fast = tap.pace > 1 ? `speed +${Math.round((tap.pace - 1) * 100)}%` : ""; put(clockIs, `${tap.me.next}/${all}`);
      put(under, `Level ${tap.level + 1}: ring ${tap.me.next} of ${all}${fast ? `, ${fast}` : ""}`);
    }
  }
  function going() {
    const f = me.facts(), list = timers.map(([id, event, kind]) => { const e = f.events[id]; return [id, event, kind, typeof e === "number" ? e : e?.on ? e.seconds_left : 0]; }).filter(([, , , t]) => t > 0);
    if (f.jail_seconds > 0) list.push(["jail", "Jail", "hinder", f.jail_seconds]);
    if (f.reset_in > 0) list.push(["reset", "Reset", "hinder", f.reset_in]);
    if (f.shields > 0) list.push(["shield", `Shield x${f.shields}`, "help", null]);
    // On a phone there is room for three, so what hurts comes first.
    if (tall) list.sort((a, b) => (a[2] === "help") - (b[2] === "help"));
    box.classList.toggle("busy", list.length > 0 || clock < sentUntil + 0.2); list.length = Math.min(list.length, tall ? 3 : 7);
    for (const [id, r] of rows) if (!list.some((l) => l[0] === id)) { r.box.remove(); rows.delete(id); }
    for (const [id, event, kind, t] of list) {
      let r = rows.get(id);
      if (!r) { r = { box: make("div", `card ${kind === "help" ? "helps" : "hurts"}`), row: make("div", "row"), name: make("span"), what: make("span"), who: make("em"), time: make("span"), bar: make("div", "bar"), fill: make("i"), most: 0 }; r.name.append(r.what, r.who); r.row.append(r.name, r.time); r.bar.append(r.fill); r.box.append(r.row, ...(t === null ? [] : [r.bar])); now.append(r.box); rows.set(id, r); }
      r.most = Math.max(r.most, t ?? 0);
      put(r.what, event); put(r.who, by.get(event) ?? ""); put(r.time, t === null ? "" : `${Math.ceil(t)}s`); r.fill.style.width = `${(100 * (t ?? 0)) / (r.most || 1)}%`;
    }
  }
  function gifts() {
    if (clock - menuAt < (tall ? 4 : 6) || !prices.length) return;
    menuAt = clock;
    const p = prices[page_++ % prices.length], what = p.events[page_ % Math.min(p.events.length, 3)], coin = make("i", "coin"), does = make("span", p.kinds?.[what] === "help" ? "helps" : "hurts", what);
    menu.replaceChildren(coin, make("b", "", n(p.coins)), does);
  }
  return {
    /** Something a viewer sent has just happened. Names come from viewers, so they are only ever put in as text. */
    happened(m) {
      hear.gift(m);
      by.set(m.event, m.user); sent.replaceChildren(make("span", "", tall ? m.user : `${m.user} sent ${m.gift}${m.count > 1 ? ` x${m.count}` : ""}`), make("br"), make("b", "", m.event));
      sent.className = `card sent on ${m.kind === "help" ? "helps" : "hurts"}`; sentUntil = clock + 2.8; box.classList.add("fresh");
    },
    /** Something in the game: a level done, a crash, a streak that ended. */
    moment(m) { hear.moment(m); },
    /** The voice starts to talk, and the game gets quieter under it. */
    voice(seconds) { hear.voice(seconds); },
    frame(dt) {
      clock += dt; hear.frame(dt);
      for (const [k, c] of caps) c.classList.toggle("on", garden ? !!me.keys[CODES[k]]?.down : me.shift.down);
      const [x, y] = garden ? [me.mouse.at[0], 0] : me.hand.at;
      body.style.transform = `translate(calc(${(x * (tall ? 0.6 : 2.2)).toFixed(3)}*var(--u)),calc(${(y * (tall ? 0.5 : 1.9)).toFixed(3)}*var(--u)))`;
      // In the gardens the mouse only turns the view, so it goes left and right. In Dropper it goes everywhere.
      const to = garden ? [me.mouse.at[0] * 1.5, 0] : [me.hand.speed[0] / 2.2, me.hand.speed[1] / 2.2], soft = 1 - Math.exp(-dt * 14);
      go[0] += (to[0] - go[0]) * soft; go[1] += (to[1] - go[1]) * soft;
      const fast = Math.min(1, Math.hypot(go[0], go[1])), wide = 34 + 56 * fast;
      arc.style.opacity = Math.min(1, Math.max(0, (fast - 0.05) * 5)).toFixed(2); arc.setAttribute("stroke-dasharray", `${wide.toFixed(1)} 360`);
      svg.style.transform = `rotate(${((Math.atan2(go[1], go[0]) * 180) / Math.PI - wide / 2).toFixed(1)}deg)`;
      left.classList.toggle("on", garden ? !!me.keys.Space?.down : me.alive);
      if (clock > sentUntil) { sent.classList.remove("on"); box.classList.remove("fresh"); }
      if ((slow += dt) < 0.1) return;
      slow = 0; goals(); going(); gifts();
    },
  };
}
