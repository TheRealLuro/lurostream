// The sound of the stream, all of it: whoever opens the page needs no other source. The voice comes in from the talker (GET /_voice). The game's own sound goes through one knob (see first.js): it always runs under the voice, a little lower while somebody talks. Gifts, levels and
// crashes get short sounds, made here from plain tones, so there is no music that somebody else owns. Dropper has no sound of its own and gets wind.
const GAME = { dropper: 0.42, strimmer: 0.57, "leaf-blower": 0.7 }, UNDER = 0.6; // how loud each game is, and how much of that is left under the voice

/** The last thing before the speakers. It catches the peaks, so a scream is loud but never crackles. */
function limiter(ctx) {
  const stop = new DynamicsCompressorNode(ctx, { threshold: -6, ratio: 20, knee: 0, attack: 0.001, release: 0.08 }), down = new GainNode(ctx, { gain: 0.66 });
  stop.connect(down); return { into: stop, out: down };
}

/** Plays the voice as it comes in: 16 bit, 24000 a second. A little is kept in hand, so a hiccup of the PC is not heard. */
async function speech(ctx, to) {
  const RATE = 24000, up = new GainNode(ctx, { gain: 2.1 }), even = new DynamicsCompressorNode(ctx, { threshold: -20, ratio: 3, attack: 0.004, release: 0.16, knee: 8 });
  let hand = 0.25; // seconds in hand. Every hiccup makes it longer, because a gap inside a word sounds like mumbling
  up.connect(even); even.connect(to);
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

export function sound(page, game, me) {
  const ctx = new AudioContext(), all = new GainNode(ctx, { gain: 0.5 }), end = limiter(ctx); all.connect(end.into); page.sound.straight(end.out, ctx);
  const wake = () => { for (const c of [ctx, ...page.sound.knobs.keys()]) if (c.state === "suspended") c.resume().catch(() => {}); };
  speech(ctx, end.into);
  let until = 0, clock = 0, level = -1, ring = 0, wind = null;
  const knob = (v, slow) => page.sound?.turn(v, slow);
  /** One tone that fades out: when it starts, its pitch, how long, how loud, its shape, and the pitch it slides to. */
  function tone(at, pitch, long, loud, shape = "triangle", to = pitch) {
    const t = ctx.currentTime + at, o = new OscillatorNode(ctx, { type: shape, frequency: pitch }), g = new GainNode(ctx, { gain: 0 });
    o.frequency.exponentialRampToValueAtTime(Math.max(20, to), t + long);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(loud, t + 0.008); g.gain.exponentialRampToValueAtTime(0.0008, t + long);
    o.connect(g).connect(all); o.start(t); o.stop(t + long + 0.02);
  }
  const noise = () => { const b = new AudioBuffer({ length: ctx.sampleRate * 2, sampleRate: ctx.sampleRate }), d = b.getChannelData(0); let p = 0; for (let i = 0; i < d.length; i++) d[i] = p = 0.86 * p + 0.14 * (Math.random() * 2 - 1) * 2.4; return b; };
  function thump(loud) {
    tone(0, 150, 0.35, loud, "sine", 38);
    const s = new AudioBufferSourceNode(ctx, { buffer: noise() }), g = new GainNode(ctx, { gain: loud * 0.7 }); g.gain.exponentialRampToValueAtTime(0.0008, ctx.currentTime + 0.25); s.connect(g).connect(all); s.start(0, 0, 0.3);
  }
  if (game === "dropper") {
    const s = new AudioBufferSourceNode(ctx, { buffer: noise(), loop: true }), f = new BiquadFilterNode(ctx, { type: "bandpass", frequency: 420, Q: 0.6 }); wind = { f, g: new GainNode(ctx, { gain: 0 }) };
    s.connect(f).connect(wind.g).connect(ctx.destination); s.start(); // through the game's knob, like a sound of the game
  }
  return {
    /** Bright and up for help, low and down for trouble. The more coins, the more of it. */
    gift(m) {
      const big = m.coins >= 1000 ? 3 : m.coins >= 99 ? 2 : 1;
      if (m.kind === "help") [660, 880, 1100, 1320].slice(0, big + 1).forEach((p, i) => tone(i * 0.09, p, 0.45, 0.34));
      else { [220, 175, 131, 98].slice(0, big + 1).forEach((p, i) => tone(i * 0.13, p, 0.4, 0.4, "sawtooth", p * 0.94)); tone(0, 1250, 0.05, 0.16, "square"); }
      if (big > 1) thump(0.5);
    },
    moment(m) {
      if (m.what === "level" || m.what === "record") [523, 659, 784, 1047].forEach((p, i) => tone(i * 0.08, p, 0.5, 0.3));
      if (m.what === "crash") thump(0.85);
      if (m.what === "streak over") [392, 330, 262, 165].forEach((p, i) => tone(i * 0.17, p, 0.5, 0.36, "triangle", p * 0.92));
      if (m.what === "close") [0, 0.5, 1].forEach((t) => tone(t, 990, 0.09, 0.22, "square"));
    },
    voice(seconds) { until = clock + seconds; },
    frame(dt) {
      clock += dt; wake();
      const now = clock < until + 0.6 ? 0 : 1; // stays down between two sentences, so the game does not jump up and down
      if (now !== level) { level = now; knob(GAME[game] * (now ? 1 : UNDER), now ? 0.6 : 0.15); all.gain.setTargetAtTime(now ? 0.5 : 0.3, ctx.currentTime, 0.15); }
      if (!wind) return;
      const { tap } = me, fast = Math.min(3, tap.pace || 1);
      wind.g.gain.setTargetAtTime(me.alive ? 0.5 + 0.16 * fast : 0.12, ctx.currentTime, 0.2); wind.f.frequency.setTargetAtTime(300 + 170 * fast + (me.shift?.down ? 320 : 0), ctx.currentTime, 0.25);
      if (tap.me.next > ring) tone(0, 523 * 2 ** ((tap.me.next % 12) / 12), 0.16, 0.13, "sine");
      ring = tap.me.next;
    },
  };
}
