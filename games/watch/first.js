// Runs before the game does. It keeps the tap for the player, and lets the player move its hand just before
// each frame is drawn. With ?steady the clock only moves when told, for filming and for checking.
(() => {
  const ask = new URLSearchParams(location.search), steady = ask.has("steady");
  const page = (window.__harness = { tap: null, before: null, steady });
  window.__tap = (tap) => { page.tap = tap; };
  const draw = window.requestAnimationFrame.bind(window);
  let last = -1;
  const run = (f) => (t) => { if (t !== last) { last = t; page.before?.(t); } f(t); };
  if (steady) {
    let now = 1000, due = [];
    performance.now = () => now;
    window.requestAnimationFrame = (f) => due.push(run(f));
    page.refresh = (ms) => { now += ms; const d = due; due = []; for (const f of d) f(now); };
    if (ask.has("seed")) {
      let t = Number(ask.get("seed")) >>> 0;
      page.reseed = (s) => { t = s >>> 0; };
      Math.random = () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };
    }
  } else window.requestAnimationFrame = (f) => draw(run(f));
  // All sound of the game goes through one knob, so that a voice can be heard over it.
  if (window.AudioNode) {
    const knobs = new Map(), connect = AudioNode.prototype.connect; let level = 1;
    AudioNode.prototype.connect = function (to, ...rest) {
      if (!(to instanceof AudioDestinationNode)) return connect.call(this, to, ...rest);
      let k = knobs.get(this.context);
      if (!k) { k = new GainNode(this.context, { gain: level }); connect.call(k, to); knobs.set(this.context, k); }
      return connect.call(this, k, ...rest);
    };
    page.sound = { knobs, straight: (from, ctx) => connect.call(from, ctx.destination), turn(v, slow) { level = v; for (const [c, k] of knobs) k.gain.setTargetAtTime(v, c.currentTime, slow); } };
  }
  // Viewer events come in the way the app sends them.
  const hear = new Set();
  window.towerBridge = { onLiveEvent: (f) => hear.add(f) };
  page.live = (e) => { for (const f of hear) f(e); };
  if (!steady) new EventSource("/_live").onmessage = (m) => {
    const g = JSON.parse(m.data);
    if (g.type === "talk" && !page.arrive) return void (page.early = g); // the talker was there before the game was loaded
    if (g.type !== "hello") return (page.arrive ?? page.live)(g);
    // Another game was started at the same address. A stream program keeps its page open, so the page changes by itself.
    if (page.boot && page.boot !== g.boot && ask.has("stream")) location.replace("/stream");
    page.boot = g.boot;
  };
  // While the player is on, your own mouse and keys must not push its hand.
  // The walking games also want the mouse pointer to themselves. The player has it from the start.
  // When the owner plays, both are really theirs.
  page.mine = ask.has("mine");
  if (page.mine) return;
  Element.prototype.requestPointerLock = () => Promise.resolve();
  Object.defineProperty(document, "pointerLockElement", { get: () => (page.before ? document.getElementById("game") : null) });
  for (const type of ["pointerdown", "pointermove", "pointerup", "mousemove", "mousedown", "mouseup", "wheel", "blur", "keydown", "keyup"])
    window.addEventListener(type, (e) => { if (e.isTrusted && page.before && e.key !== "h") e.stopImmediatePropagation(); }, true);
})();
