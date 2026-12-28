// The three web games from Hype My Stream's open-source release. They stay in tools/hms-games, unchanged.
// Every file is checked against the fingerprint they published, because the taps depend on this exact version.
import { createHash } from "node:crypto";
import { inflateRawSync } from "node:zlib";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const HOME = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../tools/hms-games");
const SOURCE = "https://github.com/hypemystream/hypemystream/releases/download/web-games-v1/";
/** `map` is the only map that is played, on the stream, by the owner and in practice: "golf", "stadium" (football) or "beach". */
export const GAMES = {
  dropper: { name: "HMS - Dropper", zip: "dropper-1.0.zip", sha256: "e6e89ad575a364d2fa1cf5e85bfeb9d4693b430aa9683ae2bbd4dd6d3a208ee8", script: "assets/index-BDGwWkIE.js" },
  strimmer: { name: "HMS - Strimmer", zip: "strimmer-1.0.zip", sha256: "8981e7e733a920f00defec30cf4dd64f9fb579364fce258ec288061765e7001d", script: "assets/index-B9yzkNlS.js", map: "stadium" },
  "leaf-blower": { name: "HMS - Leaf Blower", zip: "leaf-blower-1.0.zip", sha256: "29b8f0068ca772742a2dc986ea21b8b0998c6fcf85ce086b5e9aca89a5da024b", script: "assets/index-BLYgnLOa.js" },
};

/** Reads a zip that has already passed its fingerprint check. Only stored and deflated entries exist in these. */
function unzip(data) {
  const files = new Map();
  let end = data.length - 22;
  while (end >= 0 && data.readUInt32LE(end) !== 0x06054b50) end--;
  if (end < 0) throw new Error("not a zip file");
  let at = data.readUInt32LE(end + 16);
  for (let n = data.readUInt16LE(end + 10); n > 0; n--) {
    const how = data.readUInt16LE(at + 10), size = data.readUInt32LE(at + 20), name = data.readUInt16LE(at + 28);
    const local = data.readUInt32LE(at + 42), title = data.toString("utf8", at + 46, at + 46 + name);
    const from = local + 30 + data.readUInt16LE(local + 26) + data.readUInt16LE(local + 28);
    const body = data.subarray(from, from + size);
    if (!title.endsWith("/")) files.set(title, how === 8 ? inflateRawSync(body) : Buffer.from(body));
    at += 46 + name + data.readUInt16LE(at + 30) + data.readUInt16LE(at + 32);
  }
  return files;
}

const opened = new Map();
/** Every file of one game, by name. Throws if the zip is not the published one. */
export function files(game) {
  if (opened.has(game)) return opened.get(game);
  const g = GAMES[game];
  if (!g) throw new Error(`unknown game "${game}": use ${Object.keys(GAMES).join(", ")}`);
  const where = path.join(HOME, g.zip);
  if (!fs.existsSync(where)) throw new Error(`${g.zip} is missing. Run: node games/get.mjs`);
  const data = fs.readFileSync(where);
  if (createHash("sha256").update(data).digest("hex") !== g.sha256) throw new Error(`${g.zip} is not the published file`);
  opened.set(game, unzip(data));
  return opened.get(game);
}

export async function download() {
  fs.mkdirSync(HOME, { recursive: true });
  for (const [game, g] of Object.entries(GAMES)) {
    const where = path.join(HOME, g.zip);
    if (!fs.existsSync(where)) {
      const got = await fetch(SOURCE + g.zip);
      if (!got.ok) throw new Error(`${g.zip}: ${got.status}`);
      fs.writeFileSync(where, Buffer.from(await got.arrayBuffer()));
    }
    console.log(`${g.name}: ${files(game).size} files, checked`);
  }
}
