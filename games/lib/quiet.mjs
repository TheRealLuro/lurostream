// The game's own controls when nothing is on screen. The on-screen twin of this file is watch/controls.mjs.
export function controls(page, tap) {
  const canvas = page.document.getElementById("game"), at = { x: 640, y: 360 }, reach = 720 * 0.25;
  const move = (type, target) => target.dispatchEvent({ type, clientX: at.x, clientY: at.y, preventDefault() {} });
  const put = (x, y) => { at.x = Math.round(640 + x * reach); at.y = Math.round(360 + y * reach); };
  return {
    now: () => page.performance.now(),
    press(x, y) { put(x, y); move("pointerdown", canvas); },
    steer(x, y) { put(x, y); move("pointermove", page.window); },
    turn: (pixels) => tap.turn(pixels * 0.0023), // the games turn this far for each mouse pixel
    key(name, down) { page.key(down ? "keydown" : "keyup", name, name); },
  };
}
