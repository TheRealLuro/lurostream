// The trained player: a small network that turns senses into what the hand should do. Trained by train.py.
export class Brain {
  constructor(saved, senses) {
    // A player trained on other senses would steer by the wrong numbers, so it is refused.
    if (saved.senses.join() !== senses.join()) throw new Error("this player was trained on different senses: train it again");
    this.saved = saved;
    this.layers = saved.layers.map((l) => ({ ...l, weight: Float32Array.from(l.weight), bias: Float32Array.from(l.bias) }));
  }
  think(senses) {
    const { mean, scale } = this.saved;
    let x = Float32Array.from(senses, (v, i) => Math.max(-6, Math.min(6, (v - mean[i]) * scale[i])));
    this.layers.forEach((l, n) => {
      const y = new Float32Array(l.out);
      for (let o = 0; o < l.out; o++) {
        let sum = l.bias[o];
        for (let i = 0, w = o * l.in; i < l.in; i++, w++) sum += l.weight[w] * x[i];
        y[o] = n < this.layers.length - 1 ? Math.tanh(sum) : sum;
      }
      x = y;
    });
    return x;
  }
}
