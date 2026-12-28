// Makes running look like running. The game moves the camera the same for a walk and for a run, by 2 cm, so at full speed it looks like a
// fast walk. This only touches the picture: the camera is put back before the game goes on, so where the blade cuts stays the same.

const STRIDE = 9.2; // radians a second: almost three steps
const UP = 0.05, ASIDE = 0.028, TILT = 0.007, WIDER = 6; // metres, metres, radians, degrees

/** The step at one moment: how far the camera is up and to the side, how much it tilts and how much wider it sees. `much` goes from 0, standing or walking, to 1. */
export const step = (phase, much) => ({ up: UP * much * Math.sin(2 * phase), aside: ASIDE * much * Math.sin(phase), tilt: TILT * much * Math.sin(phase), wider: WIDER * much });

export function running(tap) {
  const { camera, renderer, body, held } = tap, draw = renderer.render.bind(renderer);
  let phase = 0, much = 0, last = performance.now(), x = body.position.x, z = body.position.z, speed = 0;
  renderer.render = (scene, seen) => {
    const now = performance.now(), dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (dt > 0) { const v = Math.hypot(body.position.x - x, body.position.z - z) / dt; speed += (Math.min(v, 12) - speed) * Math.min(1, dt * 10); x = body.position.x; z = body.position.z; }
    const runs = seen === camera && !tap.riding && held.has("ShiftLeft") && speed > 3;
    much += ((runs ? 1 : 0) - much) * Math.min(1, dt * 5); phase += dt * STRIDE;
    if (seen !== camera || much < 0.01) return draw(scene, seen);
    const s = step(phase, much), p = camera.position, was = [p.x, p.y, camera.rotation.z, camera.fov];
    p.x += s.aside; p.y += s.up; camera.rotation.z += s.tilt; camera.fov += s.wider; camera.updateProjectionMatrix();
    try { draw(scene, seen); } finally { [p.x, p.y, camera.rotation.z, camera.fov] = was; camera.updateProjectionMatrix(); }
  };
}
