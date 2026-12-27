"""A game in Python for the trainer, without any JavaScript: keep the hand on a dot that wanders about.

    uv run --script games/train.py follow --serve "python games/examples/follow.py" --minutes 0.5

The trainer starts this with <game> <how many> <seed> <crowd>. It writes one line of JSON, and then for each game, as 32 bit
floats: its senses, the reward, whether the try ended, and its extras. After that it reads one float per action and goes on."""
import json
import random
import sys
from array import array

SENSES = ["dot_off_to_the_side", "dot_speed", "hand_speed", "time_left"]
ACTIONS = ["push"]
EXTRA = ["ended", "on_the_dot"]
LONG = 100  # decisions in a try


class Follow:
    def __init__(self, seed):
        self.random = random.Random(seed)
        self.begin()

    def begin(self):
        self.dot, self.way, self.hand, self.speed, self.n, self.on = self.random.uniform(-1, 1), 0.0, 0.0, 0.0, 0, 0

    def step(self, push):
        self.speed = 0.8 * self.speed + 0.05 * max(-1.0, min(1.0, push))
        self.hand += self.speed
        self.way = 0.9 * self.way + self.random.gauss(0, 0.01)
        self.dot += self.way
        if abs(self.dot) > 1:  # it bounces off the walls
            self.dot, self.way = max(-1.0, min(1.0, self.dot)), -self.way
        off = abs(self.dot - self.hand)
        self.n += 1
        self.on += off < 0.1
        return 0.2 - min(off, 1.0), float(self.n == LONG)

    def sense(self):
        return [self.dot - self.hand, self.way * 20, self.speed * 5, 1 - self.n / LONG]


def main(game="follow", count="1", seed="0", crowd="none"):
    games = [Follow(int(seed) * 1000 + i) for i in range(int(count))]
    out, inp = sys.stdout.buffer, sys.stdin.buffer
    out.write((json.dumps({"game": game, "count": len(games), "senses": SENSES, "actions": ACTIONS, "extra": EXTRA, "score": "on_the_dot"}) + "\n").encode())
    results = [(0.0, 0.0, [0.0, 0.0])] * len(games)
    while True:
        rows = array("f")
        for g, (reward, ended, extra) in zip(games, results):
            rows.extend([*g.sense(), reward, ended, *extra])
        out.write(rows.tobytes())
        out.flush()
        got = inp.read(4 * len(ACTIONS) * len(games))
        if len(got) < 4 * len(ACTIONS) * len(games):
            return
        results = []
        for g, push in zip(games, array("f", got)):
            reward, ended = g.step(push)
            results.append((reward, ended, [ended, g.on / g.n]))
            if ended:
                g.begin()  # the next try starts at once, and its first senses go out with this result


if __name__ == "__main__":
    main(*sys.argv[1:])
