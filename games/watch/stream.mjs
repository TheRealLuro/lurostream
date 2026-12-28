// What viewers see on top of the game: the keyboard and mouse as they are really used, the goal, what is going on and who did it,
// what gifts do, and the words being said. Everything is drawn from the player's own hands and numbers.
import { timersOf } from "/_play/moments.mjs";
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
#stream .now{right:calc(1.5*var(--u));top:calc(1.5*var(--u));width:calc(21*var(--u));display:grid;gap:calc(.5*var(--u))}#stream .now .card{position:relative;padding:calc(.5*var(--u)) calc(.9*var(--u))}
#stream .now .row{display:flex;justify-content:space-between;gap:1em}#stream .now .row>span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#stream .now .bar{height:calc(.42*var(--u));margin:calc(.25*var(--u)) 0 0}
#stream .hurts .bar i{background:var(--bad)}#stream .helps .bar i{background:var(--good)}#stream .hurts .row>span:first-child::before{content:"\\25BC  ";color:var(--bad)}#stream .helps .row>span:first-child::before{content:"\\25B2  ";color:var(--good)}
#stream .menu{right:calc(1.5*var(--u));bottom:calc(1.5*var(--u));width:calc(21*var(--u))}#stream .menu b{color:var(--sun)}
#stream .sent{left:50%;top:26%;transform:translate(-50%,-.6em) scale(.96);opacity:0;transition:opacity .18s,transform .18s;text-align:center;font-size:1.5em;white-space:nowrap;max-width:80%;overflow:hidden;text-overflow:ellipsis}
#stream .sent.on{opacity:1;transform:translate(-50%,0)}#stream .sent.hurts{box-shadow:inset 0 0 0 calc(.2*var(--u)) var(--bad)}#stream .sent.helps{box-shadow:inset 0 0 0 calc(.2*var(--u)) var(--good)}
#stream .words{position:absolute;left:50%;bottom:calc(9.6*var(--u));transform:translateX(-50%);width:calc(46*var(--u));text-align:center;font-size:2.15em;font-weight:900;line-height:1.18;-webkit-text-stroke:calc(.42*var(--u)) #0b1020;paint-order:stroke fill;text-wrap:balance}
#stream .asked{left:50%;bottom:calc(16.2*var(--u));transform:translateX(-50%);max-width:calc(44*var(--u));font-size:1.2em;font-weight:600}#stream .asked b{color:var(--sun)}#stream .asked[hidden]{display:none}
@media (max-aspect-ratio:1/1){#stream{--u:1.86vw}#stream .goal{top:calc(9*var(--u))}#stream .now{top:calc(9*var(--u))}#stream .words{bottom:calc(20*var(--u));width:90%}#stream .asked{bottom:calc(27*var(--u));max-width:84%}}`;
const CODES = { W: "KeyW", A: "KeyA", S: "KeyS", D: "KeyD", F: "KeyF", SHIFT: "ShiftLeft", SPACE: "Space" };

export function stream(page, game, me, levels) {
  const garden = !!levels, run = levels ?? me.streak, KEPT = garden ? `our-best-streak-${game}` : "our-best-streak", box = make("div");
  run.best = Math.max(run.best, Number(localStorage.getItem(KEPT)) || 0);
  box.id = "stream"; if (!garden) box.className = "pipe"; // Dropper shows its events and who sent them by itself box.append(make("style", "", STYLE));
  const card = (name, ...inside) => { const c = make("div", `card ${name}`); c.append(...inside); box.append(c); return c; };
  // The goal.
  const top = make("div", "top"), streakIs = make("b"), title = make("span"), bar = make("div", "bar"), fill = make("i"), under = make("small");
  top.append(title, streakIs); bar.append(fill); const goal = card("goal", top, bar, under);
  // The hands.
  const keys = make("div", "keys"), at = { W: "1/2", A: "2/1", S: "2/2", D: "2/3", F: "1/4", SHIFT: "3/1/4/3", SPACE: "3/3/4/5" }, shown = garden ? ["W", "A", "S", "D", ...(game === "leaf-blower" ? ["F"] : []), "SHIFT", "SPACE"] : ["SHIFT"];
  const caps = shown.map((k) => { const c = make("div", "key", k); c.style.gridArea = garden ? at[k] : "1/1/2/3"; keys.append(c); return [k, c]; });
  const mouse = make("div", "mouse"), body = make("div", "body"), left = make("div", "left"); body.append(left, make("div", "wheel")); mouse.append(make("div", "pad"), body); card("hands", keys, mouse);
  // What is going on, what gifts do, who just sent something, and the words.
  const now = make("div", "now"), menu = card("menu"), sent = card("sent"), words = make("div", "words"), asked = card("asked"); asked.hidden = true; now.style.position = "absolute"; box.append(now, words);
  document.body.append(box);
  const timers = timersOf(game), rows = new Map(), by = new Map(), say = { parts: [], at: 0 };
  let clock = 0, slow = 1, sentUntil = 0, menuAt = -99, prices = [], page_ = 0;
  fetch("/_menu").then((r) => r.json()).then((p) => { prices = p; }).catch(() => {});

  const put = (e, text) => { if (e.textContent !== text) e.textContent = text; }, n = (v) => Math.floor(v).toLocaleString("en");
  function goals() {
    const lost = run.over && run.now === 0 && run.clock - run.over.at < 6;
    goal.classList.toggle("over", !!lost);
    if (run.best > (Number(localStorage.getItem(KEPT)) || 0)) localStorage.setItem(KEPT, String(run.best));
    if (lost) { put(title, "STREAK OVER AT"); put(streakIs, String(run.over.levels)); put(under, run.over.by ? `${run.over.by.user} did it with ${run.over.by.event}` : "Starting again"); return; }
    put(title, `STREAK  (best ${run.best})`); put(streakIs, String(run.now));
    if (garden) {
      const s = Math.max(0, Math.ceil(run.left)), done = Math.min(run.done, run.goal);
      fill.style.width = `${(100 * done) / run.goal}%`; goal.classList.toggle("late", s <= 12 && done < run.goal);
      put(under, `Level ${run.level}: ${n(done)} of ${n(run.goal)} ${game === "strimmer" ? "tufts" : "leaves"}, ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} left`);
    } else {
      const { tap } = me, all = tap.plan.layers.length;
      fill.style.width = `${(100 * tap.me.next) / all}%`;
      put(under, `Level ${tap.level + 1}: ring ${tap.me.next} of ${all}${tap.pace > 1 ? `, speed +${Math.round((tap.pace - 1) * 100)}%` : ""}`);
    }
  }
  function going() {
    const f = me.facts(), list = timers.map(([id, event, kind]) => { const e = f.events[id]; return [id, event, kind, typeof e === "number" ? e : e?.on ? e.seconds_left : 0]; }).filter(([, , , t]) => t > 0);
    if (f.jail_seconds > 0) list.push(["jail", "Jail", "hinder", f.jail_seconds]);
    if (f.reset_in > 0) list.push(["reset", "Reset", "hinder", f.reset_in]);
    if (f.shields > 0) list.push(["shield", `Shield x${f.shields}`, "help", null]);
    for (const [id, r] of rows) if (!list.some((l) => l[0] === id)) { r.box.remove(); rows.delete(id); }
    for (const [id, event, kind, t] of list.slice(0, 7)) {
      let r = rows.get(id);
      if (!r) { r = { box: make("div", `card ${kind === "help" ? "helps" : "hurts"}`), row: make("div", "row"), name: make("span"), what: make("span"), who: make("em"), time: make("span"), bar: make("div", "bar"), fill: make("i"), most: 0 }; r.name.append(r.what, r.who); r.row.append(r.name, r.time); r.bar.append(r.fill); r.box.append(r.row, ...(t === null ? [] : [r.bar])); now.append(r.box); rows.set(id, r); }
      r.most = Math.max(r.most, t ?? 0);
      put(r.what, event); put(r.who, by.get(event) ?? ""); put(r.time, t === null ? "" : `${Math.ceil(t)}s`); r.fill.style.width = `${(100 * (t ?? 0)) / (r.most || 1)}%`;
    }
  }
  function gifts() {
    if (clock - menuAt < 6 || !prices.length) return;
    menuAt = clock;
    const p = prices[page_++ % prices.length]; menu.replaceChildren(make("small", "", "Send a gift to change the game"), make("br"), make("b", "", `${n(p.coins)} ${p.coins === 1 ? "coin" : "coins"}  `), make("span", "", p.events.join(" or ")));
  }
  return {
    /** Something a viewer sent has just happened. Names come from viewers, so they are only ever put in as text. */
    happened(m) {
      by.set(m.event, m.user); sent.replaceChildren(make("span", "", `${m.user} sent ${m.gift}${m.count > 1 ? ` x${m.count}` : ""}`), make("br"), make("b", "", m.event));
      sent.className = `card sent on ${m.kind === "help" ? "helps" : "hurts"}`; sentUntil = clock + 2.8;
    },
    /** The words of a line, a few at a time while they are being said. */
    caption({ text, seconds, to }) {
      asked.hidden = !to; // the comment that is being answered
      if (to) asked.replaceChildren(make("b", "", `${to.user}  `), make("span", "", to.text));
      const all = text.replace(/\s*\.{3,}\s*/g, "... ").trim().split(/\s+/), parts = [];
      for (const w of all) { const p = parts.at(-1); if (!p || p.length >= 6 || /[.?!]$/.test(p.at(-1)) && p.length > 2) parts.push([w]); else p.push(w); }
      const long = parts.map((p) => p.join(" ").length + 3), sum = long.reduce((a, b) => a + b, 0); let t = 0;
      say.parts = parts.map((p, i) => { const from = t; t += (seconds * long[i]) / sum; return [p.join(" "), from, t]; }); say.at = clock;
    },
    frame(dt) {
      clock += dt;
      const part = say.parts.find(([, from, to]) => clock - say.at >= from && clock - say.at < to + 0.05);
      put(words, part ? part[0] : "");
      if (!asked.hidden && clock - say.at > (say.parts.at(-1)?.[2] ?? 0) + 0.4) asked.hidden = true;
      for (const [k, c] of caps) c.classList.toggle("on", garden ? !!me.keys[CODES[k]]?.down : me.shift.down);
      const [x, y] = garden ? [me.mouse.at[0], 0] : me.hand.at;
      body.style.transform = `translate(calc(${(x * 2.2).toFixed(3)}*var(--u)),calc(${(y * 1.9).toFixed(3)}*var(--u)))`;
      left.classList.toggle("on", garden ? !!me.keys.Space?.down : me.alive);
      if (clock > sentUntil) sent.classList.remove("on");
      if ((slow += dt) < 0.1) return;
      slow = 0; goals(); going(); gifts();
    },
  };
}
