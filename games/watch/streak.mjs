// The streak under the level number: how many levels in a row without a crash, the best one ever, and who ended the last one.
const SHOWN = 6;
/** In the garden games it goes in the `corner`, because their big number is in the middle. */
export function badge(streak, KEPT = "our-best-streak", corner = false) {
  streak.best = Number(localStorage.getItem(KEPT)) || 0;
  const box = Object.assign(document.createElement("div"), { id: "streak-badge" });
  box.innerHTML = `<style>#streak-badge{position:fixed;${corner ? "top:18px;left:18px;" : "top:92px;left:50%;transform:translateX(-50%);"}z-index:20;padding:6px 18px;border-radius:999px;background:#0b1020b8;color:#fff;
font:800 17px/1.35 system-ui,sans-serif;text-align:center;pointer-events:none;transition:background .3s}#streak-badge.over{background:#d81e46e6;border-radius:18px;padding:8px 24px}
#streak-badge b{font-size:24px;color:#ffe14d;margin:0 12px 0 6px;font-variant-numeric:tabular-nums}#streak-badge small{display:block;font-size:14px;font-weight:600;opacity:.95}</style><span></span><small></small>`;
  document.body.append(box);
  const line = box.querySelector("span"), below = box.querySelector("small");
  let shown = "";
  return () => {
    const { now, best, over, clock } = streak, lost = over && now === 0 && clock - over.at < SHOWN, note = streak.line(), key = `${now} ${best} ${lost} ${note}`;
    if (key === shown) return;
    shown = key;
    if (best > (Number(localStorage.getItem(KEPT)) || 0)) localStorage.setItem(KEPT, String(best));
    box.className = lost ? "over" : "";
    line.replaceChildren();
    if (lost) line.textContent = `STREAK OVER AT ${over.levels}`;
    else line.append("STREAK", Object.assign(document.createElement("b"), { textContent: String(now) }), `BEST ${best}`);
    // Names come from viewers, so they are only ever put in as text.
    below.textContent = lost && over.by ? `${over.by.user} did it with ${over.by.event}` : lost ? "" : note;
  };
}
