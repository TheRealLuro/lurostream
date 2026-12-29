// Labeled map geometry, signed distances, and 16-ray semantic scans for Strimmer and Leaf Blower.

export const RAY_COUNT = 16;
export const RAY_MAX = 15;
const DIST_NORM = 20;

export const KIND_IDS = Object.freeze({
  clear: 0,
  wall: 1,
  obstacle: 2,
  dip: 3,
});

const WALL_TYPE = Object.freeze({
  none: 0,
  border: 0.25,
  garden_wall: 0.5,
  sideline: 0.75,
  jail_wall: 1.0,
});

const OBSTACLE_TYPE = Object.freeze({
  none: 0,
  structure: 0.2,
  tree: 0.4,
  shredder: 0.6,
  visitor: 0.8,
  water: 1.0,
});

export const MAP_SENSES = Object.freeze([
  "dist_wall", "wall_ahead", "wall_right", "wall_type",
  "dist_obstacle", "obstacle_ahead", "obstacle_right", "obstacle_type",
  "dist_dip", "dip_ahead", "dip_right", "dip_depth_here", "dip_depth_ahead",
  "dist_boundary",
  "dist_goal", "goal_ahead", "goal_right",
  ...Array.from({ length: RAY_COUNT }, (_, i) => `map_ray_${String(i).padStart(2, "0")}_dist`),
  ...Array.from({ length: RAY_COUNT }, (_, i) => `map_ray_${String(i).padStart(2, "0")}_kind`),
]);

// --- Exact static geometry extracted from HMS game bundles ---

const LB_WALLS = [
  { label: "wall_nw", ax: -29.5, az: -43.2, bx: -5.5, bz: -43.2, r: 0.75 },
  { label: "wall_ne", ax: 5.5, az: -43.2, bx: 29.5, bz: -43.2, r: 0.75 },
  { label: "wall_sw_h", ax: -43.5, az: 31, bx: -24, bz: 31, r: 0.75 },
  { label: "wall_sw_v", ax: -24, az: 31, bx: -24, bz: 44, r: 0.75 },
];

const LB_FOUNTAIN = { label: "fountain", x: 0, z: -8, r: 2.9 };
const LB_BOXES = [
  { label: "greenhouse_shed", x: 37, z: 31, hx: 5.2, hz: 3.3 },
  { label: "compost_box", x: 46.5, z: 46, hx: 2.2, hz: 1.8 },
  { label: "flower_bed_0", x: 22, z: 24, hx: 3.2, hz: 1.1 },
  { label: "flower_bed_1", x: 22, z: 29, hx: 3.2, hz: 1.1 },
  { label: "flower_bed_2", x: 22, z: 34, hx: 3.2, hz: 1.1 },
  { label: "flower_bed_3", x: 22, z: 39, hx: 3.2, hz: 1.1 },
];

const LB_WALKABLE_ZONES = [
  { label: "fountain_patio", shape: "circle", x: 0, z: -8, r: 8.2 },
  { label: "house_terrace", shape: "aabb", x: 0, z: -50.5, hx: 31, hz: 6 },
  { label: "gazebo_pad", shape: "circle", x: 38, z: 3, r: 3.7 },
  { label: "garden_patch", shape: "aabb", x: -34, z: 17, hx: 11, hz: 7.5 },
];

const LB_POND_CIRCLES = [
  [30, -22, 8.2],
  [37, -16, 5.4],
  [24, -26, 4.6],
];

function buildLeafBlowerTrees() {
  const trees = [];
  const add = (x, z, h, tint) => trees.push({ x, z, h, crown: h * 0.42, r: 0.6 * (h / 10), tint });
  [41, 31, 21, 11, -27, -36].forEach((z, n) => {
    add(-6.2, z, 9.5 + (n % 3) * 0.7, n % 2 ? 1 : 0);
    add(6.2, z, 9.8 + ((n + 1) % 3) * 0.6, n % 2 ? 2 : 1);
  });
  for (let e = 0; e < 3; e++) {
    for (let n = 0; n < 4; n++) add(-45 + n * 8.2, -35.5 + e * 8, 5.6 + ((e * 4 + n) % 3) * 0.5, (e + n) % 2 ? 3 : 4);
  }
  add(-15, 33, 12.5, 2);
  add(14, 42, 10.5, 0);
  add(13.5, 20, 11.5, 1);
  add(-17, 6, 11, 0);
  add(-44, 46, 10, 1);
  add(46, 14, 10.5, 2);
  add(24, -11, 11, 4);
  add(46, -30, 10, 0);
  add(19, -34, 10.5, 2);
  add(-19, -47, 8.5, 1);
  add(20, -47, 8.5, 0);
  return trees;
}
const LB_STATIC_TREES = buildLeafBlowerTrees();

