// Runs inside Strimmer, where the game's own short names are in reach, and gives them readable ones.
if (typeof __quiet < "u" && __quiet) {
  const mute = () => {};
  for (const o of [Dx, xx, Cx, wx, _x, kx, vx, iS, aS]) for (const k of ["update", "bake", "render", "drain", "running", "pop"]) if (o[k]) o[k] = mute;
  for (const o of [Bx, Vx]) { o.emit = mute; o.update = mute; o.setScale = mute; }
  Ax.burst = Ax.update = Ux.smoke = Ux.updateRain = mute;
  iS.set = mute;
  jS.fireworks = mute;
  hx.logCuts = !1; hx.save = mute;
  fx.updateMatrixWorld = mute;
  fm.prototype.load = (url, ok, busy, fail) => fail?.();
  Ux.loadModels(); // a browser does this once it is idle
}
(typeof __tap < "u" ? __tap : window.__tap)({
  field: hx, body: $, events: Ux, scene: fx, mower: Ix, blade: Px, reset: Rx, finale: jS, gifts: a_, bridge: qx, held: fS, camera: px, renderer: cx,
  HALF: 52, TUFTS: 1e6, CELL: ap, SIDE: op, RIDE: Ah, HEAD: Jb, CUT: Yb, JAIL: _g, START: Np, EDGE: Mp,
  get map() { return gp; },
  get riding() { return Fx; },
  get pitch() { return Nx; },
  get stride() { return CS; },
  get playing() { return oS; },
  play() { oS = !0; },
  turn(by) { $.rotation.y -= by * (Ux.mods.reverse ? -1 : 1); },
  engine(on) { _S = on; },
  gift: (e) => qx.take(e),
  /** Starts a new lawn with every event ended. */
  calm() {
    const ux = Ux;
    for (const k of Object.keys(ux.left)) ux.left[k] = 0;
    ux.effects.length = ux.waiting.length = ux.queue.length = 0;
    ux.rovers = 0; ux.raining = 0; ux.riding = !1; ux.spun = ux.spinSpeed = ux.flipped = ux.cageDown = 0;
    Object.assign(ux.mods, { speed: 1, reach: 1, triple: !1, stalled: !1, roll: 0, reverse: !1, tall: 1, mist: 0, jail: null, jailLeft: 0 });
    rS(!1); Rx.left = Rx.shields = Rx.note = 0; jS.state = "idle"; qx.held = []; SS = !1; CS = 0; Px.spin = 0;
    hx.reset(); $.position.set(Np.x, 0, Np.z); $.rotation.y = Np.yaw;
  },
});
