// Runs inside Dropper, where the game's own short names are in reach, and gives them readable ones.
if (typeof __quiet < "u" && __quiet) {
  const mute = () => {};
  const scene = { traverse: mute };
  xh = () => ({ scene, ripple: mute, splash: mute, setFog: mute, update: mute, marker: { position: { set: mute } } });
  // Finding the middle of a gap is slow and always gives the same answer, so all practice games share it.
  const shared = __tap.shared;
  if (shared.levels) { em.splice(0, em.length, ...shared.levels); [Td, pf, sd, ud, Xd, Nf] = shared.known; } else { shared.levels = [...em]; shared.known = [Td, pf, sd, ud, Xd, Nf]; }
  Vg = Wp = Up = Hp = Jp = Kp = qp = Gp = Yp = ng = rg = Bp = mute;
}
/*
 * Our own rule: levels go on for ever, and every start of a level is a new map, so nothing can be learned by heart. A map keeps
 * its level's length and colours, and its rings come from the game's own ring makers. Those take a difficulty from 0 to 1. The
 * levels the game came with go from about 0.3 to 0.73, and ours go on from there to 1 at level 160. A map that the game's own
 * autopilot cannot finish is thrown away.
 */
const __maps = (() => {
  const base = em.slice(0, 100), AHEAD = 60;
  const born = {};
  for (const l of base) for (const y of l.layers) born[y.kind] ??= l.n;
  const ready = ((typeof __tap < "u" && __tap.shared) || {}).ready ??= new Map();
  let luck = Math.floor(Math.random() * 4294967296), fresh = true, drops = 1;
  const chance = (t) => () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };
  /** What the game's ring makers ask for. */
  const dice = (seed) => {
    const next = chance(seed), float = (a, b) => a + (b - a) * next();
    return { next, float, int: (a, b) => a + Math.floor(next() * (b - a + 1)), pick: (list) => list[Math.floor(next() * list.length)], sign: () => (next() < 0.5 ? -1 : 1), chance: (p) => next() < p };
  };
  const own = (n) => (n <= 100 ? base[n - 1] : { ...base[99], n, id: `level-${n}`, introduces: [], name: base[(n - 1) % 100].name, theme: base[(n - 1) % 100].theme, curve: base[(n * 37) % 100].curve });
  /**
   * The game's own plates put holes so close together that they cut into each other. The 3D model then gets a lid over half a hole, while
   * the hit test says it is open. Here the holes move apart until there is a proper wall between them, and get smaller if the pipe is full.
   */
  const WALL = 1, OUT = 9.2;
  function tidy(layer) {
    if (layer.kind !== "plate" || layer.holes.length < 2) return layer;
    let holes = layer.holes;
    for (let t = 0; t < 40; t++) {
      let wide = 1;
      for (let i = 0; i < holes.length; i++) for (let j = 0; j < i; j++) wide = Math.max(wide, (holes[i].r + holes[j].r + WALL) / Math.hypot(holes[i].x - holes[j].x, holes[i].z - holes[j].z));
      const apart = holes.map((h) => ({ ...h, x: h.x * wide, z: h.z * wide }));
      if (apart.every((h) => Math.hypot(h.x, h.z) + h.r <= OUT)) { holes = apart; break; }
      holes = holes.map((h) => ({ ...h, r: h.r * 0.98 }));
    }
    return { ...layer, holes };
  }
  function draw(n, seed) {
    const d = dice(seed), plan = own(n), hard = Math.min(1, 0.28 + 0.0045 * n), kinds = Object.keys(born).filter((k) => born[k] <= n), rings = plan.layers.length;
    // What a level is the first to show has to be in it.
    const must = new Map();
    for (const k of plan.introduces) for (let i = 0; i < 2; i++) must.set(d.int(0, rings - 1), k);
    const layers = [];
    for (let i = 0; i < rings; i++) {
      let kind = must.get(i);
      while (!kind) { const k = d.pick(kinds); if (k !== layers[i - 1]?.kind) kind = k; }
      layers.push({ ...tidy(Lf[kind].random(d, hard)), y: plan.layers[i].y });
    }
    return { ...plan, seed, layers };
  }
  /** The game's own autopilot gets to the bottom. */
  function fair(plan) {
    const body = tp(plan), bot = new ap();
    for (let i = 0; i < 4000; i++) { const [x, z] = bot.input(body, plan), end = np(body, plan, x, z); if (end !== "falling") return end === "splash"; }
    return false;
  }
  function make(n) {
    for (let t = 0; ; t++) { luck = (luck + 0x9e3779b9) >>> 0; const plan = draw(n, luck); if (t > 20 || fair(plan)) return plan; }
  }
  /** Practice lets a few drops share a map before it is thrown away, because making one takes longer than playing it. */
  function next(n) {
    if (drops === 1) return make(n);
    let map = ready.get(n);
    if (!map?.left) ready.set(n, (map = { plan: make(n), left: drops }));
    map.left--;
    return map.plan;
  }
  const grow = (to) => { while (em.length < to) em.push(own(em.length + 1)); };
  const go = Lg, again = Ig, menu = Rg, build = yg;
  if (!(typeof __quiet < "u" && __quiet)) yg = (e) => { const t = build(e); Gh.querySelector(".of").textContent = "/ \u221e"; return t; };
  Lg = (e) => { grow(e + AHEAD); if (fresh) em[e] = next(e + 1); if (e === mg && gg) yg(e); go(e); };
  // After a crash, or when a viewer restarts the level, the next map is waiting.
  Ig = (first) => { if (!first && fresh) { em[mg] = next(mg + 1); yg(mg); } again(first); };
  // The menu shows a card for each level, so it only gets the ones there are and those reached.
  Rg = () => { const rest = em.splice(Math.max(100, mg + 1)); menu(); em.push(...rest); };
  grow(100 + AHEAD);
  return {
    draw, fair, make, base,
    /** Which maps come next. The same number gives the same maps. */
    seed(n) { luck = n >>> 0; },
    /** How many drops share a map. */
    share(n) { drops = n; },
    /** Turns new maps off, to compare with the levels the game came with. */
    fixed(on) { fresh = !on; if (on) for (let i = 0; i < 100; i++) em[i] = base[i]; },
  };
})();
/**
 * Our own rule: what looks like a crash is one. The game forgives going up to 30% into an obstacle, which on a big one is a metre and
 * looks like falling right through it. A shield helps as before, and Extra Leeway forgives a light touch.
 */