const ST_BUNKERS = [
  [-17, -35, 3.6], [-14, -32, 3], [-39, -7, 3.6], [13, -29, 3.2], [9, 13, 3.6],
  [12, 16, 2.8], [-21, 15, 3.3], [21, 38, 3.2], [-37, 41, 3.4], [-34, 43.5, 2.6],
];
const ST_LAKE = [
  [48.5, -13, 9.5], [42, -4, 7.5], [49, -25, 7], [39, -17, 6], [48, 3, 5.5],
];
const ST_STADIUM_SIDELINE_X = 52 - 3.9; // 48.1 m

// --- Analytical 2D SDF & gradient helpers ---

const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

function smoothMinCircles(circles, k, x, z) {
  let d = 1e3;
  for (let i = 0; i < circles.length; i++) {
    const [cx, cz, r] = circles[i];
    const e = Math.hypot(x - cx, z - cz) - r;
    const h = clamp(0.5 + (0.5 * (d - e)) / k, 0, 1);
    d = d + (e - d) * h - k * h * (1 - h);
  }
  return d;
}

const leafBlowerPondSdf = (x, z) => smoothMinCircles(LB_POND_CIRCLES, 4.5, x, z) - 0.15;
const strimmerBunkerSdf = (x, z) => smoothMinCircles(ST_BUNKERS, 1.4, x, z);
const strimmerLakeSdf = (x, z, level = 0) => smoothMinCircles(ST_LAKE, 5.0, x, z) - level;

function distDirCircle(x, z, cx, cz, r) {
  const vx = cx - x, vz = cz - z, d = Math.hypot(vx, vz);
  if (d < 1e-6) return { dist: 0, dx: 1, dz: 0 };
  if (d >= r) return { dist: d - r, dx: vx / d, dz: vz / d };
  return { dist: 0, dx: -vx / d, dz: -vz / d };
}

function distDirHollowCircle(x, z, cx, cz, r) {
  const vx = cx - x, vz = cz - z, d = Math.hypot(vx, vz);
  if (d < 1e-6) return { dist: r, dx: 0, dz: -1 };
  if (d <= r) return { dist: r - d, dx: -vx / d, dz: -vz / d };
  return { dist: d - r, dx: vx / d, dz: vz / d };
}

function distDirAabb(x, z, cx, cz, hx, hz) {
  const px = clamp(x, cx - hx, cx + hx), pz = clamp(z, cz - hz, cz + hz);
  const dx = px - x, dz = pz - z, d = Math.hypot(dx, dz);
  if (d > 1e-6) return { dist: d, dx: dx / d, dz: dz / d };
  const ox = hx - Math.abs(x - cx), oz = hz - Math.abs(z - cz);
  if (ox < oz) return { dist: 0, dx: x >= cx ? 1 : -1, dz: 0 };
  return { dist: 0, dx: 0, dz: z >= cz ? 1 : -1 };
}

function distDirCapsule(x, z, ax, az, bx, bz, r) {
  const abx = bx - ax, abz = bz - az, len2 = abx * abx + abz * abz || 1;
  const t = clamp(((x - ax) * abx + (z - az) * abz) / len2, 0, 1);
  const vx = ax + abx * t - x, vz = az + abz * t - z, d = Math.hypot(vx, vz);
  if (d < 1e-6) return { dist: 0, dx: 0, dz: -1 };
  return { dist: Math.max(0, d - r), dx: vx / d, dz: vz / d };
}

function distDirSmoothField(x, z, fn) {
  const val = fn(x, z);
  const eps = 0.2;
  const gx = (fn(x + eps, z) - fn(x - eps, z)) / (2 * eps);
  const gz = (fn(x, z + eps) - fn(x, z - eps)) / (2 * eps);
  const gn = Math.hypot(gx, gz) || 1;
  const sign = val >= 0 ? -1 : 1; // point into surface from outside, out toward edge from inside
  return { dist: Math.max(0, val), dx: (sign * gx) / gn, dz: (sign * gz) / gn };
}

function distDirBorders(x, z, half) {
  const candidates = [
    { label: "border_north", dist: Math.max(0, z + half), dx: 0, dz: -1 },
    { label: "border_south", dist: Math.max(0, half - z), dx: 0, dz: 1 },
    { label: "border_west", dist: Math.max(0, x + half), dx: -1, dz: 0 },
    { label: "border_east", dist: Math.max(0, half - x), dx: 1, dz: 0 },
  ];
  let best = candidates[0];
  for (let i = 1; i < candidates.length; i++) if (candidates[i].dist < best.dist) best = candidates[i];
  return best;
}

