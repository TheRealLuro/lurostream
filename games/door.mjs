// The link for stream programs. It stays open as long as the hub does, whether a game runs or not: TikTok LIVE Studio opens a link once, and if
// nothing answers then, the picture stays empty until somebody removes the link and adds it again. The page here waits, and shows the game by itself.
// Everything else is passed on to the game that runs, see watch.mjs.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** The address that stream programs and Hype My Stream know, and the one of the game behind it. */
export const DOOR = 7410, GAME = 7412;
const HERE = path.dirname(fileURLToPath(import.meta.url));

/**
 * The page for a stream program. The game is always drawn in its own shape and then fills whatever size the program opens the link in. TikTok LIVE
 * Studio starts with 800 x 600, and never opens a page higher than the screen. Laid over the whole picture there, it has the right shape again.
 * With ?window=1 it keeps its shape instead, with black beside it.
 */
export const FRAME = `<!doctype html><meta charset="utf-8"><title>LUROSTREAM</title><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}iframe{position:absolute;left:0;top:0;border:0;transform-origin:0 0}p{position:absolute;inset:0;margin:auto;height:1.2em;text-align:center;font:600 6vmin system-ui;color:#8b93a1}</style><iframe allow="autoplay" hidden></iframe><p hidden>Starting soon</p><script>
const f = document.querySelector("iframe"), p = document.querySelector("p"), q = new URLSearchParams(location.search), alone = q.has("window");
const more = (q.has("phone") ? "&phone=1" : "") + (q.get("sound") === "game" ? "&sound=game" : "");
let shape = [9, 16], shown = null, missing = 0;
const fit = () => { const W = innerWidth, H = innerHeight, [x, y] = shape; if (!W || !H) return;
  const w = Math.round(Math.min(x > y ? 1920 : 1080, alone ? Math.min(W, H * x / y) : Math.max(W, H * x / y))), h = Math.round(w * y / x), k = Math.min(W / w, H / h);
  f.style.width = w + "px"; f.style.height = h + "px"; f.style.transform = alone ? \`translate(\${(W - w * k) / 2}px,\${(H - h * k) / 2}px) scale(\${k})\` : \`scale(\${W / w},\${H / h})\`; };
const look = async () => {
  let up = null; try { const r = await fetch("/_up", { cache: "no-store" }); if (r.ok) up = await r.json(); } catch { /* the hub is closed */ }
  if (up) { missing = 0; p.hidden = true; if (up.boot !== shown) { shown = up.boot; shape = up.wide ? [16, 9] : [9, 16]; f.src = up.src + more; f.hidden = false; fit(); } }
  else if (++missing > 2) { if (shown) { shown = null; f.src = "about:blank"; f.hidden = true; } p.hidden = missing < 7; }
  setTimeout(look, 1000); };
look(); addEventListener("resize", fit);
</script>`;
/** Only the voice, so that a stream program has a fader for it. It belongs to /stream?sound=game. */
export const VOICE = `<!doctype html><meta charset="utf-8"><title>voice</title><script type="module">import { voice } from "/_watch/sound.mjs"; voice();</script>`;

export function door({ port = DOOR, game = GAME } = {}) {
  const server = http.createServer((q, a) => {
    const { pathname } = new URL(q.url, "http://127.0.0.1"), give = (body, type) => { a.writeHead(200, { "content-type": type, "cache-control": "no-store" }); a.end(body); };
    if (pathname === "/stream") return give(FRAME, "text/html; charset=utf-8");
    if (pathname === "/voice") return give(VOICE, "text/html; charset=utf-8");
    const own = /^\/_watch\/([\w-]+\.m?js)$/.exec(pathname);
    if (own) return fs.readFile(path.join(HERE, "watch", own[1]), (e, d) => { if (e) { a.writeHead(404); return a.end(); } give(d, "text/javascript"); });
    const on = http.request({ host: "127.0.0.1", port: game, path: q.url, method: q.method, headers: q.headers }, (r) => { a.writeHead(r.statusCode, r.headers); a.flushHeaders(); r.pipe(a); r.on("error", () => a.destroy()); });
    on.on("error", () => { if (a.headersSent) return a.destroy(); a.writeHead(503, { "cache-control": "no-store" }); a.end(); }); // no game runs right now
    a.on("close", () => on.destroy()); q.pipe(on);
  });
  server.requestTimeout = 0; // the voice is one long request
  return new Promise((ok, bad) => server.once("error", bad).listen(port, "127.0.0.1", () => ok(server)));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  if (process.argv.includes("--with-parent")) process.stdin.on("end", () => process.exit(0)).on("error", () => process.exit(0)).resume();
  // While a stream that was started without the hub holds the address, this one waits for it.
  for (;;) { try { await door(); break; } catch (e) { if (e.code !== "EADDRINUSE") throw e; await new Promise((r) => setTimeout(r, 1000)); } }
}
