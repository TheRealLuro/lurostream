// In the page: the platform at layer 2 seen straight from above, once as the 3D model and once as the hit test has it.
window.__compare = (N = 160) => {
  const t = __harness.tap, l = t.plan.layers[2], R = 10; let group = null;
  for (const o of t.scene.children) if (o.isGroup !== false && o.children?.length && Math.abs(o.position.y - l.y) < 0.01) { group = o; break; }
  if (!group) return null;
  group.updateMatrixWorld(true); const cx = group.position.x, cz = group.position.z, solid = new Uint8Array(N * N), rim = new Uint8Array(N * N);
  const put = (grid, a, b, c) => { // one triangle from above
    const px = [a, b, c].map((v) => [((v[0] - cx) / R + 1) / 2 * N - .5, ((v[2] - cz) / R + 1) / 2 * N - .5]), [p, q, r] = px, area = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]); if (Math.abs(area) < 1e-9) return;
    const x0 = Math.max(0, Math.ceil(Math.min(p[0], q[0], r[0]))), x1 = Math.min(N - 1, Math.floor(Math.max(p[0], q[0], r[0]))), y0 = Math.max(0, Math.ceil(Math.min(p[1], q[1], r[1]))), y1 = Math.min(N - 1, Math.floor(Math.max(p[1], q[1], r[1])));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const u = ((q[0] - x) * (r[1] - y) - (q[1] - y) * (r[0] - x)) / area, v = ((r[0] - x) * (p[1] - y) - (r[1] - y) * (p[0] - x)) / area; if (u >= 0 && v >= 0 && u + v <= 1) grid[y * N + x] = 1; } };
  group.traverse((m) => { const g = m.geometry; if (!g || m.visible === false) return; const mat = Array.isArray(m.material) ? m.material[0] : m.material, grid = (mat.transparent && (mat.opacity < 0.5 || mat.depthWrite === false) && !/Extrude|Shape/.test(g.type)) ? null : g.type === "TorusGeometry" || g.type === "TubeGeometry" ? rim : solid; if (!grid) return;
    const pos = g.attributes.position, ix = g.index, n = ix ? ix.count : pos.count, e = m.matrixWorld.elements, many = m.isInstancedMesh ? m.count : 1;
    for (let k = 0; k < many; k++) { const im = m.isInstancedMesh ? m.instanceMatrix.array.subarray(k * 16, k * 16 + 16) : null, at = (i) => { let x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i); if (im) [x, y, z] = [im[0] * x + im[4] * y + im[8] * z + im[12], im[1] * x + im[5] * y + im[9] * z + im[13], im[2] * x + im[6] * y + im[10] * z + im[14]]; return [e[0] * x + e[4] * y + e[8] * z + e[12], e[1] * x + e[5] * y + e[9] * z + e[13], e[2] * x + e[6] * y + e[10] * z + e[14]]; };
      for (let i = 0; i + 2 < n; i += 3) { const j = ix ? [ix.getX(i), ix.getX(i + 1), ix.getX(i + 2)] : [i, i + 1, i + 2]; put(grid, at(j[0]), at(j[1]), at(j[2])); } } });
  t.strict(); let open = 0, covered = 0, air = 0, hidden = 0; const pic = new Uint8Array(N * N), near = 0.6 / 20 * N;
  for (let i = 0; i < N * N; i++) { const gx = i % N, gz = (i / N) | 0, x = ((gx + .5) / N * 2 - 1) * R, z = ((gz + .5) / N * 2 - 1) * R; if (Math.hypot(x, z) > 9.6) { pic[i] = 4; continue; }
    const ok = t.passes(l, x, z, window.__ot ?? t.me.ot), s = solid[i];
    if (ok) { open++; if (s) { covered++; pic[i] = 2; } else pic[i] = 1; }
    else { let touch = false; for (let a = -Math.ceil(near); a <= near && !touch; a++) for (let b = -Math.ceil(near); b <= near; b++) if (a * a + b * b <= near * near && gx + b >= 0 && gx + b < N && gz + a >= 0 && gz + a < N && (solid[(gz + a) * N + gx + b] || rim[(gz + a) * N + gx + b])) { touch = true; break; } air++; if (!touch) { hidden++; pic[i] = 3; } else pic[i] = 0; } }
  return { covered: +(100 * covered / Math.max(1, open)).toFixed(1), hidden: +(100 * hidden / Math.max(1, air)).toFixed(1), pic: Array.from(pic).join("") };
};
