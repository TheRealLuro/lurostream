// Runs inside Leaf Blower, where the game's own short names are in reach, and gives them readable ones.
if (typeof __quiet < "u" && __quiet) {
  const mute = () => {};
  for (const o of [TD, ED, OD, LD, FD, kD, RD, CD, SO, CO, AD]) for (const k of ["update", "bake", "render", "running", "pop", "setCrown", "frame", "fly", "fall", "set"]) if (o?.[k]) o[k] = mute;
  for (const o of [oO, sO]) { o.emit = mute; o.update = mute; o.setScale = mute; }
  uO.smoke = uO.updateRain = uO.puff = mute;
  $O.fireworks = mute;
  vD.save = mute;
  // A new garden is always the same one, so it is worked out once and copied back after that.
  vD.reset(vD.total);
  const full = { count: vD.count.slice(), picture: vD.picture.slice(), trees: vD.trees.slice(), ground: vD.ground, canopy: vD.canopy };
  vD.reset = () => {
    vD.count.set(full.count); vD.picture.set(full.picture); vD.trees.set(full.trees); vD.active.fill(0); vD.allChanged();
    Object.assign(vD, { ground: full.ground, canopy: full.canopy, removed: 0, held: 0, unsaved: !1 });
  };
  rD = JD = XD = mute;
  hD.updateMatrixWorld = mute;
  // Events that bring a model still need something to move, so that its place can be read.
  uO.kit.load = () => {
    const scene = new W();
    for (const name of ["Head_2", "Tail_3"]) { const part = new W(); part.name = name; part.position.z = name === "Head_2" ? 1 : -1; scene.add(part); }
    return Promise.resolve({ scene, animations: [new Uc("walk", 1, [])] });
  };
}
(typeof __tap < "u" ? __tap : window.__tap)({
  field: vD, body: $, events: uO, scene: hD, blower: HD, shredders: UD, extra: KD, trees: dh, reset: aO, finale: $O, gifts: wS, bridge: mO, held: AO,
  HALF: 56, CELL: Nm, SIDE: 448, RANGE: jh, SPREAD: Mh, BITE: ag, TOUCH: og, CLEAR: sg, JAIL: Xx, START: Lm, HOMES: Rm,
  nearest: $D,
  get carrying() { return eO; },
  get pitch() { return VD; },
  get stride() { return BO; },
  get playing() { return wO; },
  play() { wO = !0; },
  turn(by) { $.rotation.y -= by * (uO.mods.reverse ? -1 : 1); },
  engine(on) { FO = on; },
  gift: (e) => mO.take(e),
  calm() {
    for (const k of Object.keys(uO.left)) uO.left[k] = 0;
    uO.effects.length = 0; uO.spun = uO.spinSpeed = uO.flipped = uO.cageDown = 0;
    Object.assign(uO.mods, { speed: 1, reach: 1, stalled: !1, vacuum: !1, push: 1, roll: 0, reverse: !1, mist: 0, flame: !1, pullIn: !1, magnet: !1, wind: 0, jail: null, jailLeft: 0 });
    aO.left = aO.shields = aO.note = 0; $O.state = "idle"; mO.held = []; BO = 0; HD.spin = 0;
    rO(); $.position.set(Lm.x, 0, Lm.z); $.rotation.y = Lm.yaw;
  },
});
