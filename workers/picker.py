# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22"]
# ///
"""Chooses which chat comment to answer, and learns from how chat reacts.

It carries over the bandit of a topic model from another project of the owner's: a Bayesian linear regression with
Thompson sampling, updated exactly from every result, with each choice's chance logged. There, the starting point is a
trained network. Here it is a rule, because public chat logs do not show which comment a streamer answered, so there is
nothing to train a network on yet. The rule ranks comments by emotion, relevance and uniqueness and fuses the ranks
(Lai and Sato, SIGDIAL 2024).

Reactions reach us late: viewers see the stream after a delay, then need time to type. An answer is judged on the chat
that comes `lag` seconds after it, never on the chat that happens to follow it at once.

Gifts and follows are not choices. The Director always thanks people for them. Who has paid is not something the
picker can see, so it cannot learn to ignore people who have not.

Reads one JSON request per line, writes one JSON answer per line for "pick" and "stats":
  {"do": "event", "id", "at", "user", "text", "kind", "coins"}   everything that appears in chat
  {"do": "answered", "id", "at"}                                 when the twin started speaking its answer
  {"do": "pick", "now", "topic"}                                 -> {"id", "chance", "why"} or {"id": null}
  {"do": "stats"}                                                -> what it has learned
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

FEATURES = ("asks a question", "talks to you directly", "strong emotion", "fits what you are talking about",
            "nobody else said it", "has something to say", "suggests something for the game", "teasing",
            "about the game", "new face")
CHOICES = ("chat", "suggestion", "troll", "politics", "game")
RISKY = ("troll", "politics")
SAME = 0.72  # from here on two comments ask the same thing
WORD = re.compile(r"[a-z0-9']+")
FILLER = frozenset("the and but for are was with this that have has had its it's you your just like what when how why who "
                   "can will would get got not all out now lol lmao haha bro".split())


@dataclass
class Settings:
    lag: float = 10.0            # stream delay plus typing time, until it can be measured
    window: float = 20.0         # seconds of chat an answer is judged on
    earnings: float = 0.4        # 0 = only reactions count, 1 = only gifts count
    max_age: float = 45.0        # older comments are no longer answered
    patient: bool = False        # in a quiet chat comments wait longer, and one person alone may write all of them
    same_person: tuple = (2, 8)  # at most 2 of the last 8 answers
    risky: tuple = (1, 10)       # trolls and politics: at most 1 of the last 10, however well they do


@dataclass
class Event:
    id: str
    at: float
    user: str
    text: str = ""
    kind: str = "chat"
    coins: float = 0.0
    new: bool = False
    worth: float = 0.0  # how much everybody would react if it was answered, from Brain.matters()
    vec: np.ndarray | None = None


@dataclass
class Answer:
    id: str
    user: str
    kind: str
    x: list
    chance: float
    at: float | None = None
    reward: float | None = None


# --- the bandit -------------------------------------------------------------------------------------------------

@dataclass
class NIG:
    m: np.ndarray
    L: np.ndarray
    a: float
    b: float


def prior(dim: int, noise: float = 0.4, lam: float = 6.0, a0: float = 2.0) -> NIG:
    """Trust the rule: weight 1 on its score, and every other clue near 0 until results move it."""
    m = np.zeros(dim + 2)
    m[dim] = 1.0
    return NIG(m, np.diag([lam] * dim + [lam, 1.0]), a0, noise * (a0 - 1))


def posterior(p: NIG, X: np.ndarray, y: np.ndarray) -> NIG:
    L = p.L + X.T @ X
    m = np.linalg.solve(L, p.L @ p.m + X.T @ y)
    b = p.b + 0.5 * float(y @ y + p.m @ p.L @ p.m - m @ L @ m)
    return NIG(m, L, p.a + len(y) / 2, max(b, 1e-9))


def thompson(post: NIG, X: np.ndarray, rng, draws: int = 1000) -> tuple[int, np.ndarray]:
    """The first draw's best comment is the pick. Each comment's share of all draws is its chance."""
    s2 = 1.0 / rng.gamma(post.a, 1.0 / post.b, draws)
    chol = np.linalg.cholesky(np.linalg.inv(post.L))
    W = post.m + np.sqrt(s2)[:, None] * (rng.standard_normal((draws, len(post.m))) @ chol.T)
    best = (W @ X.T).argmax(1)
    return int(best[0]), np.bincount(best, minlength=len(X)) / draws


# --- what a comment looks like -------------------------------------------------------------------------------------

def emotion(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    shouting = len(letters) > 4 and sum(c.isupper() for c in letters) / len(letters) > 0.6
    laughs = len(re.findall(r"\b(?:l+o+l+|lmf?ao+|(?:ha){2,}|omg|wtf|no way|kekw|lul)\b", text.lower()))
    emoji = sum(ord(c) >= 0x1F300 for c in text)
    return min(1.0, 0.4 * shouting + 0.2 * min(text.count("!"), 3) + 0.3 * min(laughs, 2) + 0.2 * min(emoji, 3))


def ranks(v: np.ndarray) -> np.ndarray:
    """1 for the highest. Ties share the average place, so equal comments stay equal."""
    v = np.asarray(v, float)
    return 1 + (v[None] > v[:, None]).sum(1) + ((v[None] == v[:, None]).sum(1) - 1) / 2


def wanted(batch: list[Event]) -> np.ndarray:
    """How much each comment is worth, and more when several people say the same thing."""
    V = np.stack([e.vec for e in batch])
    same = V @ V.T > SAME
    others = [len({o.user for o, s in zip(batch, row) if s} - {e.user}) for e, row in zip(batch, same)]
    return np.array([e.worth for e in batch], float) + 0.7 * np.log2(1 + np.array(others, float))


QUIET = 5  # comments a minute. Up to here everybody who writes something gets an answer: in a small live, silence is what chases people away


def bar(a_minute: float) -> float:
    """What a comment has to be worth to be answered. In a quiet chat everybody who says something gets an answer, in a busy one only the best."""
    return float("-inf") if a_minute <= QUIET else float(np.interp(a_minute, (3, 8, 20, 60), (-0.8, 0.0, 0.8, 1.4)))


def describe(batch: list[Event], topic: np.ndarray | None) -> np.ndarray:
    """One row per comment: the clues in FEATURES, then the rule's score, then 1."""
    words = [set(WORD.findall(e.text.lower())) for e in batch]
    seen = Counter(w for s in words for w in s)
    V = np.stack([e.vec for e in batch])
    alike = V @ V.T - 2 * np.eye(len(batch))
    rows = []
    for i, e in enumerate(batch):
        real = [w for w in words[i] if len(w) > 2 and w not in FILLER]
        rare = np.mean([1 / seen[w] for w in real]) if real else 0.0
        unique = rare * (1 - max(0.0, float(alike[i].max()) if len(batch) > 1 else 0.0))
        rows.append([
            "?" in e.text or bool(re.match(r"\s*(what|why|how|who|when|where|do|did|are|is|can|would|whats)\b", e.text.lower())),
            bool(words[i] & {"you", "your", "you're", "youre", "u", "ur"}),
            emotion(e.text),
            max(0.0, float(V[i] @ topic)) if topic is not None else 0.0,
            unique,
            min(1.0, len(real) / 6),
            e.kind == "suggestion", e.kind == "troll", e.kind == "game", e.new,
        ])
    F = np.array(rows, float)
    fused = sum(1 / (60 + ranks(F[:, k])) for k in (2, 3, 4))
    rule = 0.3 * (fused - fused.mean()) / (fused.std() + 1e-9) if len(batch) > 1 else np.zeros(1)
    if any(e.worth for e in batch):
        rule = rule + 0.8 * wanted(batch)
    return np.hstack([F, rule[:, None], np.ones((len(batch), 1))])


