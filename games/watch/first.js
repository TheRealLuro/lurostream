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
  // Viewer events come in the way the app sends them.
  const hear = new Set();
  window.towerBridge = { onLiveEvent: (f) => hear.add(f) };
  page.live = (e) => { for (const f of hear) f(e); };
  if (!steady) new EventSource("/_live").onmessage = (m) => (page.arrive ?? page.live)(JSON.parse(m.data));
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