// --- Ray-primitive intersection utilities (returns positive hit distance <= maxT, or maxT + 1) ---

function rayCircle(ox, oz, dx, dz, cx, cz, r, maxT) {
  const mx = ox - cx, mz = oz - cz;
  const b = mx * dx + mz * dz, c = mx * mx + mz * mz - r * r;
  if (c <= 0) return 0;
  if (b > 0) return maxT + 1;
  const disc = b * b - c;
  if (disc < 0) return maxT + 1;
  const t = -b - Math.sqrt(disc);
  return t >= 0 && t <= maxT ? t : maxT + 1;
}

function rayHollowCircle(ox, oz, dx, dz, cx, cz, r, maxT) {
  const mx = ox - cx, mz = oz - cz;
  const b = mx * dx + mz * dz, c = mx * mx + mz * mz - r * r;
  const disc = b * b - c;
  if (disc < 0) return maxT + 1;
  const s = Math.sqrt(disc);
  const t1 = -b - s, t2 = -b + s;
  if (c < 0) return t2 >= 0 && t2 <= maxT ? t2 : maxT + 1;
  if (t1 >= 0 && t1 <= maxT) return t1;
  return maxT + 1;
}

function rayAabb(ox, oz, dx, dz, cx, cz, hx, hz, maxT) {
  const minX = cx - hx, maxX = cx + hx, minZ = cz - hz, maxZ = cz + hz;
  let tmin = 0, tmax = maxT;
  if (Math.abs(dx) < 1e-8) {
    if (ox < minX || ox > maxX) return maxT + 1;
  } else {
    const inv = 1 / dx;
    let t1 = (minX - ox) * inv, t2 = (maxX - ox) * inv;
    if (t1 > t2) [t1, t2] = [t2, t1];
    tmin = Math.max(tmin, t1);
    tmax = Math.min(tmax, t2);
    if (tmin > tmax) return maxT + 1;
  }
  if (Math.abs(dz) < 1e-8) {
    if (oz < minZ || oz > maxZ) return maxT + 1;
  } else {
    const inv = 1 / dz;
    let t1 = (minZ - oz) * inv, t2 = (maxZ - oz) * inv;
    if (t1 > t2) [t1, t2] = [t2, t1];
    tmin = Math.max(tmin, t1);
    tmax = Math.min(tmax, t2);
    if (tmin > tmax) return maxT + 1;
  }
  return tmin <= maxT ? tmin : maxT + 1;
}

function rayCapsule(ox, oz, dx, dz, ax, az, bx, bz, r, maxT) {
  // Analytical march over capsule SDF (bounds-checked) for crisp exact hit without edge artifacts.
  const minX = Math.min(ax, bx) - r, maxX = Math.max(ax, bx) + r;
  const minZ = Math.min(az, bz) - r, maxZ = Math.max(az, bz) + r;
  if (rayAabb(ox, oz, dx, dz, (minX + maxX) * 0.5, (minZ + maxZ) * 0.5, (maxX - minX) * 0.5, (maxZ - minZ) * 0.5, maxT) > maxT) {
    return maxT + 1;
  }
  let t = 0;
  for (let i = 0; i < 20 && t <= maxT; i++) {
    const { dist } = distDirCapsule(ox + dx * t, oz + dz * t, ax, az, bx, bz, r);
    if (dist < 0.03) return t;
    t += Math.max(dist, 0.15);
  }
  return maxT + 1;
}

function rayBoxBorder(ox, oz, dx, dz, half, maxT) {
  let bestT = maxT + 1, label = "clear";
  if (dz < -1e-6) {
    const t = (-half - oz) / dz;
    if (t >= 0 && t < bestT) { bestT = t; label = "border_north"; }
  } else if (dz > 1e-6) {
    const t = (half - oz) / dz;
    if (t >= 0 && t < bestT) { bestT = t; label = "border_south"; }
  }
  if (dx < -1e-6) {
    const t = (-half - ox) / dx;
    if (t >= 0 && t < bestT) { bestT = t; label = "border_west"; }
  } else if (dx > 1e-6) {
    const t = (half - ox) / dx;
    if (t >= 0 && t < bestT) { bestT = t; label = "border_east"; }
  }
  return { t: bestT, label };
}

