// What works on this PC, what is missing, and how to get it. Changes nothing.   node doctor.mjs
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url)), at = (p) => path.join(root, p), has = (p) => fs.existsSync(at(p));
const run = (cmd, ...args) => { const r = spawnSync(cmd, args, { encoding: "utf8", timeout: 20000, windowsHide: true }); return r.error || r.status ? "" : (r.stdout || r.stderr).trim().split("\n")[0]; };
const list = (p, end) => { try { return fs.readdirSync(at(p)).filter((f) => f.endsWith(end)); } catch { return []; } };

const card = run("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"), memory = Number(card.split(",")[1] ?? 0) / 1024;
const uv = run("uv", "--version"), ffmpeg = run("ffmpeg", "-version").split(" ").slice(0, 3).join(" "), cargo = run("cargo", "--version"), python = run("python", "--version");
const browser = ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find((p) => fs.existsSync(p));
const lines = list("data/lines", ".json").flatMap((f) => { try { const l = JSON.parse(fs.readFileSync(at(`data/lines/${f}`), "utf8")); return l.status === "kept" ? [l.line] : []; } catch { return []; } });
const minutes = lines.reduce((sum, l) => sum + l.seconds, 0) / 60, written = lines.filter((l) => l.text).length;
const voices = list("data/voices", ".gguf"), players = list("games/players", ".json").filter((f) => !f.endsWith("-last.json"));
const models = "uv run --script workers/get_models.py";

const node = Number(process.versions.node.split(".")[0]);
const row = (name, ok, found, how) => ({ name, ok: Boolean(ok), found, how });
const gpu = (gb) => row(`NVIDIA card with ${gb} GB`, memory >= gb - 0.5, card || "none found", `Needs an NVIDIA card with about ${gb} GB of memory`);
const parts = {
  "Train players for games": [
    row("Node 22 or newer", node >= 22, process.version, "https://nodejs.org"),
    row("uv", uv, uv, "https://docs.astral.sh/uv/getting-started/installation"),
    row("Games of Hype My Stream (not needed for the starter game)", list("tools/hms-games", ".zip").length >= 3, "tools/hms-games", "node games/get.mjs"),
    row("Chrome or Edge, to watch a player", browser, browser, "https://www.google.com/chrome"),
  ],
  "The hub, to record and to talk to the voice": [
    row("Windows", process.platform === "win32", os.version(), "The hub is made for Windows"),
    row("Rust", cargo, cargo, "https://rustup.rs, with the Visual Studio C++ build tools"),
    row("lurostream.exe", has("lurostream.exe"), "built", "powershell -ExecutionPolicy Bypass -File build.ps1"),
    row("ffmpeg", ffmpeg, ffmpeg, "winget install Gyan.FFmpeg"),
  ],
  "Speak with a voice": [gpu(4), row("Voice engine files", has("models/qwen3-tts-gguf/qwen-talker-1.7b-customvoice-Q8_0.gguf"), "models/qwen3-tts-gguf", `${models} speak`)],
  "Train your own voice": [
    gpu(12), row("Python", python, python, "https://www.python.org"),
    row("Training models", has("models/Qwen3-TTS-12Hz-1.7B-Base/model.safetensors") && has("models/Qwen3-TTS-12Hz-1.7B-CustomVoice/model.safetensors") && list("models/voice-anchors", ".json").length >= 2, "models", `${models} train`),
    row("Recordings, 10 minutes or more", minutes >= 10, `${minutes.toFixed(1)} minutes in ${lines.length} answers`, "Record in the Collect tab of the hub. See docs/DATA.md"),
    row("Text of the recordings", lines.length && written === lines.length, `${written} of ${lines.length}`, "Press Write out in the Checklist tab"),
    row("A trained voice", voices.length, voices.join(", "), "Press Train in the Train tab"),
  ],
  "Let it answer chat in your words": [
    gpu(8), row("A language model and llama.cpp", (has("models/qwen/Qwen3.5-9B-Ultra-Uncensored-Heretic-Q4_K_M.gguf") || has("models/luro/luro-nemotron-bolt-e4b-Q4_K_M.gguf")) && has("tools/llama.cpp/llama-server.exe"), "models, tools/llama.cpp", `${models} brain`),
    row("Sentence model", has("models/all-MiniLM-L6-v2/model.onnx"), "models/all-MiniLM-L6-v2", `${models} brain`),
    row("Your answers with their text", written >= 40, `${written} answers`, "It copies how you answer, from the same recordings. 40 or more"),
  ],
  "Stream with it": [
    gpu(12), row("A trained player", players.length, players.join(", "), "uv run --script games/train.py strimmer --minutes 30"),
    row("TikTok connector (only for real comments and gifts)", has("tools/tiktok/node_modules/tiktok-live-connector/package.json"), "tools/tiktok", "npm install --ignore-scripts --prefix tools/tiktok tiktok-live-connector@2.4.0"),
  ],
};
if (process.argv.includes("--json")) console.log(JSON.stringify(parts, null, 1));
else {
  for (const [title, rows] of Object.entries(parts)) {
    console.log(`\n${title}`);
    for (const r of rows) console.log(r.ok ? `  ok       ${r.name}${r.found ? `: ${r.found}` : ""}` : `  MISSING  ${r.name}. ${r.how}`);
  }
  console.log(`\nTrained players: ${players.length ? players.join(", ") : "none yet"}`);
}
