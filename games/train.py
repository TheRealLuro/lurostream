# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "numpy"]
# [[tool.uv.index]]
# name = "cu128"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# [tool.uv.sources]
# torch = [{ index = "cu128", marker = "sys_platform != 'darwin'" }]
# ///
"""Teaches a small network to play one of the games by practising with drawing off (PPO).

    uv run --script games/train.py starter --minutes 2
    uv run --script games/train.py dropper --minutes 10

Saves games/players/<game>.json whenever it plays better than before; the game on screen reads that file."""
import argparse, json, math, os, subprocess, sys, time
from pathlib import Path
import numpy as np
import torch
from torch import nn

HERE = Path(__file__).resolve().parent


class Games:
    """All the practice games, spread over a few processes."""
    def __init__(self, game, processes, each, seed, crowd, serve=None):
        self.p = [subprocess.Popen([*(serve.split() if serve else ("node", str(HERE / "serve.mjs"))), game, str(each), str(seed + i), crowd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
                  for i in range(processes)]
        self.about = [json.loads(self.line(p)) for p in self.p][0]
        self.each, self.n = each, processes * each
        self.S, self.A, self.X = (len(self.about[k]) for k in ("senses", "actions", "extra"))
        self.width = self.S + 2 + self.X

    @staticmethod
    def line(p):
        out = bytearray()
        while not out.endswith(b"\n"):
            c = p.stdout.read(1)
            if not c: raise RuntimeError("a practice process stopped before it began")
            out += c
        return bytes(out)

    def hear(self):
        rows = []
        for p in self.p:
            want, got = self.each * self.width * 4, bytearray()
            while len(got) < want:
                c = p.stdout.read(want - len(got))
                if not c: raise RuntimeError("a practice process stopped")
                got += c
            rows.append(np.frombuffer(bytes(got), np.float32).reshape(self.each, self.width))
        a = np.concatenate(rows)
        return a[:, :self.S], a[:, self.S], a[:, self.S + 1], a[:, self.S + 2:]

    def play(self, actions):
        a = actions.astype(np.float32).reshape(len(self.p), -1)
        for p, row in zip(self.p, a): p.stdin.write(row.tobytes())
        return self.hear()

    def close(self):
        for p in self.p:
            try: p.stdin.close()
            except OSError: pass
        for p in self.p: p.wait(10)


def body(inputs, outputs, size, last):
    layers, width = [], inputs
    for s in size:
        l = nn.Linear(width, s); nn.init.orthogonal_(l.weight, math.sqrt(2)); nn.init.zeros_(l.bias)
        layers += [l, nn.Tanh()]; width = s
    l = nn.Linear(width, outputs); nn.init.orthogonal_(l.weight, last); nn.init.zeros_(l.bias)
    return nn.Sequential(*layers, l)


class Player(nn.Module):
    def __init__(self, S, A, size=(256, 256)):
        super().__init__()
        self.move, self.worth = body(S, A, size, 0.01), body(S, 1, size, 1.0)
        self.loose = nn.Parameter(torch.full((A,), -0.7))
        self.register_buffer("mean", torch.zeros(S)); self.register_buffer("var", torch.ones(S)); self.register_buffer("seen", torch.tensor(1e-3))

    def learn_scale(self, x):
        n, m, v = x.shape[0], x.mean(0), x.var(0, unbiased=False)
        t = self.seen + n; d = m - self.mean
        self.var.copy_((self.var * self.seen + v * n + d * d * self.seen * n / t) / t); self.mean.add_(d * n / t); self.seen.copy_(t)

    def scale(self, x): return ((x - self.mean) / torch.sqrt(self.var + 1e-4)).clamp(-6, 6)
    def spread(self): return self.loose.clamp(-3, 0.3)

    def odds(self, mean, act):
        s = self.spread()
        return (-0.5 * ((act - mean) / s.exp()) ** 2 - s - 0.919).sum(-1)


def save(path, player, about, note):
    layers = [m for m in player.move if isinstance(m, nn.Linear)]
    r = lambda t: [round(float(v), 5) for v in t.flatten().tolist()]
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"game": about["game"], "note": note, "senses": about["senses"], "actions": about["actions"], "mean": r(player.mean), "scale": r(1 / torch.sqrt(player.var + 1e-4)),
                                "layers": [{"in": l.in_features, "out": l.out_features, "weight": r(l.weight), "bias": r(l.bias)} for l in layers]}))
    os.replace(part, path)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("game"); a.add_argument("--minutes", type=float, default=10); a.add_argument("--processes", type=int, default=max(1, min(6, (os.cpu_count() or 4) - 2))); a.add_argument("--each", type=int, default=64)
    a.add_argument("--steps", type=int, default=128); a.add_argument("--rate", type=float, default=3e-4); a.add_argument("--gamma", type=float, default=0.985); a.add_argument("--seed", type=int, default=1)
    a.add_argument("--crowd", default="mixed"); a.add_argument("--serve", help="your own program instead of serve.mjs, such as \"python mygame.py\""); a.add_argument("--score", help="which extra says how good a finished game was, when it is not the game's own SCORE"); a.add_argument("--out"); a.add_argument("--resume", help="carry on from this player")
    a.add_argument("--stop", type=Path, help="finish early and save as soon as this file is there"); a.add_argument("--loose", type=float, default=None); a.add_argument("--entropy", type=float, default=0.002)
    a.add_argument("--hold", type=float, default=0.05, help="how much a game's own driver, if it has one, still counts once the player has learned from it")
    o = a.parse_args()
    torch.manual_seed(o.seed); torch.set_num_threads(2)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    g = Games(o.game, o.processes, o.each, o.seed, o.crowd, o.serve)
    o.score = o.score or g.about["score"]
    path = Path(o.out) if o.out else HERE / "players" / f"{o.game}.json"
    keep = path.with_suffix(".pt")
    p = Player(g.S, g.A).to(dev); opt = torch.optim.Adam(p.parameters(), lr=o.rate, eps=1e-5)
    if o.resume:
        old = torch.load(Path(o.resume).with_suffix(".pt"), map_location=dev, weights_only=True)
        was, now = json.loads(Path(o.resume).with_suffix(".json").read_text())["senses"], g.about["senses"]
        if was != now:  # new senses start out ignored; the ones it knew keep their meaning
            at = torch.tensor([was.index(n) if n in was else -1 for n in now], device=dev); knew = at >= 0
            for k in ("move.0.weight", "worth.0.weight"): w = torch.zeros(old[k].shape[0], len(now), device=dev); w[:, knew] = old[k][:, at[knew]]; old[k] = w
            for k, fill in (("mean", 0.0), ("var", 1.0)): v = torch.full((len(now),), fill, device=dev); v[knew] = old[k][at[knew]]; old[k] = v
            old["seen"] = torch.tensor(2e6, device=dev)
        p.load_state_dict(old)
    if o.loose is not None: p.loose.data.fill_(o.loose)
    names = g.about["extra"]; good = names.index(o.score)
    # A game can have senses called drive_<action>: what a plain hand-written driver would do now. The player copies it first, and is
    # then let go more and more, so that it can learn what the driver does not know.
    hints = [f"drive_{a}" for a in g.about["actions"]]; hints = [g.about["senses"].index(h) if h in g.about["senses"] else -1 for h in hints]; taught = [i for i, h in enumerate(hints) if h >= 0]; hints = [h for h in hints if h >= 0]
    print(f"{o.game}: {g.n} games at once, {g.S} senses, {g.A} actions, on {dev}", flush=True)
    s, *_ = g.hear(); s = torch.as_tensor(s.copy(), device=dev)
    T, N, start, said, best, total, done = o.steps, g.n, time.time(), 0, -1e9, 0, []
    while (spent := time.time() - start) < o.minutes * 60 and not (o.stop and o.stop.exists()):
        for q in opt.param_groups: q["lr"] = o.rate * max(0.08, 1 - spent / (o.minutes * 60))
        lead = 0.0 if not taught else o.hold if o.resume else max(o.hold, 1 - spent / (o.minutes * 60 * 0.4))
        H = torch.zeros(T, N, len(taught), device=dev); S = torch.zeros(T, N, g.S, device=dev); A = torch.zeros(T, N, g.A, device=dev); L = torch.zeros(T, N, device=dev); V = torch.zeros(T + 1, N, device=dev); R = torch.zeros(T, N, device=dev); D = torch.zeros(T, N, device=dev)
        with torch.no_grad():
            p.learn_scale(s)
            for t in range(T):
                x = p.scale(s); m = p.move(x); act = m + torch.randn_like(m) * p.spread().exp()
                H[t] = s[:, hints]
                S[t], A[t], L[t], V[t] = x, act, p.odds(m, act), p.worth(x).squeeze(-1)
                n, r, d, e = g.play(act.cpu().numpy())
                R[t] = torch.as_tensor(r.copy(), device=dev); D[t] = torch.as_tensor(d.copy(), device=dev)
                done += [e[i].copy() for i in np.nonzero(d)[0]]
                s = torch.as_tensor(n.copy(), device=dev)
            V[T] = p.worth(p.scale(s)).squeeze(-1)
            G = torch.zeros(T, N, device=dev); run = torch.zeros(N, device=dev)
            for t in reversed(range(T)):
                run = R[t] + o.gamma * V[t + 1] * (1 - D[t]) - V[t] + o.gamma * 0.95 * (1 - D[t]) * run; G[t] = run
        x, act, old, adv = S.flatten(0, 1), A.flatten(0, 1), L.flatten(), G.flatten(); hint = H.flatten(0, 1); ret = adv + V[:T].flatten(); adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        for _ in range(4):
            order = torch.randperm(T * N, device=dev); stop = False
            for b in order.split(T * N // 8):
                m = p.move(x[b]); new = p.odds(m, act[b]); ratio = (new - old[b]).exp()
                loss = -torch.min(ratio * adv[b], ratio.clamp(0.8, 1.2) * adv[b]).mean() + 0.5 * (p.worth(x[b]).squeeze(-1) - ret[b]).pow(2).mean() - o.entropy * p.spread().sum() + 0.002 * (m.abs() - 1).clamp(min=0).pow(2).mean()
                if taught: loss = loss + lead * (m[:, taught] - hint[b]).pow(2).mean()
                opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(p.parameters(), 0.5); opt.step()
                if (old[b] - new).mean().item() > 0.03: stop = True; break
            if stop: break
        total += T * N
        if len(done) >= 400 and time.time() - said > 15 or time.time() - start > o.minutes * 60:
            e = np.array(done[-4000:]) if done else np.zeros((1, g.X)); done.clear(); said = time.time(); score = float(e[:, good].mean())
            print(f"{spent / 60:5.1f} min  {total / 1e6:6.1f}M decisions  reward {R.mean().item():+.3f}  loose {p.spread().exp().mean().item():.2f}  " + "  ".join(f"{k} {v:.2f}" for k, v in zip(names, e.mean(0))), flush=True)
            if score >= best:
                best = score; save(path, p, g.about, {"decisions": total, o.score: round(score, 4)}); torch.save(p.state_dict(), keep)
    save(path.with_name(path.stem + "-last.json"), p, g.about, {"decisions": total}); torch.save(p.state_dict(), path.with_name(path.stem + "-last.pt"))
    g.close(); print(f"best {o.score} {best:.3f}; saved {path}", flush=True)


if __name__ == "__main__": main()