function rayMarchPredicate(ox, oz, dx, dz, maxT, step, pred) {
  if (pred(ox, oz)) return 0;
  for (let t = step; t <= maxT + 1e-6; t += step) {
    const ct = Math.min(t, maxT);
    if (pred(ox + dx * ct, oz + dz * ct)) {
      let lo = Math.max(0, ct - step), hi = ct;
      for (let k = 0; k < 5; k++) {
        const mid = 0.5 * (lo + hi);
        if (pred(ox + dx * mid, oz + dz * mid)) hi = mid;
        else lo = mid;
      }
      return hi;
    }
  }
  return maxT + 1;
}

// --- Coordinate transform matching Walker.toMe(x, z) ---

function worldDirToPlayer(dx, dz, sinY, cosY) {
  return [
    -sinY * dx - cosY * dz, // ahead
    cosY * dx - sinY * dz,  // right
  ];
}

function pickNearest(best, cand) {
  return !best || cand.dist < best.dist ? cand : best;
}

function getTrees(tap) {
  if (Array.isArray(tap?.trees) && tap.trees.length) {
    return tap.trees.map((t, i) => ({
      label: `tree_${i}`,
      x: t.x,
      z: t.z,
      r: 0.6 * ((t.h ?? 10) / 10),
    }));
  }
  return LB_STATIC_TREES.map((t, i) => ({ label: `tree_${i}`, x: t.x, z: t.z, r: t.r }));
}

function getShredders(tap) {
  if (!Array.isArray(tap?.shredders)) return [];
  const out = [];
  for (let i = 0; i < tap.shredders.length; i++) {
    const s = tap.shredders[i];
    if (!s || s.carried) continue;
    const p = s.body?.position ?? s;
    if (typeof p.x === "number" && typeof p.z === "number") {
      out.push({ label: `shredder_${i}`, x: p.x, z: p.z, r: 0.85 });
    }
  }
  return out;
}

function getVisitors(me, tap) {
  const movers = me?.movers;
  if (!Array.isArray(movers) || !movers.length) return [];
  const r = tap?.riding ? 1.0 : 0.6;
  return movers.map((v, i) => ({
    label: v.kind ? `visitor_${v.kind}` : `visitor_${i}`,
    x: v.x,
    z: v.z,
    r,
  }));
}

function getJail(tap) {
  const jailLeft = tap?.events?.mods?.jail ?? 0;
  if (!(jailLeft > 0)) return null;
  const cell = tap?.events?.cell;
  if (!cell || typeof cell.x !== "number" || typeof cell.z !== "number") return null;
  return { label: "jail_wall", x: cell.x, z: cell.z, r: tap.JAIL ?? 1.75 };
}