# --- what an answer earned -----------------------------------------------------------------------------------------

def reward(at: float, following: float | None, events: list[Event], s: Settings) -> float | None:
    """How much more chat did than it was already doing, `lag` seconds after the answer. None if the next answer came
    so soon that its share of chat is too short to judge."""
    start = at + s.lag
    end = start + s.window if following is None else min(start + s.window, following + s.lag)
    if end - start < 5:
        return None
    people, before, coins = set(), 0, 0.0
    for e in events:
        if start <= e.at < end:
            people.add(e.user)
            coins += e.coins
        elif start - 60 <= e.at < start:
            before += 1
    react = math.log((len(people) + 1) / (before / 60 * (end - start) + 1))
    # Capped, so that one huge gift does not teach it that whatever came before was genius.
    return (1 - s.earnings) * react + s.earnings * min(3.0, math.log10(1 + coins))


def measure_lag(answers: list[float], chat: list[float], longest: int = 40) -> float | None:
    """When does chat start to pick up after an answer? None until the pattern is clear.

    Answers given at a steady rhythm look alike one beat later, so the earliest clear rise wins, not the highest."""
    if len(answers) < 40 or len(chat) < 200:
        return None
    chat = np.sort(np.asarray(chat, float))
    a = np.asarray(answers, float)[:, None]
    lags = np.arange(2, longest + 1, dtype=float)[None]
    count = lambda x: np.searchsorted(chat, x)  # noqa: E731
    step = (count(a + lags + 4) - count(a + lags)) - (count(a + lags) - count(a + lags - 4))
    score = step.mean(0) / (step.std(0) / math.sqrt(len(a)) + 1e-9)
    if score.max() < 4:
        return None
    i = int(np.argmax(score >= max(4.0, 0.7 * score.max())))  # the first clear rise, then up to its top
    while i + 1 < len(score) and score[i + 1] > score[i]:
        i += 1
    return float(lags[0, i])


