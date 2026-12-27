// A stand-in browser page, so a game can run with nothing on screen. It holds just enough for the games to
// start: elements that remember what is put in them, a clock that only moves when told, and no drawing.
const nothing = () => {};

function style() {
  return new Proxy({ setProperty: nothing, removeProperty: nothing }, { get: (t, k) => t[k] ?? "", set: (t, k, v) => ((t[k] = v), true) });
}

/** Stands in for a 2D drawing surface or a sound: every call works and does nothing. */
function mute(extra = {}) {
  const known = {
    measureText: () => ({ width: 10 }),
    getImageData: (x, y, w, h) => ({ data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }),
    createImageData: (w, h) => ({ data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }),
    createRadialGradient: () => ({ addColorStop: nothing }),
    createLinearGradient: () => ({ addColorStop: nothing }),
    ...extra,
  };
  return new Proxy(known, { get: (t, k) => (k in t ? t[k] : nothing), set: (t, k, v) => ((t[k] = v), true) });
}

export class Element {
  constructor(tag = "div") {
    this.tagName = this.nodeName = tag.toUpperCase();
    this.children = [];
    this.style = style();
    this.dataset = {};
    this.found = new Map();
    this.names = new Set();
    this.listeners = new Map();
    this.width = 300;
    this.height = 150;
    this.textContent = this.innerHTML = this.className = this.value = "";
    this.hidden = false;
    this.offsetWidth = this.offsetHeight = this.clientWidth = this.clientHeight = 100;
    const names = this.names;
    this.classList = {
      add: (...n) => n.forEach((x) => names.add(x)),
      remove: (...n) => n.forEach((x) => names.delete(x)),
      toggle: (n, on = !names.has(n)) => (on ? names.add(n) : names.delete(n), on),
      contains: (n) => names.has(n),
    };
  }
  get firstElementChild() { return this.children[0] ?? null; }
  get lastElementChild() { return this.children.at(-1) ?? null; }
  append(...e) { for (const x of e) if (x instanceof Element) { x.parentNode = this; this.children.push(x); } }
  appendChild(e) { this.append(e); return e; }
  prepend(...e) { for (const x of e) { x.parentNode = this; this.children.unshift(x); } }
  replaceChildren(...e) { this.children = []; this.append(...e); }
  insertBefore(e) { this.append(e); return e; }
  removeChild(e) { this.children = this.children.filter((x) => x !== e); return e; }
  remove() { this.parentNode?.removeChild(this); }
  querySelector(q) { if (!this.found.has(q)) this.found.set(q, new Element()); return this.found.get(q); }
  querySelectorAll() { return []; }
  closest() { return null; }
  setAttribute(k, v) { this[k] = v; }
  removeAttribute(k) { delete this[k]; }
  getAttribute(k) { return this[k] ?? null; }
  addEventListener(k, f) { if (!this.listeners.has(k)) this.listeners.set(k, new Set()); this.listeners.get(k).add(f); }
  removeEventListener(k, f) { this.listeners.get(k)?.delete(f); }
  dispatchEvent(e) { for (const f of this.listeners.get(e.type) ?? []) f(e); return true; }
  getBoundingClientRect() { return { left: 0, top: 0, right: 100, bottom: 100, width: 100, height: 100, x: 0, y: 0 }; }
  getContext(kind) { return kind === "2d" ? (this.pen ??= mute({ canvas: this })) : null; }
  toDataURL() { return "data:,"; }
  scrollIntoView() {}
  focus() {}
  blur() {}
  animate() { return { cancel: nothing, finished: Promise.resolve() }; }
  requestPointerLock() { return undefined; }
}

