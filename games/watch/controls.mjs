// The player's hand on the real game: ordinary mouse and key events, nothing the game could not get from a person.
export function controls() {
  const canvas = document.getElementById("game");
  const send = (type, target, x, y) => {
    const reach = Math.min(innerWidth, innerHeight) * 0.25;
    target.dispatchEvent(new PointerEvent(type, { clientX: Math.round(innerWidth / 2 + x * reach), clientY: Math.round(innerHeight / 2 + y * reach), bubbles: true }));
  };
  return {
    now: () => performance.now(),
    press: (x, y) => send("pointerdown", canvas, x, y),
    steer: (x, y) => send("pointermove", window, x, y),
    turn: (pixels) => document.dispatchEvent(new MouseEvent("mousemove", { movementX: pixels, movementY: 0, bubbles: true })),
    key: (name, down) => window.dispatchEvent(new KeyboardEvent(down ? "keydown" : "keyup", { key: name, code: name })),
  };
}
