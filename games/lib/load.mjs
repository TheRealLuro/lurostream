// Starts a real game with nothing on screen, and gives back the numbers its tap reads.
import vm from "node:vm";
import fs from "node:fs";
import { files, GAMES } from "./files.mjs";
import { page, dice } from "./page.mjs";

const NAMES = ["window", "self", "document", "localStorage", "location", "performance", "navigator", "requestAnimationFrame", "cancelAnimationFrame",
  "Math", "addEventListener", "removeEventListener", "dispatchEvent", "setTimeout", "clearTimeout", "setInterval", "clearInterval", "matchMedia",
  "getComputedStyle", "innerWidth", "innerHeight", "devicePixelRatio", "fetch", "process", "require", "module", "requestIdleCallback",
  "MutationObserver", "ResizeObserver", "Path2D", "console",
  "__Renderer", "__tap", "__quiet"];

/** Where each tap goes, and the one thing swapped when nothing is drawn. Each piece must be found exactly once. */
export const PLACES = {
  dropper: { at: "if(Mh!==null){for(Lg(Nh??0)", renderer: "new Nu({canvas:Fh", composer: [["new Hu(Ih)", "{addPass(){},setSize(){},render(){}}"], ["new qu(new H(1,1),.28,.3,.9)", "{highPassUniforms:{smoothWidth:{}}}"], ["new Wu)", "{})"]] },
  strimmer: { at: "requestAnimationFrame(PS),addEventListener(`beforeunload`", renderer: "new Vf({canvas:sx" },
  "leaf-blower": { at: "requestAnimationFrame(nk),addEventListener(`beforeunload`", renderer: "new dp({canvas:lD" },
};

function swap(code, from, to) {
  const n = code.split(from).length - 1;
  if (n !== 1) throw new Error(`expected "${from}" once in the game, found it ${n} times`);
  return code.replace(from, () => to);
}

/** The game's own script with the tap put inside it. `quiet` also takes the drawing out. */
export function tapped(game, quiet) {
  const place = PLACES[game];
  let code = files(game).get(GAMES[game].script).toString("utf8");
  const tap = fs.readFileSync(new URL(`../taps/${game}.js`, import.meta.url), "utf8");
  code = swap(code, place.at, `;${tap}\n;${place.at}`);
  if (quiet) {
    code = swap(code, place.renderer, place.renderer.replace(/new \w+/, "new __Renderer"));
    for (const [from, to] of place.composer ?? []) code = swap(code, from, to);
    code = code.replaceAll("import.meta", "({url:'http://localhost/'})").replace(/\bimport\(/g, "__tap.none(").replace(/export\{[^}]*\};?\s*$/, "");
  }
  return code;
}

/** Pictures and 3D models are never needed for the rules, so asking for one never gets an answer. */
const missing = () => new Promise(() => {});
class Outline { moveTo() {} lineTo() {} arc() {} rect() {} closePath() {} addPath() {} bezierCurveTo() {} quadraticCurveTo() {} ellipse() {} }
class Watcher { observe() {} unobserve() {} disconnect() {} }

const compiled = new Map(), shared = {};
/** One running game. The same seed gives the same game, viewers' pushes and all. */
export function start(game, { seed = 1, search } = {}) {
  if (!compiled.has(game)) compiled.set(game, vm.compileFunction(tapped(game, true), NAMES, { filename: `${game}.js` }));
  const random = dice(seed);
  const p = page({ search: search ?? { dropper: "?level=1", strimmer: `?fresh&plain&map=${GAMES.strimmer.map}`, "leaf-blower": "?fresh&plain&q=0" }[game], random });
  let tap = null;
  const give = Object.assign((t) => (tap = t), { shared: (shared[game] ??= {}) });
  const w = p.window;
  compiled.get(game)(w, w, p.document, p.localStorage, p.location, p.performance, p.navigator, p.requestAnimationFrame, p.cancelAnimationFrame,
    p.Math, w.addEventListener, w.removeEventListener, w.dispatchEvent, w.setTimeout, w.clearTimeout, w.setInterval, w.clearInterval, w.matchMedia,
    w.getComputedStyle, 1280, 720, 1, missing, undefined, undefined, undefined, undefined, Watcher, Watcher, Outline, p.console, p.Renderer, give, true);
  if (!tap) throw new Error(`${game} started without its tap`);
  return { page: p, tap, reseed: (s) => (p.Math.random = dice(s)) };
}
