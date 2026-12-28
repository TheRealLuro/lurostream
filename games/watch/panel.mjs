// A small panel with what the player sees and what its hand is doing. Press H to hide it.
const R = 112;
export function panel(page, me, book) {
  const box = Object.assign(document.createElement("div"), { id: "player-panel" }), { tap } = page;
  box.innerHTML = `<style>#player-panel{position:fixed;right:18px;bottom:18px;width:190px;padding:12px 14px;border-radius:14px;background:#0b1020cc;color:#e8eefc;font:600 12px/1.55 system-ui,sans-serif;z-index:50;pointer-events:none}
#player-panel canvas{display:block;margin:0 auto 8px;width:112px;height:112px}#player-panel b{float:right;font-variant-numeric:tabular-nums}</style><canvas width="224" height="224"></canvas><div></div>`;
  document.body.append(box);
  const pen = box.querySelector("canvas").getContext("2d"), text = box.querySelector("div");
  box.hidden = ["nopanel", "stream"].some((k) => new URLSearchParams(location.search).has(k));
  window.addEventListener("keydown", (e) => { if (e.key === "h") box.hidden = !box.hidden; });
  const dot = (x, y, r, c) => { pen.fillStyle = c; pen.beginPath(); pen.arc(x, y, r, 0, 7); pen.fill(); };
  const line = (x, y, to, down) => { pen.strokeStyle = "#ffd23f"; pen.lineWidth = 6; pen.lineCap = "round"; pen.beginPath(); pen.moveTo(x, y); pen.lineTo(x + to, y + down); pen.stroke(); };
  const rows = (list) => { text.innerHTML = list.map(([a, b]) => `${a}<b>${b}</b>`).join("<br>"); };
  let n = 0;

  function shaft() {
    const a = me.alive ? me.ahead(0) : null, b = tap.me, h = me.hand.at, at = (v) => R + v * 10.4;
    pen.clearRect(0, 0, 224, 224);
    pen.lineWidth = 3; pen.strokeStyle = "#ffffff40"; pen.beginPath(); pen.arc(R, R, 104, 0, 7); pen.stroke();
    if (a) for (const g of a.gaps.slice(0, 6)) dot(at(a.x + g[0]), at(a.z + g[1]), 7, "#2ee6a6");
    dot(at(b.x), at(b.z), 9, "#ffffff");
    line(at(b.x), at(b.z), h[0] * 46, h[1] * 46);
    if (n % 6 === 0) rows(a ? [[`Next: ${a.layer.kind}`, `${a.seconds.toFixed(1)} s`], ["Nearest gap", `${a.gaps[0] ? a.gaps[0][2].toFixed(1) : "-"} m`], ["Passed", `${b.next} / ${tap.plan.layers.length}`]] : [[tap.mode, ""], ["&nbsp;", ""], ["&nbsp;", ""]]);
  }

  // The garden from above: what is left to do, the player, and anything viewers brought.
  const map = new ImageData(224, 224), sheet = new OffscreenCanvas(224, 224), draw = sheet.getContext("2d");
  function garden() {
    const f = tap.field, side = tap.SIDE, grass = !!f.mask, at = (v) => ((v + tap.HALF) / (2 * tap.HALF)) * 224;
    if (n % 15 === 0) {
      for (let y = 0, i = 0; y < 224; y++) for (let x = 0; x < 224; x++, i += 4) {
        const c = Math.floor(((y + 0.5) / 224) * side) * side + Math.floor(((x + 0.5) / 224) * side), v = grass ? (f.mask[c] === 255 ? 1 : 0.12) : Math.min(1, 0.12 + f.count[c] / 14);
        map.data[i] = grass ? 60 * v : 235 * v; map.data[i + 1] = grass ? 210 * v : 140 * v; map.data[i + 2] = grass ? 90 * v : 50 * v; map.data[i + 3] = 255;
      }
      draw.putImageData(map, 0, 0);
    }
    pen.drawImage(sheet, 0, 0);
    if (tap.shredders) for (const s of tap.shredders) if (!s.away) dot(at(s.group.position.x), at(s.group.position.z), 7, s.jammed ? "#ff4d5e" : "#5ab0ff");
    for (const v of me.movers) dot(at(v.x), at(v.z), 5, "#ff8ad8");
    line(at(me.x), at(me.z), -Math.sin(me.yaw) * 22, -Math.cos(me.yaw) * 22);
    dot(at(me.x), at(me.z), 7, "#ffffff");
    if (n % 6) return;
    const keys = { KeyW: "W", KeyA: "A", KeyS: "S", KeyD: "D", ShiftLeft: "Run", KeyF: "F" };
    rows([[tap.shredders ? "Leaves left" : "Grass left", f.left.toLocaleString("en")], ["Speed", `${Math.hypot(me.speed.x, me.speed.z).toFixed(1)} m/s`], ["Keys", Object.keys(keys).filter((k) => me.keys[k].down).map((k) => keys[k]).join(" ") || "-"], ...(book ? [["Recorded", `${Math.floor(book.seconds / 60)}:${String(Math.floor(book.seconds % 60)).padStart(2, "0")}`]] : [])]);
  }
  return () => { if (box.hidden) return; tap.plan ? shaft() : garden(); n++; };
}