# --- the picker ----------------------------------------------------------------------------------------------------

@dataclass
class Picker:
    embed: object                      # list of texts -> unit vectors
    settings: Settings = field(default_factory=Settings)
    log: Path | None = None            # every judged answer, one JSON line each
    seed: int | None = None

    def __post_init__(self):
        self.rng = np.random.default_rng(self.seed)
        self.events: deque[Event] = deque(maxlen=20000)
        self.waiting: dict[str, Event] = {}
        self.people: set[str] = set()
        self.answers: list[Answer] = []
        self.said: deque = deque(maxlen=40)
        self.X, self.y = [], []
        if self.log:
            logs = [self.log]
            live_log = self.log.with_name("live_picks.jsonl")
            if live_log != self.log and live_log.exists():
                logs.append(live_log)
            for log_path in logs:
                if log_path.exists():
                    for line in log_path.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        row = json.loads(line)
                        if len(row["x"]) == len(FEATURES) + 2:  # answers judged by an older set of clues do not fit
                            self.X.append(row["x"])
                            self.y.append(row["reward"])

    def event(self, e: Event) -> None:
        e.new = e.user not in self.people
        self.people.add(e.user)
        self.events.append(e)
        if e.kind in CHOICES and WORD.search(e.text.lower()):
            self.waiting[e.id] = e

    def learned(self) -> NIG:
        p = prior(len(FEATURES))
        return posterior(p, np.array(self.X), np.array(self.y)) if self.y else p

    def allowed(self, now: float) -> list[Event]:
        """Rules that results can never overrule."""
        s = self.settings
        quiet = self.a_minute(now) <= QUIET and s.patient
        self.waiting = {k: e for k, e in self.waiting.items() if now - e.at <= (max(s.max_age, 45.0) if quiet else s.max_age)}
        lately = Counter(a.user for a in self.answers[-(s.same_person[1] - 1):])
        risky = sum(a.kind in RISKY for a in self.answers[-(s.risky[1] - 1):])
        return [e for e in self.waiting.values()
                if (quiet or lately[e.user] < s.same_person[0]) and not (e.kind in RISKY and risky >= s.risky[0])]

    def a_minute(self, now: float) -> float:
        return sum(now - e.at < 60 and e.kind in CHOICES for e in self.events)

    def pick(self, now: float, topic: str = "", least: float | None = None) -> dict:
        """The comment to answer, or none if nothing is worth at least `least`."""
        self.judge(now)
        batch = self.allowed(now)
        if not batch:
            return {"id": None}
        texts = [e.text for e in batch if e.vec is None] + ([topic] if topic else [])
        vecs = iter(self.embed(texts)) if texts else iter(())
        for e in batch:
            if e.vec is None:
                e.vec = next(vecs)
        about = next(vecs) if topic else None
        if least is not None:
            lately = [v for at, v in self.said if now - at < 180]  # what was answered a moment ago is not answered again
            batch = [e for e, w in zip(batch, wanted(batch)) if w >= least and not any(float(e.vec @ v) > SAME for v in lately)]
            if not batch:
                return {"id": None}
        X = describe(batch, about)
        post = self.learned()
        i, chances = thompson(post, X, self.rng)
        e = batch[i]
        self.said.append((now, e.vec))
        for o in batch:  # whoever asked the same has been answered too
            if o is e or least is not None and float(o.vec @ e.vec) > SAME:
                del self.waiting[o.id]
        self.answers.append(Answer(e.id, e.user, e.kind, X[i].tolist(), float(chances[i])))
        gain = X[i, :len(FEATURES)] * post.m[:len(FEATURES)]
        why = [FEATURES[k] for k in np.argsort(-gain)[:2] if gain[k] > 0.02]
        return {"id": e.id, "chance": round(float(chances[i]), 3), "of": len(batch), "why": why or ["the starting rule"]}

    def answered(self, id: str, at: float) -> None:
        next(a for a in reversed(self.answers) if a.id == id).at = at

    def judge(self, now: float) -> None:
        """Learns from every answer whose reactions are in."""
        s = self.settings
        said = [a for a in self.answers if a.at is not None]
        for a, after in zip(said, said[1:] + [None]):
            if a.reward is not None or now < a.at + s.lag + s.window:
                continue
            r = reward(a.at, after.at if after else None, list(self.events), s)
            a.reward = math.nan if r is None else r
            if r is None:
                continue
            self.X.append(a.x)
            self.y.append(r)
            if self.log:
                row = {"at": a.at, "kind": a.kind, "x": a.x, "chance": a.chance, "reward": r, "lag": s.lag}
                with self.log.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
        found = measure_lag([a.at for a in said], [e.at for e in self.events])
        if found is not None:
            s.lag = found

    def stats(self) -> dict:
        w = self.learned().m[:len(FEATURES)]
        return {"judged": len(self.y), "lag": self.settings.lag,
                "learned": {FEATURES[k]: round(float(w[k]), 2) for k in np.argsort(-np.abs(w))}}


class MiniLM:
    """all-MiniLM-L6-v2 on the processor: turns text into 384 numbers so that similar meanings are close."""

    def __init__(self, folder: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_truncation(64)
        self.tok.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.net = ort.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.net.get_inputs()}

    def __call__(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.net.get_outputs()[0].shape[-1]), np.float32)
        batch = self.tok.encode_batch(texts)
        ids, mask = np.array([b.ids for b in batch]), np.array([b.attention_mask for b in batch])
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        hidden = self.net.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
        v = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return v / np.linalg.norm(v, axis=1, keepdims=True)


def main(model_dir: str, log: str) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    picker = Picker(MiniLM(Path(model_dir)), log=Path(log))
    print(json.dumps({"ready": True, "judged": len(picker.y)}), flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        r = json.loads(line)
        do = r.pop("do")
        if do == "event":
            picker.event(Event(**r))
        elif do == "answered":
            picker.answered(**r)
        elif do == "pick":
            print(json.dumps(picker.pick(**r)), flush=True)
        elif do == "stats":
            print(json.dumps(picker.stats()), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
