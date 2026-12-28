// Runs the on-screen game in a hidden Chrome window with a clock that moves one frame at a time, so a film of it
// is perfectly even however busy the PC is. Also used to check that drawing on and drawing off play the same.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { serve, CHROME } from "../watch.mjs";

export async function open(game, query, { player, mine, width = 1280, height = 720, before } = {}) {
  const server = await serve(game, { port: 0, ...(player ? { player } : {}), ...(mine ? { mine } : {}) });
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "film-"));
  const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${home}`, `--window-size=${width},${height}`, "--hide-scrollbars", "--mute-audio", "--autoplay-policy=no-user-gesture-required", "--no-first-run", "--use-angle=d3d11", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const where = await new Promise((ok, bad) => {
    let said = ""; const t = setTimeout(() => bad(new Error("Chrome did not start: " + said.slice(-300))), 20000);
    chrome.stderr.on("data", (d) => { said += d; const m = /ws:\/\/[^\s]+/.exec(said); if (m) { clearTimeout(t); ok(m[0]); } });
  });
  const socket = new WebSocket(where), waiting = new Map(), problems = [];
  await new Promise((ok, bad) => { socket.onopen = ok; socket.onerror = bad; });
  let id = 0, session;
  socket.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id) { const w = waiting.get(d.id); waiting.delete(d.id); d.error ? w.bad(new Error(d.error.message)) : w.ok(d.result); }
    else if (d.method === "Runtime.exceptionThrown") problems.push(d.params.exceptionDetails.exception?.description?.slice(0, 300) ?? d.params.exceptionDetails.text);
  };
  const call = (method, params = {}) => new Promise((ok, bad) => { waiting.set(++id, { ok, bad }); socket.send(JSON.stringify({ id, method, params, ...(session ? { sessionId: session } : {}) })); });
  const { targetId } = await call("Target.createTarget", { url: "about:blank" });
  session = (await call("Target.attachToTarget", { targetId, flatten: true })).sessionId;
  await call("Page.enable"); await call("Runtime.enable");
  await call("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  const run = async (code) => {
    const r = await call("Runtime.evaluate", { expression: code, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.slice(0, 400) ?? r.exceptionDetails.text);
    return r.result.value;
  };
  // With `before` the page runs on the real clock and is connected to the server, and `before` gets the address first.
  await before?.(`http://127.0.0.1:${server.address().port}`);
  await call("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/?${before ? "" : "steady&"}${query}` });
  for (let i = 0; ; i++) {
    if (await run("!!window.__harness?.ready").catch(() => false)) break;
    if (i > 150) throw new Error("the game did not start: " + problems.join(" | "));
    await new Promise((r) => setTimeout(r, 100));
  }
  return {
    run, problems, server,
    /** A real key or mouse event, as if someone sat at the PC. */
    hands: (method, params) => call(`Input.${method}`, params),
    picture: async (quality = 88) => Buffer.from((await call("Page.captureScreenshot", { format: "jpeg", quality, optimizeForSpeed: true })).data, "base64"),
    async close() {
      socket.close(); chrome.kill(); server.close(); server.closeAllConnections();
      await new Promise((r) => (chrome.exitCode !== null ? r() : chrome.once("exit", r)));
      for (let i = 0; i < 5; i++) try { fs.rmSync(home, { recursive: true, force: true }); break; } catch { await new Promise((r) => setTimeout(r, 300)); }
    },
  };
}
