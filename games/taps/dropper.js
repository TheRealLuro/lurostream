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
(typeof __tap < "u" ? __tap : window.__tap)({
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
  openings: Bf,
  bend: $f,
  /** Game seconds until the body has fallen to height `y`. */
  fall: rp,
  /** Game seconds that pass in one real second. */
  rate: () => Zf(hg, $.real) * Tg.clockMul(),
  /** Uses the same forgiveness for edges as the game's own hit test. */
  forgive: (layer) => td(Tg.leewayFor(layer)),
  strict: () => td($u),
  gift: (e) => Ep(e, "app"),
  go: Lg,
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