/** Compute per-category labeled distances, local vectors, and 16-ray semantic scans. */
export function labeledFeatures(game, me, tap, extra = {}) {
  const x = me?.x ?? 0, z = me?.z ?? 0, yaw = me?.yaw ?? 0;
  const sinY = Math.sin(yaw), cosY = Math.cos(yaw);
  const visitors = getVisitors(me, tap);
  const jail = getJail(tap);

  let wall = null;
  let wallTypeCode = WALL_TYPE.none;
  let obstacle = null;
  let obstacleTypeCode = OBSTACLE_TYPE.none;
  let dip = null;
  let dipDepthHere = 0;
  let dipDepthAhead = 0;

  if (game === "leaf-blower") {
    const half = tap?.HALF ?? 56;
    const trees = getTrees(tap);
    const shredders = getShredders(tap);

    const b = distDirBorders(x, z, half);
    wall = { ...b, type: WALL_TYPE.border };
    for (const w of LB_WALLS) {
      const d = distDirCapsule(x, z, w.ax, w.az, w.bx, w.bz, w.r);
      wall = pickNearest(wall, { label: w.label, ...d, type: WALL_TYPE.garden_wall });
    }
    if (jail) {
      const d = distDirHollowCircle(x, z, jail.x, jail.z, jail.r);
      wall = pickNearest(wall, { label: jail.label, ...d, type: WALL_TYPE.jail_wall });
    }
    wallTypeCode = wall.type;

    obstacle = pickNearest(null, { label: LB_FOUNTAIN.label, ...distDirCircle(x, z, LB_FOUNTAIN.x, LB_FOUNTAIN.z, LB_FOUNTAIN.r), type: OBSTACLE_TYPE.structure });
    for (const box of LB_BOXES) {
      obstacle = pickNearest(obstacle, { label: box.label, ...distDirAabb(x, z, box.x, box.z, box.hx, box.hz), type: OBSTACLE_TYPE.structure });
    }
    for (const t of trees) {
      obstacle = pickNearest(obstacle, { label: t.label, ...distDirCircle(x, z, t.x, t.z, t.r), type: OBSTACLE_TYPE.tree });
    }
    for (const s of shredders) {
      obstacle = pickNearest(obstacle, { label: s.label, ...distDirCircle(x, z, s.x, s.z, s.r), type: OBSTACLE_TYPE.shredder });
    }
    for (const v of visitors) {
      obstacle = pickNearest(obstacle, { label: v.label, ...distDirCircle(x, z, v.x, v.z, v.r), type: OBSTACLE_TYPE.visitor });
    }
    obstacleTypeCode = obstacle ? obstacle.type : OBSTACLE_TYPE.none;

    dip = { label: "pond_dip", ...distDirSmoothField(x, z, leafBlowerPondSdf) };
    const field = tap?.field;
    if (field?.heightAt) {
      dipDepthHere = field.heightAt(x, z);
      const ax = x - sinY * 1.5, az = z - cosY * 1.5;
      dipDepthAhead = field.heightAt(ax, az);
    }

    // 16-ray semantic scan
    const rays = new Array(RAY_COUNT);
    for (let i = 0; i < RAY_COUNT; i++) {
      const turn = (i / RAY_COUNT) * 2 * Math.PI;
      const f = Math.cos(turn), r = Math.sin(turn);
      // Convert player-local ray direction (f ahead, r right) into world unit direction:
      // fromMe(f, r) = [x - sinY*f + cosY*r, z - cosY*f - sinY*r]
      const rdx = -sinY * f + cosY * r;
      const rdz = -cosY * f - sinY * r;

      const hit = { dist: RAY_MAX, label: "clear", kind: "clear" };
      const checkHit = (t, label, kind) => {
        if (t >= 0 && t < hit.dist) {
          hit.dist = t;
          hit.label = label;
          hit.kind = kind;
        }
      };

      const hb = rayBoxBorder(x, z, rdx, rdz, half, RAY_MAX);
      checkHit(hb.t, hb.label, "wall");
      for (const w of LB_WALLS) checkHit(rayCapsule(x, z, rdx, rdz, w.ax, w.az, w.bx, w.bz, w.r, hit.dist), w.label, "wall");
      if (jail) checkHit(rayHollowCircle(x, z, rdx, rdz, jail.x, jail.z, jail.r, hit.dist), jail.label, "wall");

      checkHit(rayCircle(x, z, rdx, rdz, LB_FOUNTAIN.x, LB_FOUNTAIN.z, LB_FOUNTAIN.r, hit.dist), LB_FOUNTAIN.label, "obstacle");
      for (const box of LB_BOXES) checkHit(rayAabb(x, z, rdx, rdz, box.x, box.z, box.hx, box.hz, hit.dist), box.label, "obstacle");
      for (const tr of trees) checkHit(rayCircle(x, z, rdx, rdz, tr.x, tr.z, tr.r, hit.dist), tr.label, "obstacle");
      for (const s of shredders) checkHit(rayCircle(x, z, rdx, rdz, s.x, s.z, s.r, hit.dist), s.label, "obstacle");
      for (const v of visitors) checkHit(rayCircle(x, z, rdx, rdz, v.x, v.z, v.r, hit.dist), v.label, "obstacle");

      checkHit(rayMarchPredicate(x, z, rdx, rdz, Math.min(hit.dist, RAY_MAX), 0.5, (px, pz) => leafBlowerPondSdf(px, pz) < 0), "pond_dip", "dip");

      rays[i] = { angle_deg: i * 22.5, dist_m: hit.dist, label: hit.label, kind: hit.kind, kind_id: KIND_IDS[hit.kind] };
    }

    return finalizeFeatures(game, sinY, cosY, wall, wallTypeCode, obstacle, obstacleTypeCode, dip, dipDepthHere, dipDepthAhead, rays, extra);
  }

  // --- Strimmer (`stadium`, `golf`, `beach`) ---
  const half = (tap?.HALF ?? 52) + 2; // matches Strimmer.blocked = |x| > HALF + 2
  const map = tap?.map ?? "stadium";
  const field = tap?.field;

  const b = distDirBorders(x, z, half);
  wall = { ...b, type: WALL_TYPE.border };
  if (map === "stadium") {
    const dw = Math.abs(x + ST_STADIUM_SIDELINE_X);
    const de = Math.abs(ST_STADIUM_SIDELINE_X - x);
    wall = pickNearest(wall, { label: "stadium_sideline_west", dist: x <= -ST_STADIUM_SIDELINE_X ? 0 : dw, dx: -1, dz: 0, type: WALL_TYPE.sideline });
    wall = pickNearest(wall, { label: "stadium_sideline_east", dist: x >= ST_STADIUM_SIDELINE_X ? 0 : de, dx: 1, dz: 0, type: WALL_TYPE.sideline });
  }
  if (jail) {
    const d = distDirHollowCircle(x, z, jail.x, jail.z, jail.r);
    wall = pickNearest(wall, { label: jail.label, ...d, type: WALL_TYPE.jail_wall });
  }
  wallTypeCode = wall.type;

  for (const v of visitors) {
    obstacle = pickNearest(obstacle, { label: v.label, ...distDirCircle(x, z, v.x, v.z, v.r), type: OBSTACLE_TYPE.visitor });
  }
  if (map === "golf") {
    const level = typeof field?.lakeLevel === "number" ? field.lakeLevel : 0;
    const dLake = distDirSmoothField(x, z, (px, pz) => strimmerLakeSdf(px, pz, Math.max(-5, level - 1)));
    obstacle = pickNearest(obstacle, { label: "lake_water", ...dLake, type: OBSTACLE_TYPE.water });
    if (field?.featureAt && field.featureAt(x, z) === 3) {
      obstacle.dist = 0;
    }

    // Closest bunker dip
    let bunkerLabel = "bunker_dip";
    let bestC = 1e9;
    for (let i = 0; i < ST_BUNKERS.length; i++) {
      const [bx, bz, br] = ST_BUNKERS[i];
      const dc = Math.hypot(x - bx, z - bz) - br;
      if (dc < bestC) { bestC = dc; bunkerLabel = `bunker_dip_${i}`; }
    }
    const dBunk = distDirSmoothField(x, z, strimmerBunkerSdf);
    dip = { label: bunkerLabel, ...dBunk };
    if (field?.featureAt) {
      const feat = field.featureAt(x, z);
      if (feat === 1) { dip.dist = 0; dipDepthHere = 1; }
      else if (feat === 2) { dip = pickNearest(dip, { label: "lake_shore_dip", dist: 0, dx: obstacle.dx, dz: obstacle.dz }); dipDepthHere = 0.5; }
      const ax = x - sinY * 1.5, az = z - cosY * 1.5;
      const featAhead = field.featureAt(ax, az);
      dipDepthAhead = featAhead === 1 ? 1 : featAhead === 2 ? 0.5 : 0;
    }
  } else if (map === "beach") {
    // Central boardwalk cross + sea boundary
    const dWalkH = distDirAabb(x, z, 0, 0, 52, 1.0);
    const dWalkV = distDirAabb(x, z, 0, 0, 1.0, 52);
    const dPlaza = distDirCircle(x, z, 0, 0, 7.0);
    dip = pickNearest({ label: "beach_walkway", ...dWalkH }, { label: "beach_walkway", ...dWalkV });
    dip = pickNearest(dip, { label: "beach_walkway", ...dPlaza });
    if (field?.featureAt) {
      const feat = field.featureAt(x, z);
      if (feat === 5 || feat === 1) {
        dipDepthHere = 1;
        dip = { label: feat === 1 ? "beach_edge" : "beach_walkway", dist: 0, dx: dip.dx, dz: dip.dz };
      }
      const ax = x - sinY * 1.5, az = z - cosY * 1.5;
      const fa = field.featureAt(ax, az);
      dipDepthAhead = fa === 5 || fa === 1 ? 1 : 0;
    }
  } else {
    dip = { label: "none", dist: 99, dx: 0, dz: 0 };
  }
  obstacleTypeCode = obstacle ? obstacle.type : OBSTACLE_TYPE.none;

  const rays = new Array(RAY_COUNT);
  for (let i = 0; i < RAY_COUNT; i++) {
    const turn = (i / RAY_COUNT) * 2 * Math.PI;
    const f = Math.cos(turn), r = Math.sin(turn);
    const rdx = -sinY * f + cosY * r;
    const rdz = -cosY * f - sinY * r;

    const hit = { dist: RAY_MAX, label: "clear", kind: "clear" };
    const checkHit = (t, label, kind) => {
      if (t >= 0 && t < hit.dist) { hit.dist = t; hit.label = label; hit.kind = kind; }
    };

    const hb = rayBoxBorder(x, z, rdx, rdz, half, RAY_MAX);
    checkHit(hb.t, hb.label, "wall");
    if (map === "stadium" && Math.abs(rdx) > 1e-6) {
      if (x > -ST_STADIUM_SIDELINE_X && rdx < 0) checkHit((-ST_STADIUM_SIDELINE_X - x) / rdx, "stadium_sideline_west", "wall");
      if (x < ST_STADIUM_SIDELINE_X && rdx > 0) checkHit((ST_STADIUM_SIDELINE_X - x) / rdx, "stadium_sideline_east", "wall");
    }
    if (jail) checkHit(rayHollowCircle(x, z, rdx, rdz, jail.x, jail.z, jail.r, hit.dist), jail.label, "wall");
    for (const v of visitors) checkHit(rayCircle(x, z, rdx, rdz, v.x, v.z, v.r, hit.dist), v.label, "obstacle");

    if (field?.featureAt && map !== "stadium") {
      const tFeat = rayMarchPredicate(x, z, rdx, rdz, Math.min(hit.dist, RAY_MAX), 0.5, (px, pz) => {
        const ft = field.featureAt(px, pz);
        return ft === 1 || ft === 2 || ft === 3 || ft === 5;
      });
      if (tFeat < hit.dist) {
        const hx = x + rdx * Math.min(tFeat + 0.05, RAY_MAX), hz = z + rdz * Math.min(tFeat + 0.05, RAY_MAX);
        const ft = field.featureAt(hx, hz);
        if (ft === 3) checkHit(tFeat, "lake_water", "obstacle");
        else if (ft === 1 && map === "golf") checkHit(tFeat, "bunker_dip", "dip");
        else if (ft === 2) checkHit(tFeat, "lake_shore_dip", "dip");
        else if (ft === 5) checkHit(tFeat, "beach_walkway", "dip");
        else if (ft === 1 && map === "beach") checkHit(tFeat, "beach_edge", "wall");
      }
    }

    rays[i] = { angle_deg: i * 22.5, dist_m: hit.dist, label: hit.label, kind: hit.kind, kind_id: KIND_IDS[hit.kind] };
  }

  return finalizeFeatures(game, sinY, cosY, wall, wallTypeCode, obstacle, obstacleTypeCode, dip, dipDepthHere, dipDepthAhead, rays, extra);
}

