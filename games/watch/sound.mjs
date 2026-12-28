// The sound of the stream has two layers and nothing else: the game's own sound, and the voice (it comes in from the talker, GET /_voice). /stream plays both. For a stream
// program with a fader for each, /stream?sound=game plays only the game and /voice only the voice.
// Nothing here evens out or fills up a quiet layer: a compressor turns everything soft up by itself, and that was heard as a drone under the whole stream.
const GAME = { dropper: 0.5, strimmer: 0.3, "leaf-blower": 0.5 }; // how loud each game is. It stays the same while somebody talks: the owner does not want the game to dip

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

/** The page that is only the voice, for a stream program. */
export function voice() {
  const ctx = new AudioContext(), end = limiter(ctx); end.out.connect(ctx.destination); speech(ctx, end.into); setInterval(() => awake(ctx), 500);
}

/** The sound of the page with the game. `only` is "game" when the voice has a page of its own. */
export function sound(page, game, only) {
  const ctx = only ? null : new AudioContext(); let set = false;
  if (ctx) { const end = limiter(ctx); page.sound.straight(end.out, ctx); speech(ctx, end.into); }
  return { frame() { awake(...(ctx ? [ctx] : []), ...page.sound.knobs.keys()); if (!set) { set = true; page.sound.turn(GAME[game], 0.3); } } };
}
