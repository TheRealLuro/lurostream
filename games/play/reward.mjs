// Shared step reward and trajectory scoring for Strimmer and Leaf Blower (both headless Practice and live human play).

export const LINE = 0.9;
export const CLOSER = 0.4;
export const COST = Object.freeze({
  turning: 0.6,
  jerk: 0.2,
  key: 0.3,
  swing: 0.5,
  off: 0.6,
  away: 0.5,
  back: 0.6,
  lost: 0.3,
  strip: 0.5,
});

/** Compute the decomposed step RL reward matching games/lib/walk.mjs. */
export function computeWalkReward({
  me,
  earnedReward = 0,
  good = 1,
  line = 0,
  closer = 0,
  off = 0,
  work = 0,
  facing = 1,
  strip = 0,
  backing = false,
  keysBefore = 0,
  swingsBefore = 0,
  asked = 0,
}) {
  const hand = me.mouse;
  const handAt = hand?.at?.[0] ?? 0;
  const handSpeed = hand?.speed?.[0] ?? 0;
  const keysNow = me.fuss?.keys ?? 0;
  const swingsNow = me.fuss?.swings ?? 0;
  const sx = me.speed?.x ?? 0;
  const sz = me.speed?.z ?? 0;
  const behind = backing ? 0 : Math.max(0, Math.sin(me.yaw) * sx + Math.cos(me.yaw) * sz);
  const lost = earnedReward < 0.1 * good && line + closer < 0.05 ? 1 : 0;
  const busy = work && me.keys?.Space?.down ? 1 : 0;
  const fuss =
    COST.back * Math.min(1, behind / 3) +
    COST.lost * lost +
    COST.turning * (handAt - asked) ** 2 +
    COST.jerk * Math.min(1, (handSpeed / 3) ** 2) +
    COST.key * Math.max(0, keysNow - keysBefore) +
    COST.swing * Math.max(0, swingsNow - swingsBefore) +
    COST.off * Math.min(1, (off / 0.8) ** 2) +
    COST.away * (busy && facing < 0.7 ? 1 : 0) +
    COST.strip * strip;
  const plan = LINE * line + CLOSER * closer;
  const reward = earnedReward + (plan - fuss) * good;
  return {
    reward,
    reward_points: earnedReward,
    reward_plan: plan * good,
    penalty_fuss: fuss * good,
    lost,
    busy,
    behind,
    work,
    facing,
    off,
  };
}

/** Strimmer grass tuft weight function from games/lib/strimmer.mjs. */
const strimmerWorth = (leftShare) => Math.min(4, Math.max(0.05, leftShare) ** -0.6);

/** Live 10 Hz reward & episode termination tracker for human play in browser watch/play.mjs. */
export class LiveRewardTracker {
  constructor(game, tap) {
    this.game = game;
    this.tap = tap;
    this.good = game === "strimmer" ? 2 : 0.5;
    this.scoreCum = 0;
    this.prevLeft = tap?.field?.left ?? 0;
    this.prevRemoved = tap?.field?.removed ?? 0;
    this.prevState = tap?.finale?.state ?? "idle";
    this.wasRoad = null;
    this.wasKeys = 0;
    this.wasSwings = 0;
    this.asked = 0;
  }

  step(me) {
    const { tap } = this;
    const field = tap?.field;
    const leftNow = field?.left ?? this.prevLeft;
    const removedNow = field?.removed ?? this.prevRemoved;

    let earnedReward = 0;
    if (this.game === "strimmer") {
      const cutDelta = Math.max(0, this.prevLeft - leftNow);
      earnedReward = Math.min(3, (cutDelta / 60) * strimmerWorth(leftNow / 1e6));
    } else {
      const removedDelta = Math.max(0, removedNow - this.prevRemoved);
      const pileDelta = Math.max(0, this.prevLeft - leftNow);
      earnedReward = Math.max(-1.5, Math.min(1.5, (removedDelta + 0.25 * pileDelta) / 250));
    }
    this.prevLeft = leftNow;
    this.prevRemoved = removedNow;

    const road = me.plan;
    const planSince = road && this.wasRoad ? road.since(this.wasRoad, me) : { line: 0, closer: 0, off: 0, work: 0, facing: 1, strip: 0 };
    const info = computeWalkReward({
      me,
      earnedReward,
      good: this.good,
      line: planSince.line,
      closer: planSince.closer,
      off: planSince.off,
      work: planSince.work,
      facing: planSince.facing,
      strip: planSince.strip ?? 0,
      backing: road?.backing ?? false,
      keysBefore: this.wasKeys,
      swingsBefore: this.wasSwings,
      asked: this.asked,
    });

    this.wasRoad = road ? road.mark() : null;
    this.wasKeys = me.fuss?.keys ?? 0;
    this.wasSwings = me.fuss?.swings ?? 0;
    this.asked = road ? road.hint[3] : 0;

    this.scoreCum += info.reward;
    const finaleState = tap?.finale?.state ?? "idle";
    let done = false;
    let terminalReason = "none";
    if (this.prevState !== finaleState && (finaleState === "won" || finaleState === "over" || finaleState === "lost" || finaleState === "ended")) {
      done = true;
      terminalReason = finaleState;
    } else if (leftNow <= 0) {
      done = true;
      terminalReason = "cleared";
    }
    this.prevState = finaleState;

    const out = {
      reward_step: info.reward,
      reward_points: info.reward_points,
      reward_plan: info.reward_plan,
      penalty_fuss: info.penalty_fuss,
      score_cum: this.scoreCum,
      done,
      terminal_reason: terminalReason,
    };
    if (done) this.scoreCum = 0;
    return out;
  }
}
