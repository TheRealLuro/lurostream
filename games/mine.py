"""What the owner did when they played the games themselves (data/games/mine, written by watch/mine.mjs), ready for a player to learn from."""
import json
from pathlib import Path

SOON = 4  # a player's hand gets where it wants to be about 0.4 s later, so what it should want now is where the owner's hand is by then


def recordings(folder, game):
    """The recordings of one game, oldest first: (name, how many moments)."""
    out = []
    for about in sorted(Path(folder).glob(f"{game}-*.json")):
        try:
            d = json.loads(about.read_text(encoding="utf-8"))
            n = about.with_suffix(".bin").stat().st_size // (4 * (len(d["senses"]) + len(d["hands"])))
        except (OSError, ValueError, KeyError):  # the game was closed before anything was played
            continue
        if n:
            out.append((about.stem, n))
    return out


def minutes(folder, game):
    return round(sum(n for _, n in recordings(folder, game)) / 600, 2)


def wants(hands, names, actions):
    """What a player would have to want, moment by moment, for its keys and mouse to do what the owner's did. Keys stay as they are
    in the middle of their range (see Walker.frame), so letting go takes a clear value too."""
    import numpy as np
    col = {h: hands[:, i] for i, h in enumerate(names)}
    now = lambda h: np.concatenate([col[h][1:], col[h][-1:]])  # what is decided now shows in the hands a moment later
    out = {a: now(a) for a in actions if a in col}
    if "walk" in out:
        out["walk"] = np.where(out["walk"] > 0, 1.0, np.where(out["walk"] < 0, -1.0, -0.72))
    if "side" in out:
        held = col["side"]
        out["side"] = np.where(out["side"] != 0, out["side"], -0.2 * np.sign(held))
    if "turn" in out:
        t = np.pad(col["turn"], (0, SOON + 1), "edge")
        out["turn"] = np.clip((t[SOON - 1:][:len(hands)] + t[SOON:][:len(hands)] + t[SOON + 1:][:len(hands)]) / 3, -1, 1)
    return out


def load(folder, game, senses, actions):
    """(what was sensed, what to want, which of the actions that covers), or None. Senses that a recording does not have are 0."""
    import numpy as np
    X, Y, which = [], [], None
    for name, _ in recordings(folder, game):
        about = json.loads((Path(folder) / f"{name}.json").read_text(encoding="utf-8"))
        had, wide = {s: i for i, s in enumerate(about["senses"])}, len(about["senses"]) + len(about["hands"])
        raw = np.fromfile(Path(folder) / f"{name}.bin", np.float32)
        raw = raw[:len(raw) // wide * wide].reshape(-1, wide)
        if len(raw) < 20 or not np.isfinite(raw).all():
            continue
        x = np.zeros((len(raw), len(senses)), np.float32)
        for i, s in enumerate(senses):
            if s in had:
                x[:, i] = raw[:, had[s]]
        w = wants(raw[:, len(had):], about["hands"], actions)
        which = [i for i, a in enumerate(actions) if a in w]
        X.append(x)
        Y.append(np.stack([w[actions[i]] for i in which], 1).astype(np.float32))
    return (np.concatenate(X), np.concatenate(Y), which) if X else None
