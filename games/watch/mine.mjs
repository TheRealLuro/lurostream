// The owner plays, and the player's hand copies theirs. Everything the player would sense is worked out as always, so what is written
// down here can be learned from directly: what it saw, and what a person did about it.
const PIXEL = 0.0023, SOFT = 12; // the same as the player's own hand in walker.mjs
const SAME = { ArrowUp: "KeyW", ArrowDown: "KeyS", ShiftRight: "ShiftLeft" };
export const HANDS = ["walk", "side", "run", "turn", "blow"];

/** Lets `me` follow the owner's real mouse and keys. Gives a function that says what the owner's hands are doing right now. */
export function mirror(me, page = window, locked = () => !!document.pointerLockElement) {
  const TURN = me.turns, down = new Set(), hand = me.mouse;
  let pixels = 0, big = 0, engine = false;
  const on = (type, f) => page.addEventListener(type, (e) => { if (e.isTrusted) f(e); }, true);
  on("keydown", (e) => { if (e.code === "KeyE" && !e.repeat) engine = !engine; down.add(SAME[e.code] ?? e.code); });
  on("keyup", (e) => down.delete(SAME[e.code] ?? e.code));
  on("mousedown", () => { if (locked()) down.add("mouse"); });
  on("mouseup", () => down.delete("mouse"));
  on("blur", () => down.clear());
  on("mousemove", (e) => {
    if (!locked()) return;
    const far = Math.abs(e.movementX), jump = far > 150 && far > big * 6 + 60; // the browser sometimes reports a wild jump, which the games leave out too
    if (!jump) { big = far; pixels += e.movementX; }
  });
  me.stepFree = () => [0, 0];
  me.press = (code) => {
    const k = me.keys[code], now = down.has(code) || (code === "Space" && (down.has("mouse") || engine));
    if (k.down !== now) { k.down = now; k.since = 0; if (code !== "KeyF") me.fuss.keys++; }
  };
  hand.move = (dt) => {
    const time = Math.max(dt, 1e-3), arrows = ((down.has("ArrowRight") ? 1 : 0) - (down.has("ArrowLeft") ? 1 : 0)) * (1.9 / TURN), rate = (pixels * PIXEL) / TURN / time + arrows, was = hand.at[0];
    pixels = 0;
    hand.at[0] += (rate - hand.at[0]) * (1 - Math.exp(-dt * SOFT));
    hand.speed[0] = (hand.at[0] - was) / time;
  };
  const held = (code) => (me.keys[code].down ? 1 : 0);
  return () => [held("KeyW") - held("KeyS"), held("KeyD") - held("KeyA"), held("ShiftLeft") * 2 - 1, hand.at[0], held("Space") * 2 - 1];
}

/**
 * Writes the game down on this PC, ten times a second, two seconds at a time. Two files side by side: `.bin` has the numbers the player
 * senses and the owner's hands, ready to learn from. `.jsonl` has the same moments by name: position, turning, speed, points, events.
 */
export function notebook(game, senses, turns = 1.8, post = (kind, body, name, last) => fetch(`/_mine?name=${name}&kind=${kind}`, { method: "POST", body, keepalive: last }).then((r) => r.text())) {
  const wide = senses.length + HANDS.length, page = new Float32Array(wide * 20), name = `${game}-${new Date().toISOString().replace(/\D/g, "").slice(0, 14)}`;
  let n = 0, count = 0, lines = [], chain = Promise.resolve();
  const later = (kind, body, last = false) => { chain = chain.then(() => post(kind, body, name, last)).catch((e) => console.warn("not written down:", e)); };
  /** `last`: the window is closing, so the browser has to finish this by itself. */
  const send = (last = false) => { if (!n) return; later("bin", page.slice(0, n * wide), last); later("jsonl", lines.join(""), last); n = 0; lines = []; };
  later("json", JSON.stringify({ game, every: 0.1, turns, senses, hands: HANDS }));
  return {
    name,
    write(sensed, hands, facts) {
      page.set(sensed, n * wide); page.set(hands, n * wide + senses.length);
      lines.push(JSON.stringify({ moment: count, hands: Object.fromEntries(HANDS.map((h, i) => [h, +hands[i].toFixed(3)])), ...facts }, (_, v) => (typeof v === "number" ? +v.toFixed(3) : v)) + "\n");
      count++;
      if (++n === 20) send();
    },
    send,
    get seconds() { return count / 10; },
  };
}
