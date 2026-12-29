// The owner plays, and the player's hand copies theirs. Everything the player would sense is worked out as always, so what is written
// down here can be learned from directly: what it saw, and what a person did about it.
const PIXEL = 0.0023, SOFT = 12; // the same as the player's own hand in walker.mjs
const SAME = { ArrowUp: "KeyW", ArrowDown: "KeyS", ShiftRight: "ShiftLeft" };
export const HANDS = ["walk", "side", "run", "turn", "blow"];

/** Build one flat, strictly typed tabular RL transition row (without nested objects). */
export function flattenTabularRow({
  sessionId,
  episodeId = 1,
  stepIdx = 0,
  timestampMs = Date.now(),
  game,
  map,
  sensed,
  hands,
  facts = {},
  rl = {},
  gifts = [],
  isLiveStream = false,
}) {
  const pos = facts.position ?? {};
  const rot = facts.rotation ?? {};
  const spd = facts.speed ?? {};
  const hand = facts.hand ?? {};
  const mac = facts.machine ?? {};
  const dng = facts.danger ?? {};
  const lvl = facts.levels ?? {};
  const mf = facts.map_features ?? {};
  const ev = facts.events ?? {};
  const keys = new Set(hand.keys ?? []);

  const row = {
    session_id: sessionId,
    episode_id: episodeId,
    step_idx: stepIdx,
    timestamp_ms: timestampMs,
    game,
    map: map ?? facts.map ?? (game === "leaf-blower" ? "garden" : "stadium"),
    level: lvl.level ?? 1,
    streak: lvl.streak ?? 0,
    is_live_stream: Boolean(isLiveStream),

    pos_x: +(pos.x ?? 0).toFixed(4),
    pos_y: +(pos.y ?? 0).toFixed(4),
    pos_z: +(pos.z ?? 0).toFixed(4),
    yaw_deg: +(rot.yaw ?? 0).toFixed(3),
    speed_ahead: +(sensed?.[4] ?? 0).toFixed(4),
    speed_right: +(sensed?.[5] ?? 0).toFixed(4),
    speed_total: +(spd.metres_a_second ?? 0).toFixed(4),
    turn_rate: +(rot.turning ?? 0).toFixed(4),
    sprinting: keys.has("ShiftLeft"),
    carrying_shredder: Boolean(mac.carrying_shredder),
    riding_mower: Boolean(mac.riding),
    in_jail: Boolean(dng.in_jail),

    dist_wall_m: +(mf.dist_wall_m ?? 99).toFixed(4),
    wall_label: mf.wall_label ?? "none",
    wall_ahead: +(mf.wall_ahead ?? 0).toFixed(4),
    wall_right: +(mf.wall_right ?? 0).toFixed(4),
    wall_type: +(mf.wall_type ?? 0).toFixed(3),

    dist_obstacle_m: +(mf.dist_obstacle_m ?? 99).toFixed(4),
    obstacle_label: mf.obstacle_label ?? "none",
    obstacle_ahead: +(mf.obstacle_ahead ?? 0).toFixed(4),
    obstacle_right: +(mf.obstacle_right ?? 0).toFixed(4),
    obstacle_type: +(mf.obstacle_type ?? 0).toFixed(3),

    dist_dip_m: +(mf.dist_dip_m ?? 99).toFixed(4),
    dip_label: mf.dip_label ?? "none",
    dip_ahead: +(mf.dip_ahead ?? 0).toFixed(4),
    dip_right: +(mf.dip_right ?? 0).toFixed(4),
    dip_depth_here: +(mf.dip_depth_here ?? 0).toFixed(4),
    dip_depth_ahead: +(mf.dip_depth_ahead ?? 0).toFixed(4),

    dist_boundary_m: +(mf.dist_boundary_m ?? 99).toFixed(4),
    boundary_label: mf.boundary_label ?? "none",

    dist_goal_m: +(mf.dist_goal_m ?? 99).toFixed(4),
    goal_label: mf.goal_label ?? "none",
    goal_ahead: +(mf.goal_ahead ?? 0).toFixed(4),
    goal_right: +(mf.goal_right ?? 0).toFixed(4),

    act_walk: +(hands?.[0] ?? 0).toFixed(4),
    act_side: +(hands?.[1] ?? 0).toFixed(4),
    act_run: +(hands?.[2] ?? 0).toFixed(4),
    act_turn: +(hands?.[3] ?? 0).toFixed(4),
    act_blow: +(hands?.[4] ?? 0).toFixed(4),

    key_w: keys.has("KeyW"),
    key_s: keys.has("KeyS"),
    key_a: keys.has("KeyA"),
    key_d: keys.has("KeyD"),
    key_run: keys.has("ShiftLeft"),
    key_fire: keys.has("Space"),

    reward_step: +(rl.reward_step ?? 0).toFixed(5),
    reward_points: +(rl.reward_points ?? 0).toFixed(5),
    reward_plan: +(rl.reward_plan ?? 0).toFixed(5),
    penalty_fuss: +(rl.penalty_fuss ?? 0).toFixed(5),
    score_cum: +(rl.score_cum ?? 0).toFixed(5),
    done: Boolean(rl.done),
    terminal_reason: rl.terminal_reason ?? "none",

    gift_event: gifts.length ? gifts.map((g) => g.event).join("|") : "none",
    gift_count: gifts.length,
    gift_coins: gifts.reduce((acc, g) => acc + (Number(g.coins) || 0), 0),
    gift_by: gifts[0]?.by ?? "",
  };

  const rays = mf.rays ?? [];
  for (let i = 0; i < 16; i++) {
    const id = String(i).padStart(2, "0");
    const ray = rays[i];
    row[`ray_${id}_dist_m`] = +(ray?.dist_m ?? 15).toFixed(4);
    row[`ray_${id}_label`] = ray?.label ?? "clear";
    row[`ray_${id}_kind`] = ray?.kind ?? "clear";
  }

  for (const [k, v] of Object.entries(ev)) {
    row[`event_${k}_left`] = +(Number(v) || 0).toFixed(3);
  }

  row.sense_vec = sensed ? Array.from(sensed, (v) => +Number(v).toFixed(5)) : [];
  return row;
}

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
export function notebook(game, senses, turns = 1.8, post = (kind, body, name, last) => fetch(`/_mine?name=${name}&kind=${kind}`, { method: "POST", body, keepalive: last }).then((r) => r.text()), opts = {}) {
  const wide = senses.length + HANDS.length, page = new Float32Array(wide * 20), name = `${game}-${new Date().toISOString().replace(/\D/g, "").slice(0, 14)}`;
  const sessionId = opts.sessionId || name;
  const isLiveStream = Boolean(opts.isLiveStream);
  let n = 0, count = 0, episodeId = 1, lines = [], tabLines = [], chain = Promise.resolve();
  const later = (kind, body, last = false) => { chain = chain.then(() => post(kind, body, name, last)).catch((e) => console.warn("not written down:", e)); };
  /** `last`: the window is closing, so the browser has to finish this by itself. */
  const send = (last = false) => {
    if (!n) return;
    later("bin", page.slice(0, n * wide), last);
    later("jsonl", lines.join(""), last);
    later("tabular", tabLines.join(""), last);
    n = 0;
    lines = [];
    tabLines = [];
  };
  later("json", JSON.stringify({ game, every: 0.1, turns, senses, hands: HANDS, session_id: sessionId }));
  return {
    name,
    sessionId,
    writeMap(blueprint) {
      later("map", JSON.stringify(blueprint));
    },
    write(sensed, hands, facts, rl) {
      page.set(sensed, n * wide); page.set(hands, n * wide + senses.length);
      lines.push(JSON.stringify({ moment: count, hands: Object.fromEntries(HANDS.map((h, i) => [h, +hands[i].toFixed(3)])), ...facts }, (_, v) => (typeof v === "number" ? +v.toFixed(3) : v)) + "\n");
      const tabRow = flattenTabularRow({
        sessionId,
        episodeId: facts?.episode_id ?? episodeId,
        stepIdx: count,
        timestampMs: Date.now(),
        game,
        map: facts?.map,
        sensed,
        hands,
        facts,
        rl,
        gifts: facts?.gifts ?? [],
        isLiveStream,
      });
      tabLines.push(JSON.stringify(tabRow) + "\n");
      count++;
      const done = Boolean(rl?.done);
      if (done) episodeId++;
      if (++n === 20 || done) send();
    },
    send,
    get seconds() { return count / 10; },
  };
}
