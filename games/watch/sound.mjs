// The sound of the stream has two layers and nothing else: the game's own sound, and the voice (it comes in from the talker, GET /_voice). /stream plays both. For a stream
// program with a fader for each, /stream?sound=game plays only the game and /voice only the voice.
// Dropper comes without any sound, so it gets some here. It counts as the game's own.
// Nothing here evens out or fills up a quiet layer: a compressor turns everything soft up by itself, and that was heard as a drone under the whole stream.
const GAME = { dropper: 1.2, strimmer: 0.45, "leaf-blower": 0.75 }; // how loud each game is. It stays the same while somebody talks: the owner does not want the game to dip

/** The last thing before the speakers. It catches the peaks, so a scream is loud but never crackles. */
function limiter(ctx) {
  const stop = new DynamicsCompressorNode(ctx, { threshold: -6, ratio: 20, knee: 0, attack: 0.001, release: 0.08 }), down = new GainNode(ctx, { gain: 0.66 });
  stop.connect(down); return { into: stop, out: down };
}

/** Plays the voice as it comes in: 16 bit, 24000 a second. A little is kept in hand, so a hiccup of the PC is not heard. */
async function speech(ctx, to) {
  const RATE = 24000, up = new GainNode(ctx, { gain: 2.1 }), even = new DynamicsCompressorNode(ctx, { threshold: -14, ratio: 2, attack: 0.004, release: 0.2, knee: 8 });
  let hand = 0.25; // seconds in hand. Every hiccup makes it longer, because a gap inside a word sounds like mumbling
  const soft = new GainNode(ctx, { gain: 0.68 }); // the owner wanted the voice a bit softer. It is turned down here, after the compressor, so that only the volume changes
  up.connect(even); even.connect(soft); soft.connect(to);
  for (;; await new Promise((r) => setTimeout(r, 700))) try {
    const from = (await fetch("/_voice")).body.getReader(); let odd = new Uint8Array(0), next = 0;
    for (;;) {
      const { value, done } = await from.read(); if (done) break;
      const raw = new Uint8Array(odd.length + value.length); raw.set(odd); raw.set(value, odd.length); const n = raw.length >> 1; odd = raw.slice(n * 2); if (!n) continue;
      const whole = new Int16Array(raw.buffer, 0, n), part = new Float32Array(n); let loud = 0; for (let i = 0; i < n; i++) { part[i] = whole[i] / 32768; loud = Math.max(loud, Math.abs(part[i])); }
      if (next < ctx.currentTime + 0.01) { if (next) hand = Math.min(0.9, hand * 1.5); next = ctx.currentTime + hand; } else if (next > ctx.currentTime + hand + 0.3 && loud < 0.012) continue; // catch up, but only where nobody talks
      const b = new AudioBuffer({ length: n, sampleRate: RATE }); b.copyToChannel(part, 0); const s = new AudioBufferSourceNode(ctx, { buffer: b }); s.connect(up); s.start(next); next += n / RATE;
    }
  } catch { /* the talker is not there yet */ }
}

const awake = (...some) => { for (const c of some) if (c.state === "suspended") c.resume().catch(() => {}); };

/**
 * Sounds for Dropper: a whoosh for every ring, a thud for a crash and a splash at the bottom. Each one belongs to something viewers see, and
 * between them it is silent: wind that never stops was heard as a drone. `tap` is the running game.
 */
export function falls(tap, ctx = new AudioContext()) {
  const out = new GainNode(ctx); out.connect(ctx.destination);
  const noise = new AudioBuffer({ length: ctx.sampleRate, sampleRate: ctx.sampleRate }), raw = noise.getChannelData(0); for (let i = 0; i < raw.length; i++) raw[i] = Math.random() * 2 - 1;
  /** Air or water: noise through a filter that glides from one pitch to another. */
  const air = (type, from, to, q, loud, rise, long, wait = 0) => {
    const t = ctx.currentTime + wait, s = new AudioBufferSourceNode(ctx, { buffer: noise, loop: true }), f = new BiquadFilterNode(ctx, { type, frequency: from, Q: q }), g = new GainNode(ctx, { gain: 0 });
    f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(to, t + long); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(loud, t + rise); g.gain.exponentialRampToValueAtTime(0.0005, t + long);
    s.connect(f); f.connect(g); g.connect(out); s.start(t, Math.random() * 0.5); s.stop(t + long + 0.02);
  };
  /** A round sound that glides: the body of the thud, and the bubbles. */
  const tone = (from, to, loud, long, wait = 0) => {
    const t = ctx.currentTime + wait, o = new OscillatorNode(ctx, { frequency: from }), g = new GainNode(ctx, { gain: 0 });
    o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + long); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(loud, t + 0.008); g.gain.exponentialRampToValueAtTime(0.0005, t + long);
    o.connect(g); g.connect(out); o.start(t); o.stop(t + long + 0.02);
  };
  const make = {
    ring: (share) => air("bandpass", 420 + 260 * share, 1500 + 900 * share, 1.1, 0.42 + 0.14 * share, 0.07, 0.3), // brighter and brighter on the way down
    crash() { tone(210, 62, 0.45, 0.32); air("lowpass", 2600, 300, 0.7, 0.3, 0.004, 0.26); },
    splash() { air("lowpass", 6500, 500, 0.6, 0.26, 0.015, 0.95); air("bandpass", 2400, 900, 0.8, 0.2, 0.05, 0.6, 0.12); for (let i = 0; i < 5; i++) { const f = 380 + Math.random() * 500; tone(f, f * 1.9, 0.1, 0.09, 0.25 + i * 0.11 + Math.random() * 0.05); } },
  };
  let mode = tap.mode, next = tap.me?.next ?? 0;
  return () => {
    const m = tap.mode, n = tap.me?.next ?? 0; let made = null;
    if (m === "falling" && mode === "falling" && n > next) { made = "ring"; make.ring(n / Math.max(1, tap.plan.layers.length)); }
    else if (m !== mode && mode === "falling" && (m === "dead" || m === "won")) { made = m === "dead" ? "crash" : "splash"; make[made](); }
    mode = m; next = n; return made;
  };
}

/** The page that is only the voice, for a stream program. */
export function voice() {
  const ctx = new AudioContext(), end = limiter(ctx); end.out.connect(ctx.destination); speech(ctx, end.into); setInterval(() => awake(ctx), 500);
}

/** The sound of the page with the game. `only` is "game" when the voice has a page of its own. */
export function sound(page, game, only, tap) {
  const ctx = only ? null : new AudioContext(); let set = false;
  if (ctx) { const end = limiter(ctx); page.sound.straight(end.out, ctx); speech(ctx, end.into); }
  const fall = game === "dropper" ? falls(tap) : () => {};
  return { frame() { fall(); awake(...(ctx ? [ctx] : []), ...page.sound.knobs.keys()); if (!set) { set = true; page.sound.turn(GAME[game], 0.3); } } };
}
