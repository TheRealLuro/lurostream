// The owner's real TikTok LIVE: every gift goes to the game with its coins, and every comment to the talker. It only reads, and it needs no login.
// The connector (tiktok-live-connector 2.4.0, MIT) asks Euler Stream to sign the connection. That service gets the TikTok name and nothing else.
// Install it once:   npm install --ignore-scripts --prefix tools/tiktok tiktok-live-connector@2.4.0
// Try it:            node games/tiktok.mjs <TikTok name>
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url)), PACKAGE = path.join(HERE, "../tools/tiktok/node_modules/tiktok-live-connector/dist/index.js");
const AGAIN = { offline: 20, ended: 20, dropped: 3, busy: 120, trouble: 30 }; // seconds until the next try
const OLD = 10; // seconds: what was written before the connection opened is not answered

export const nameOf = (text) => String(text ?? "").trim().replace(/^https?:\/\/(www\.)?tiktok\.com\//i, "").replace(/^@+/, "").replace(/[/?].*$/, "");
const id = (m) => { const v = m?.common?.msgId ?? m?.msgId; return v && String(v) !== "0" ? String(v) : null; };
const who = (m) => String(m?.user?.nickname || m?.user?.displayId || m?.user?.uniqueId || "").trim().slice(0, 32) || "A viewer";

/** What a gift message says: who, which gift, its coins, and how many are in the combo so far. */
export function giftOf(m) {
  const g = m.gift ?? m.extendedGiftInfo ?? {}, combo = Number(g.type ?? m.giftType ?? 0) === 1;
  return { user: who(m), gift: String(g.name || m.giftName || "Gift").slice(0, 40), coins: Math.max(0, Number(g.diamondCount ?? g.diamond_count ?? m.diamondCount ?? 0) || 0),
    count: Math.max(1, Number(m.repeatCount) || 1), over: !combo || Boolean(Number(m.repeatEnd ?? 0)), key: `${m.user?.id ?? who(m)}:${m.giftId ?? g.id}:${m.groupId ?? ""}`, id: id(m) };
}

/** What a comment says, or null if there is nothing to answer. */
export function commentOf(m, since) {
  let at = Number(m?.common?.createTime ?? m?.createTime) || 0; if (at && at < 1e12) at *= 1000;
  const text = String(m.content ?? m.comment ?? "").replace(/\s+/g, " ").trim().slice(0, 200);
  return !text || (at && at < since - OLD * 1000) ? null : { user: who(m), text, id: id(m) };
}

/** Who just came in, or null: nobody without a name, not the owner, and not somebody who only subscribed. */
export function joinOf(m, owner = "") {
  if (Number(m?.action ?? 1) !== 1 || !(m?.user?.nickname || m?.user?.displayId || m?.user?.uniqueId)) return null;
  const own = [m.user.displayId, m.user.uniqueId].some((n) => n && String(n).toLowerCase() === owner.toLowerCase());
  return own ? null : { user: who(m), id: id(m) };
}

/** Adds up combos. The first gift counts at once, so the viewer sees that it worked, and the rest counts as one bigger gift when the combo is over. */
export class Combos {
  open = new Map();
  constructor(pay) { this.pay = pay; }
  gift(g, now = Date.now()) {
    const c = this.open.get(g.key) ?? { ...g, paid: 0, count: 0 };
    c.count = Math.max(c.count, g.count); c.at = now;
    if (!c.paid) { c.paid = g.over ? c.count : 1; this.pay({ user: g.user, gift: g.gift, coins: g.coins * c.paid }); }
    if (g.over) this.end(g.key, c); else this.open.set(g.key, c);
  }
  end(key, c) { this.open.delete(key); if (c.count > c.paid) this.pay({ user: c.user, gift: c.gift, coins: c.coins * (c.count - c.paid) }); }
  /** TikTok does not always say that a combo is over. */
  tick(now = Date.now()) { for (const [key, c] of this.open) if (now - c.at > 6000) this.end(key, c); }
}

/** Says in plain words what went wrong, and how long to wait. */
export function reason(e) {
  const t = `${e?.name ?? ""} ${e?.message ?? e}`.toLowerCase();
  if (/offline|isn't online|not online|not live|live has ended|missing room ?id|failed to retrieve room id/.test(t)) return ["offline", "Waiting until you go live"];
  if (/invalid.*unique ?id|uniqueid.*invalid/.test(t)) return ["trouble", "TikTok does not know this name"];
  if (/rate ?limit|too many connections/.test(t)) return ["busy", "The free connection service is busy. Trying again in two minutes"];
  if (/captcha|blocked/.test(t)) return ["busy", "TikTok blocks the connection for now. Trying again in two minutes"];
  if (/enotfound|econn|etimedout|eai_again|timed out|timeout|network/.test(t)) return ["trouble", "TikTok cannot be reached. Check your internet"];
  return ["trouble", `TikTok refused the connection: ${String(e?.message ?? e).replace(/\s+/g, " ").slice(0, 160)}`];
}

async function connection(name) {
  if (!fs.existsSync(PACKAGE)) throw Object.assign(new Error("The TikTok connector is not installed. See games/README.md"), { fatal: true });
  const { TikTokLiveConnection } = await import(pathToFileURL(PACKAGE).href);
  return new TikTokLiveConnection(name, { processInitialData: false, fetchRoomInfoOnConnect: true, enableExtendedGiftInfo: false, webClientOptions: { timeout: { request: 15000 } }, wsClientOptions: { handshakeTimeout: 15000 } });
}

/** Stays connected until `stop` is called, also before the owner goes live and after a break. `tell` gets {state, why, gifts, comments}. */
export function follow(name, { gift, comment, join = () => {}, followed = () => {}, tell = () => {}, connect = connection, wait = (s) => new Promise((r) => setTimeout(r, s * 1000)) }) {
  const seen = new Set(), at = { state: "connecting", why: "", gifts: 0, comments: 0 }, say = (more) => { Object.assign(at, more); tell({ ...at }); };
  const combos = new Combos((g) => { say({ gifts: at.gifts + 1 }); gift(g); }), clock = setInterval(() => combos.tick(), 1000);
  let on = true, open = null, wake = () => {};
  const fresh = (key) => { if (!key) return true; if (seen.has(key)) return false; seen.add(key); if (seen.size > 5000) seen.delete(seen.values().next().value); return true; };
  const safe = (f) => (m) => { try { f(m); } catch { /* one strange message must not end the stream */ } };
  const done = (async () => {
    while (on) {
      let next;
      try {
        const c = (open = await connect(name)), since = Date.now();
        const closed = new Promise((r) => { c.on("streamEnd", () => r("ended")); c.on("disconnected", () => r("dropped")); wake = () => r("stopped"); });
        c.on("error", () => {}); // it also comes as "disconnected" when it matters
        c.on("gift", safe((m) => { const g = giftOf(m); if (fresh(g.id)) combos.gift(g); }));
        c.on("chat", safe((m) => { const t = commentOf(m, since); if (t && fresh(t.id)) { say({ comments: at.comments + 1 }); comment({ user: t.user, text: t.text }); } }));
        c.on("roomUser", safe((m) => { const n = Number(m.viewerCount ?? m.total ?? NaN); if (Number.isFinite(n)) at.viewers = n; }));
        c.on("member", safe((m) => { const j = joinOf(m, name); if (j && fresh(j.id)) join({ user: j.user, viewers: at.viewers ?? null }); }));
        c.on("follow", safe((m) => { if (m?.user && fresh(id(m)) && fresh(`follow ${who(m)}`)) followed({ user: who(m), viewers: at.viewers ?? null }); })); // whoever follows, leaves and follows again is thanked once
        await c.connect(); if (!on) break;
        say({ state: "live", why: "" });
        next = await closed;
        if (next === "ended") say({ state: "waiting", why: "Your live has ended" }); else if (on) say({ state: "waiting", why: "The connection was lost. Trying again" });
      } catch (e) {
        const [kind, why] = reason(e); next = kind; say({ state: kind === "offline" ? "waiting" : "trouble", why: e?.fatal ? e.message : why });
        if (e?.fatal) break;
      }
      try { await open?.disconnect(); } catch { /* it was closed already */ }
      if (on) await wait(AGAIN[next] ?? AGAIN.trouble);
    }
  })();
  say({});
  return { at, done, stop() { on = false; clearInterval(clock); wake(); try { Promise.resolve(open?.disconnect()).catch(() => {}); } catch { /* not open */ } } };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const name = nameOf(process.argv[2]); if (!name) { console.log("node games/tiktok.mjs <TikTok name>"); process.exit(1); }
  follow(name, { gift: (g) => console.log(`gift: ${g.user} sent ${g.gift}, ${g.coins} coins`), comment: (c) => console.log(`${c.user}: ${c.text}`), tell: (s) => { if (s.state !== "live" || !s.comments) console.log(s.state, s.why); } });
}
