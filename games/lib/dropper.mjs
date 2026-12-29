// One practice game of Dropper: start somewhere, play until the drop ends, be told how it went.
import { start } from "./load.mjs";
import { controls } from "./quiet.mjs";
import { dice } from "./page.mjs";
import { Dropper, SENSES, ACTIONS, EVERY } from "../play/dropper.mjs";
import { Viewers, crowdFor } from "../play/viewers.mjs";
import { paceAfter } from "../play/streak.mjs";
import { named } from "../live.mjs";

const PIPE = 10; // metres from the middle to the wall
const FRAME = 1 / 60, FRAMES = Math.round(EVERY / FRAME);
export { SENSES, ACTIONS };
/** How often each kind of crowd turns up in practice. The hard ones come most, because that is where it still fails. */
const MIX = [["none", 0.05], ["normal", 0.15], ["busy", 0.2], ["raid", 0.3], ["storm", 0.3]];
/** Levels have no end. These are the ones that differ: from 160 on they stay equally hard. */
export const LEVELS = 160;
/** How each level has been going, shared by the games in this process. Levels it fails come up more often. */
const going = new Float32Array(LEVELS).fill(0.5);
/** What came out of a try, beside the reward. */
export const EXTRA = ["ended", "won", "passed", "clean", "level", "seconds", "jolt", "proper"];
/** The one that says how good a try was. Training keeps the player that does best on it. */
export const SCORE = "proper";
/** Eight points round the player. With all of them inside the hole there is this much air on every side, as somebody watching expects. */
const AIR = 0.55, ROUND = Array.from({ length: 8 }, (_, i) => [Math.cos(i * Math.PI / 4) * AIR, Math.sin(i * Math.PI / 4) * AIR]);

function pickLevel(random) {
  for (;;) { const l = Math.floor(random() * going.length); if (random() < 1.05 - going[l]) return l; }
}

/** Side of the small picture the hub shows, in cells, and how far each cell is from the middle of the pipe. */
const VIEW = 20, SPOTS = Array.from({ length: VIEW * VIEW }, (_, i) => [((i % VIEW) + 0.5) / VIEW * 2 - 1, (Math.floor(i / VIEW) + 0.5) / VIEW * 2 - 1]);
export class Practice {
  /** `share` is how many drops may use the same map before it is thrown away. */
  constructor(seed, { crowd = "mixed", place = 0.6, share = 1 } = {}) {
    this.random = dice(seed ^ 0x5bd1e995);
    Object.assign(this, start("dropper", { seed }));
    this.tap.maps.seed(seed);
    this.tap.maps.share(share);
    this.me = new Dropper(this.tap, controls(this.page));
    this.crowd = crowd;
    this.share = place;
    this.extra = new Float32Array(EXTRA.length);
    this.me.rest();
    this.begin();
  }
  /** `level`, `crowd` and how long the `streak` is, which sets the speed, can be fixed for a test. Practice picks them, and often starts part of the way down. */
  begin({ level, crowd, place, streak } = {}) {
    const { tap, random } = this;
    tap.calm();
    this.level = level ?? pickLevel(random);
    tap.go(this.level);
    this.viewers = new Viewers("dropper", { crowd: crowd ?? crowdFor(this.crowd, random, MIX), random });
    this.me.rest();
    if (place ?? (level === undefined && random() < this.share)) {
      const out = Math.sqrt(random()) * 9, turn = random() * 2 * Math.PI;
      tap.place(Math.floor(random() * (tap.plan.layers.length - 1)), Math.cos(turn) * out, Math.sin(turn) * out);
    }
    tap.pace = paceAfter(streak ?? (level === undefined ? random() * 150 : 0));
    this.extra.fill(0);
    this.settle();
  }
  /** Runs the parts where there is nothing to decide: the countdown before a drop, or a paused game. */
  settle() { for (let n = 0; this.tap.mode !== "falling" && n < 4000; n++) this.frame(); }
  frame() {
    // Trolls like to strike when the drop is going well.
    for (const g of this.viewers.wait(FRAME, this.tap.me.next / this.tap.plan.layers.length)) this.tap.gift(g);
    if (this.viewers.pile) this.tap.hurry();
    this.me.frame(FRAME);
    this.page.refresh(1000 * FRAME);
  }
  step(action) {
    const { tap, me, extra } = this;
    const level = tap.level, body = tap.me, old = [me.hand.want[0], me.hand.want[1]];
    me.act(action);
    let reward = 0, passed = 0;
    for (let f = 0; f < FRAMES; f++) {
      const was = body.next;
      this.frame();
      if (tap.me === body && body.next > was) {
        passed += body.next - was;
        // Through the hole and not along its edge: the more air all round, the better.
        if (body.next === was + 1) { let air = 0; tap.strict(); for (const [x, z] of ROUND) if (tap.passes(tap.plan.layers[was], body.x + x, body.z + z, body.ot)) air++; reward += 0.6 * air / 8; extra[3] += air / 8; }
      }
      if (tap.mode !== "falling" || tap.me !== body) break;
    }
    const jolt = Math.hypot(me.hand.want[0] - old[0], me.hand.want[1] - old[1]);
    reward += passed - 0.12 * jolt * jolt - 0.01 * Math.hypot(me.hand.want[0], me.hand.want[1]);
    extra[2] += passed; extra[4] = level + 1; extra[5] += EVERY; extra[6] += jolt;
    let ended = 0;
    if (tap.mode === "dead") { reward -= 4; ended = 1; }
    else if (tap.mode === "won") { reward += 3; ended = 1; extra[1] = 1; extra[7] = 0.7 + 0.3 * extra[3] / Math.max(1, extra[2]); } // finishing counts most, and neatly is better
    else if (tap.mode !== "falling" || tap.me !== body) this.settle(); // a viewer moved it to another level
    extra[0] = ended;
    if (ended && tap.level < LEVELS) going[tap.level] += 0.03 * (extra[1] - going[tap.level]);
    return { reward, ended };
  }
  result() { return this.extra[1] ? "won" : "crashed"; }
  /** The pipe from above: the next ring with its gaps, and the player. Cells: 0 outside the pipe, 1 ring, 2 where the player fits through. */
  view() {
    const { tap, me } = this, b = tap.me, next = me.ahead(0), cells = new Uint8Array(VIEW * VIEW), to = (v) => +(v / PIPE / 2 + 0.5).toFixed(3);
    for (let i = 0; i < cells.length; i++) {
      const [x, z] = SPOTS[i];
      if (x * x + z * z <= 1) cells[i] = next && !tap.passes(next.layer, x * PIPE, z * PIPE, next.turned) ? 1 : 2;
    }
    const on = [...tap.effects.timers.keys()].map(named);
    if (tap.effects.shield) on.push(`Shield x${tap.effects.shield}`);
    return { side: VIEW, cells, x: to(b.x), z: to(b.z), way: [b.vx, b.vz].map((v) => +v.toFixed(3)), dots: [], title: `Level ${tap.level + 1}`, note: `Ring ${Math.min(b.next + 1, tap.plan.layers.length)} of ${tap.plan.layers.length}`, on };
  }
}