function finalizeFeatures(game, sinY, cosY, wall, wallTypeCode, obstacle, obstacleTypeCode, dip, dipDepthHere, dipDepthAhead, rays, extra) {
  const [wa, wr] = wall ? worldDirToPlayer(wall.dx, wall.dz, sinY, cosY) : [0, 0];
  const [oa, or] = obstacle ? worldDirToPlayer(obstacle.dx, obstacle.dz, sinY, cosY) : [0, 0];
  const [da, dr] = dip && dip.label !== "none" ? worldDirToPlayer(dip.dx, dip.dz, sinY, cosY) : [0, 0];

  const distWallM = wall ? wall.dist : 99;
  const wallLabel = wall ? wall.label : "none";
  const distObsM = obstacle ? obstacle.dist : 99;
  const obsLabel = obstacle ? obstacle.label : "none";
  const distDipM = dip ? dip.dist : 99;
  const dipLabel = dip ? dip.label : "none";

  // Hard boundary combines walls + obstacles (including impassable pond/lake water)
  let distBoundaryM = distWallM;
  let boundaryLabel = wallLabel;
  if (distObsM < distBoundaryM) {
    distBoundaryM = distObsM;
    boundaryLabel = obsLabel;
  }
  if (game === "leaf-blower" && distDipM < distBoundaryM && dipLabel === "pond_dip") {
    distBoundaryM = distDipM;
    boundaryLabel = dipLabel;
  }

  const distGoalM = typeof extra.goalDist === "number" ? extra.goalDist : 99;
  const goalLabel = extra.goalLabel ?? "none";
  const goalAhead = typeof extra.goalAhead === "number" ? extra.goalAhead : 0;
  const goalRight = typeof extra.goalRight === "number" ? extra.goalRight : 0;

  return {
    dist_wall_m: distWallM,
    wall_label: wallLabel,
    wall_ahead: wa,
    wall_right: wr,
    wall_type: wallTypeCode,
    dist_obstacle_m: distObsM,
    obstacle_label: obsLabel,
    obstacle_ahead: oa,
    obstacle_right: or,
    obstacle_type: obstacleTypeCode,
    dist_dip_m: distDipM,
    dip_label: dipLabel,
    dip_ahead: da,
    dip_right: dr,
    dip_depth_here: dipDepthHere,
    dip_depth_ahead: dipDepthAhead,
    dist_boundary_m: distBoundaryM,
    boundary_label: boundaryLabel,
    dist_goal_m: distGoalM,
    goal_label: goalLabel,
    goal_ahead: goalAhead,
    goal_right: goalRight,
    rays,
  };
}

