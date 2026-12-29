// Plays the owner's Strimmer recordings once more on a lawn, so that a player can learn from them with every sense it has today: where the
// grass stood beside the blade, and how far the blade was off the row the owner was walking.
//   node games/replay.mjs <folder with recordings> <folder for the result>
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { Practice, SENSES } from "./lib/strimmer.mjs";
import { ROUTE, EDGES } from "./play/route.mjs";
import { MAP_SENSES } from "./play/map_features.mjs";

const NEW = [...ROUTE, ...EDGES, ...MAP_SENSES], WIDE = 1 / 180 * Math.PI, wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/** The line through the later part of a stretch, and where the walker got onto it. The start still belongs to the turn. */
function straight(P, from, to) {
  const a = Math.round(from + (to - from) * 0.35), n = to - a + 1; let mx = 0, mz = 0, xx = 0, xz = 0, zz = 0;
  for (let k = a; k <= to; k++) { mx += P[k][0] / n; mz += P[k][1] / n; }
  for (let k = a; k <= to; k++) { const x = P[k][0] - mx, z = P[k][1] - mz; xx += x * x; xz += x * z; zz += z * z; }
  let way = 0.5 * Math.atan2(2 * xz, xx - zz), dx = Math.cos(way), dz = Math.sin(way);
  if (dx * (P[to][0] - P[from][0]) + dz * (P[to][1] - P[from][1]) < 0) { dx = -dx; dz = -dz; }
  const off = (k) => Math.abs(-(P[k][0] - mx) * dz + (P[k][1] - mz) * dx), along = (k) => (P[k][0] - mx) * dx + (P[k][1] - mz) * dz;
  const looks = (k) => P[k].length < 3 || Math.abs(wrap(Math.atan2(-Math.cos(P[k][2]), -Math.sin(P[k][2])) - Math.atan2(dz, dx))) < 0.35;
  while (from < a && (off(from) > 0.3 || !looks(from))) from++; // the feet go straight a little longer than the eyes
  while (to > a && !looks(to)) to--;
  const s = along(from), long = along(to) - s;
  return long < 6 ? null : { from, to, x: mx + s * dx, z: mz + s * dz, dx, dz, long };
}

/** Which way round the owner turned between two moments: 1 to the right, -1 to the left, 0 if it was no real turn. */
function round(P, from, to) { let s = 0; for (let k = from; k < to && k + 1 < P.length; k++) s -= wrap(P[k + 1][2] - P[k][2]); return Math.abs(s) > 1.2 ? Math.sign(s) : 0; }

/** The owner's rows: straight stretches of at least 6 m, as {from, to, x, z, dx, dz, long}. */
export function rowsOf(P) {
  const out = [], far = (a, b) => Math.hypot(P[a][0] - P[b][0], P[a][1] - P[b][1]);
  for (let i = 0; i < P.length - 5; ) {
    let j = i + 5, way = null;
    for (; j < P.length; j++) {
      const all = Math.atan2(P[j][1] - P[i][1], P[j][0] - P[i][0]), last = Math.atan2(P[j][1] - P[j - 5][1], P[j][0] - P[j - 5][0]);
      if (far(j, j - 5) < 0.8 || far(j, i) < 0.5 || Math.abs(wrap(last - all)) > 0.35 || far(j, j - 1) > 3) break;
      way = all;
    }
    if (way !== null && far(j - 1, i) >= 6) { const row = straight(P, i, j - 1); if (row) out.push(row); i = j; } else i++;
  }
  return out;
}