let __edge = 0;
const __touch = (v) => { __edge = $u = Tg.baseLeeway = v; fp = Math.max(v, 0.15); td(v); };
__touch(0);
/** The thin white line round each hole of a plate stays inside the wall, so that the lines of two holes do not cross. */
if (!(typeof __quiet < "u" && __quiet)) {
  const build = Lm.build;
  Lm.build = (layer, look) => {
    const made = build(layer, look);
    layer.holes.forEach((h, i) => { const line = made.group.children[2 + 2 * i], k = (h.r + 0.42) / (h.r + 0.85); line.scale.set(k, k, 1); });
    return made;
  };
}
/** Camera wobble only tilts the view, and in a round pipe a tilt looks nearly the same as none. So the view also swings from side to side. */
if (!(typeof __quiet < "u" && __quiet)) {
  const look = Lh.lookAt;
  Lh.lookAt = function (x, y, z) {
    if (typeof x !== "number" || kg < 0.01) return look.call(this, x, y, z);
    const t = performance.now() / 1000;
    return look.call(this, x + Math.sin(t * 2.1) * 9 * kg, y, z + Math.sin(t * 1.3 + 1) * 6 * kg);
  };
}
/** Our own rule: the longer the streak, the faster everything goes. 1 is the game's own speed. */
let __pace = 1;
{ const speed = Zf; Zf = (plan, t) => speed(plan, t) * __pace; }
/** The last thing a viewer did to make it harder, and who it was. */
let __trouble = null;
{ const enter = Yg; Yg = (e) => { const { kind, label } = cp[e.id]; if (kind === "hinder") __trouble = { id: e.id, label, user: e.user }; enter(e); }; }
(typeof __tap < "u" ? __tap : window.__tap)({
  maps: __maps,
  get pace() { return __pace; },
  set pace(v) { __pace = v; },
  get trouble() { return __trouble; },
  levels: em,
  STEP: Ju,
  BODY: Xu,
  THICK: Zu,
  events: sp,
  effects: Tg,
  held: xg,
  get mode() { return Q; },
  get level() { return mg; },
  get plan() { return hg; },
  get me() { return $; },
  get run() { return cg; },
  get time() { return lg; },
  get drops() { return Mg; },
  get queue() { return Dp(); },
  get wait() { return Math.max(0, Dg); },
  get countdown() { return Eg; },
  /** How far the view is swaying: 0 is still. */
  get sway() { return kg; },
  passes: zf,
  /** What is drawn, to check that it looks the way the hit test sees it. */
  get scene() { return bg().scene; },
  openings: Bf,
  bend: $f,
  /** Game seconds until the body has fallen to height `y`. */
  fall: rp,
  /** Game seconds that pass in one real second. */
  rate: () => Zf(hg, $.real) * Tg.clockMul(),
  /** Uses the same forgiveness for edges as the game's own hit test. */
  forgive: (layer) => td(Tg.leewayFor(layer)),
  strict: () => td($u),
  /** How much of an obstacle's edge is forgiven, from 0 to 1. */
  get edge() { return __edge; },
  set edge(v) { __touch(v); },
  gift: (e) => Ep(e, "app"),
  go: Lg,
  /**
   * Our own rule: an event that undoes the running one does not wait for it to end, they cancel out. The longer one keeps the
   * difference, and two of the same length are both gone.
   */
  cancel() {
    for (let i = 0; i < yp.length; i++) {
      const foe = Tg.clashWith(yp[i].id);
      if (!foe) continue;
      const timer = Tg.timers.get(foe), more = Math.abs(timer.left - yp[i].amount) < 0.05 ? 0 : timer.left - yp[i].amount;
      if (more > 0) timer.left = more; else Tg.timers.delete(foe);
      if (more < 0) yp[i].amount = Math.max(1, Math.round(-more)); else yp.splice(i--, 1);
      Cp();
    }
  },
  /** Lets the next event in at once. The game leaves 0.7 seconds between two, so a pile-up would never get going. */
  hurry() { Dg = Math.min(Dg, 0); },
  autopilot: (on) => { kh = on; },
  bot: () => jg.input($, hg),
  /** Ends every running event and empties the queue. */
  calm() { Tg.clearAll(); jp(); Eg = null; Dg = 0; if (Q === "frozen") Q = "ready"; },
  /** Practice only: puts the player just above one obstacle, already falling at full speed. */
  place(layer, x, z) {
    const above = layer > 0 ? hg.layers[layer - 1].y - Zu : hg.topY;
    if (layer > 0) { $.next = layer; $.y = above; $.vy = -3.9; const share = 1 - above / hg.topY; $.real = share * hg.realSeconds; $.t = $.ot = share * hg.realSeconds; }
    $.x = x; $.z = z; Pg = { x: $.x, y: $.y, z: $.z, ot: $.ot }; Q = "falling"; Ag = 0;
  },
});