/** What the games call to draw. Knows its size and does nothing else. */
class Renderer {
  constructor({ canvas }) {
    this.domElement = canvas;
    this.shadowMap = {};
    this.coordinateSystem = 2000;
    this.info = { render: {}, memory: {} };
    this.capabilities = { getMaxAnisotropy: () => 1, maxTextures: 16, maxTextureSize: 4096, isWebGL2: true, precision: "highp" };
    this.extensions = { get: () => null, has: () => false };
    this.properties = { get: () => ({}) };
    this.state = mute();
    this.xr = { enabled: false };
    this.context = mute({ getParameter: () => "", getExtension: () => null });
    return new Proxy(this, { get: (t, k) => (k in t ? t[k] : nothing) });
  }
  getContext() { return this.context; }
  getPixelRatio() { return 1; }
  getSize(v) { return v.set(1280, 720); }
  getDrawingBufferSize(v) { return v.set(1280, 720); }
  getRenderTarget() { return null; }
}

/** One page with its own clock, saved games and luck. `random` gives every game its own repeatable dice. */
export function page({ search = "", random = Math.random } = {}) {
  const ids = new Map(), listeners = new Map(), saved = new Map();
  let now = 1000, frames = [];
  const document = Object.assign(new Element("document"), {
    body: new Element("body"), head: new Element("head"), documentElement: new Element("html"),
    title: "", hidden: false, visibilityState: "visible", pointerLockElement: null, fonts: { ready: Promise.resolve(), load: () => Promise.resolve([]), add: nothing },
    hasFocus: () => true, exitPointerLock: nothing,
    createElement: (t) => new Element(t), createElementNS: (_, t) => new Element(t), createTextNode: () => new Element("text"),
    getElementById(id) { if (!ids.has(id)) ids.set(id, new Element(id === "game" ? "canvas" : "div")); return ids.get(id); },
  });
  const localStorage = new Proxy({
    getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => void saved.set(k, String(v)), removeItem: (k) => void saved.delete(k), clear: () => saved.clear(),
  }, { ownKeys: () => [...saved.keys()], getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) });
  const window = {
    innerWidth: 1280, innerHeight: 720, devicePixelRatio: 1, document, localStorage,
    addEventListener(k, f) { if (!listeners.has(k)) listeners.set(k, new Set()); listeners.get(k).add(f); },
    removeEventListener(k, f) { listeners.get(k)?.delete(f); },
    dispatchEvent(e) { for (const f of listeners.get(e.type) ?? []) f(e); return true; },
    setTimeout: () => 0, clearTimeout: nothing, setInterval: () => 0, clearInterval: nothing,
    matchMedia: () => ({ matches: false, addEventListener: nothing }),
    getComputedStyle: () => style(),
  };
  window.window = window.self = window;
  const dice = Object.create(null);
  for (const k of Object.getOwnPropertyNames(Math)) dice[k] = Math[k];
  dice.random = random;
  const said = [];
  const hear = (...a) => void (said.length < 200 && said.push(a.map((x) => x?.message ?? String(x)).join(" ").slice(0, 200)));
  return {
    said, console: { log: hear, warn: hear, error: hear, info: hear, debug: hear },
    window, document, localStorage, Math: dice, Renderer,
    performance: { now: () => now, mark: nothing, measure: nothing },
    location: { search, href: `http://localhost/${search}`, origin: "http://localhost", hash: "", reload: nothing },
    navigator: { userAgent: "harness", platform: "", language: "en", maxTouchPoints: 0, xr: undefined },
    requestAnimationFrame: (f) => frames.push(f),
    cancelAnimationFrame: nothing,
    /** Lets `ms` of game time pass and runs what the game asked to run next, as a screen refresh would. */
    refresh(ms) {
      now += ms;
      const due = frames;
      frames = [];
      for (const f of due) f(now);
    },
    key(type, code, key = code) { window.dispatchEvent({ type, code, key, repeat: false, preventDefault: nothing, stopPropagation: nothing }); },
  };
}

/** Repeatable luck (mulberry32), so the same seed always gives the same game. */
export function dice(seed) {
  let t = seed >>> 0;
  return () => {
    t = (t + 0x6d2b79f5) >>> 0;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}