export async function replay(folder, name, out) {
  const about = JSON.parse(fs.readFileSync(path.join(folder, `${name}.json`), "utf8")), had = new Map(about.senses.map((n, i) => [n, i])), wide = about.senses.length + about.hands.length;
  const bytes = fs.readFileSync(path.join(folder, `${name}.bin`)), raw = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + Math.floor(bytes.length / 4 / wide) * wide * 4));
  const rows = fs.readFileSync(path.join(folder, `${name}.jsonl`), "utf8").split("\n").filter((l) => l.trim().endsWith("}")).map((l) => JSON.parse(l)), n = Math.min(rows.length, raw.length / wide);
  const p = new Practice(1, { crowd: "none" }); await p.ready(); p.begin({ fresh: true });
  const { me, tap } = p, { mods, left } = tap.events, P = rows.slice(0, n).map((r) => [r.position.x, r.position.z, r.rotation.yaw * WIDE]), parts = rowsOf(P), slower = (about.turns ?? 1.8) / me.turns, sensed = new Float32Array(SENSES.length);
  const kept = [], turn = about.senses.length + about.hands.indexOf("turn"); let part = 0, was = null, used = 0, agree = 0, looks = 0;
  for (let i = 0; i < n; i++) {
    const r = rows[i], yaw = r.rotation.yaw * WIDE, old = (k) => raw[i * wide + had.get(k)];
    for (const k of Object.keys(left)) left[k] = Math.max(0, r.events[k] ?? 0);
    mods.reach = r.machine.riding ? 1 : r.machine.reach_metres / tap.CUT; mods.reverse = left.reverse > 0;
    tap.body.position.set(P[i][0], 0, P[i][1]); tap.body.rotation.y = yaw;
    me.speed = { x: r.speed.x, z: r.speed.z, turn: r.rotation.turning * WIDE };
    me.mouse.at[0] = r.hand.mouse * slower; me.mouse.speed[0] = old("hand_speed") * 5 * slower;
    for (const [k, key] of Object.entries(me.keys)) key.down = r.hand.keys.includes(k);
    while (part < parts.length && i > parts[part].to) part++;
    const row = parts[part], begun = row && i >= row.from;
    let good = row && i > row.from - 60 && !r.machine.riding;
    if (good) {
      if (me.plan && me.plan.row?.part !== part) { me.plan.row = { ...row, part, round: round(P, i, row.from + 5), r: tap.CUT * mods.reach, lap: 0.12, way: 1, v: row.z, riding: false }; me.plan.spun = 0; }
      if (me.plan) { me.plan.given = true; me.plan.on = begun; }
    }
    me.sense(sensed);
    // Grass that viewers let grow or cut is not in the recording. Where the lawn looks different from what the owner saw, it is no use.
    let same = 0; for (let k = 0; k < 15; k++) same += sensed[SENSES.indexOf(`blade_path_${k}`)] === old(`blade_path_${k}`) ? 1 : 0;
    if (good) { looks++; if (same > 11) agree++; else good = false; }
    if (good && me.plan.given) {
      const line = new Float32Array(SENSES.length + about.hands.length);
      SENSES.forEach((k, j) => { line[j] = NEW.includes(k) || !had.has(k) ? sensed[j] : k === "hand" || k === "hand_speed" ? old(k) * slower : old(k); });
      for (let h = 0; h < about.hands.length; h++) line[SENSES.length + h] = raw[i * wide + about.senses.length + h] * (about.senses.length + h === turn ? slower : 1);
      if (kept.at(-1)?.next === i) { kept.at(-1).lines.push(line); kept.at(-1).next++; } else kept.push({ lines: [line], next: i + 1 });
      used++;
    }
    // The blade cuts on the way from the last moment to this one.
    const ahead = r.machine.riding ? 0.15 : 2.95, right = r.machine.riding ? 0 : -0.08, size = r.machine.riding ? tap.RIDE.cut : r.machine.reach_metres, [x, z] = me.fromMe(ahead, right), far = was ? Math.hypot(x - was[0], z - was[1]) : 9;
    if (!r.machine.stalled && (r.machine.blade_spin ?? 1) > 0.6) for (let k = 0, m = far < 4 ? Math.max(1, Math.ceil(far / 0.12)) : 1; k < m; k++) { const t = far < 4 ? (k + 1) / m : 1; tap.field.cutCircle(was && far < 4 ? was[0] + (x - was[0]) * t : x, was && far < 4 ? was[1] + (z - was[1]) * t : z, size); }
    was = [x, z];
  }
  fs.mkdirSync(out, { recursive: true });
  kept.filter((k) => k.lines.length >= 20).forEach(({ lines }, k) => {
    const all = new Float32Array(lines.length * lines[0].length); lines.forEach((l, i) => all.set(l, i * l.length));
    fs.writeFileSync(path.join(out, `${name}-${k}.bin`), Buffer.from(all.buffer)); fs.writeFileSync(path.join(out, `${name}-${k}.json`), JSON.stringify({ game: about.game, every: about.every, turns: me.turns, senses: SENSES, hands: about.hands }));
  });
  return { moments: n, rows: parts.length, used, agree: looks ? agree / looks : 0 };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [from, to] = process.argv.slice(2);
  fs.rmSync(to, { recursive: true, force: true });
  for (const f of fs.readdirSync(from).filter((f) => /^strimmer-\d+\.jsonl$/.test(f))) {
    const name = f.slice(0, -6), r = await replay(from, name, to);
    console.log(`${name}: ${r.moments} moments, ${r.rows} rows, ${r.used} moments to learn from; the lawn looked the same in ${Math.round(100 * r.agree)}% of them`);
  }
  process.exit(0);
}
