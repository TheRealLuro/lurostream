// Films the player in the real game, one perfectly even frame after another:
//   node games/film.mjs dropper out.mp4 40 "level=38&seed=5&crowd=busy"  [player.json] [skip seconds]
import { spawn } from "node:child_process";
import { open } from "./lib/film.mjs";

const [game, out, seconds = "30", query = "level=1&seed=1&crowd=normal", player, skip = "0"] = process.argv.slice(2);
const film = await open(game, query, player ? { player } : {});
const wait = (n) => film.run(`(async () => { for (let i = 0; i < ${n}; i++) { __harness.refresh(1000 / 60); if (i % 30 === 0) await new Promise((r) => setTimeout(r)); } })()`);
await wait(Number(skip) * 60);
const made = spawn("ffmpeg", ["-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", "60", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], { stdio: ["pipe", "inherit", "inherit"] });
for (let f = 0; f < Number(seconds) * 60; f++) {
  await film.run("__harness.refresh(1000 / 60)");
  if (!made.stdin.write(await film.picture(90))) await new Promise((r) => made.stdin.once("drain", r));
}
made.stdin.end();
await new Promise((r) => made.once("exit", r));
console.log(out, JSON.stringify(await film.run("(() => { const f = __harness.me.facts(); return { points: f.points, progress: f.progress }; })()")), film.problems.length ? film.problems : "no page errors");
await film.close();