/** Write the 49 MAP_SENSES floats into `out` starting at `offset`. */
export function writeMapSenses(out, offset, feat) {
  let k = offset;
  out[k++] = clamp(feat.dist_wall_m / DIST_NORM, 0, 1);
  out[k++] = feat.wall_ahead;
  out[k++] = feat.wall_right;
  out[k++] = feat.wall_type;

  out[k++] = clamp(feat.dist_obstacle_m / DIST_NORM, 0, 1);
  out[k++] = feat.obstacle_ahead;
  out[k++] = feat.obstacle_right;
  out[k++] = feat.obstacle_type;

  out[k++] = clamp(feat.dist_dip_m / DIST_NORM, 0, 1);
  out[k++] = feat.dip_ahead;
  out[k++] = feat.dip_right;
  out[k++] = clamp(feat.dip_depth_here, 0, 1);
  out[k++] = clamp(feat.dip_depth_ahead, 0, 1);

  out[k++] = clamp(feat.dist_boundary_m / DIST_NORM, 0, 1);

  out[k++] = clamp(feat.dist_goal_m / DIST_NORM, 0, 1);
  out[k++] = feat.goal_ahead;
  out[k++] = feat.goal_right;

  for (let i = 0; i < RAY_COUNT; i++) out[k++] = clamp(feat.rays[i].dist_m / RAY_MAX, 0, 1);
  for (let i = 0; i < RAY_COUNT; i++) out[k++] = feat.rays[i].kind_id / 3;
  return feat;
}

/** Convenience helper computing labeled features and filling MAP_SENSES at `offset`. */
export function senseMapFeatures(out, offset, game, me, tap, extra = {}) {
  const feat = labeledFeatures(game, me, tap, extra);
  return writeMapSenses(out, offset, feat);
}

/** Return static labeled blueprint for export to `data/games/maps/<game>_<map>.json`. */
export function exportStaticMap(game, tap) {
  if (game === "leaf-blower") {
    const half = tap?.HALF ?? 56;
    const trees = getTrees(tap).map((t) => ({ label: t.label, shape: "circle", x: t.x, z: t.z, r: t.r }));
    return {
      game,
      map: "garden",
      half,
      walls: [
        { label: "border_north", shape: "line", z: -half },
        { label: "border_south", shape: "line", z: half },
        { label: "border_west", shape: "line", x: -half },
        { label: "border_east", shape: "line", x: half },
        ...LB_WALLS.map((w) => ({ shape: "capsule", ...w })),
      ],
      obstacles: [
        { shape: "circle", ...LB_FOUNTAIN },
        ...LB_BOXES.map((b) => ({ shape: "aabb", ...b })),
        ...trees,
      ],
      dips: [
        { label: "pond_dip", shape: "smooth_circles", k: 4.5, offset: -0.15, circles: LB_POND_CIRCLES },
      ],
      walkable_zones: LB_WALKABLE_ZONES,
    };
  }
  const map = tap?.map ?? "stadium";
  const half = (tap?.HALF ?? 52) + 2;
  const out = {
    game: "strimmer",
    map,
    half,
    walls: [
      { label: "border_north", shape: "line", z: -half },
      { label: "border_south", shape: "line", z: half },
      { label: "border_west", shape: "line", x: -half },
      { label: "border_east", shape: "line", x: half },
    ],
    obstacles: [],
    dips: [],
    walkable_zones: [],
  };
  if (map === "stadium") {
    out.walls.push(
      { label: "stadium_sideline_west", shape: "strip", x: -ST_STADIUM_SIDELINE_X },
      { label: "stadium_sideline_east", shape: "strip", x: ST_STADIUM_SIDELINE_X },
    );
  } else if (map === "golf") {
    out.obstacles.push({ label: "lake_water", shape: "smooth_circles", k: 5.0, circles: ST_LAKE });
    out.dips = ST_BUNKERS.map(([x, z, r], i) => ({ label: `bunker_dip_${i}`, shape: "circle", x, z, r }));
  } else if (map === "beach") {
    out.dips = [
      { label: "beach_walkway_x", shape: "aabb", x: 0, z: 0, hx: 52, hz: 1.0 },
      { label: "beach_walkway_z", shape: "aabb", x: 0, z: 0, hx: 1.0, hz: 52 },
      { label: "beach_walkway_plaza", shape: "circle", x: 0, z: 0, r: 7.0 },
    ];
  }
  return out;
}
