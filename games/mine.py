"""What the owner did when they played the games themselves (data/games/mine, written by watch/mine.mjs), ready for a player to learn from."""
import json
import math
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


LINE = ["ahead", "right", "next_ahead", "next_right", "along", "across", "off", "work", "far"]


def _wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def _seen(me, at, after, way, off, work, far):
    """The senses of a plan, the way route.mjs works them out: where to be, what comes after that, and which way to go or look."""
    x, z, s, c = me
    to = lambda p: (-s * (p[0] - x) - c * (p[1] - z), c * (p[0] - x) - s * (p[1] - z))
    (a, r), (na, nr), clip = to(at), to(after), lambda v: max(-2.0, min(2.0, v))
    d = math.hypot(a, r) or 1
    return [a / d, r / d, clip(na / 6), clip(nr / 6), -s * way[0] - c * way[1], c * way[0] - s * way[1], clip(off), work, min(3.0, far / 20)], math.atan2(r, a)


def _circling(rows, keys):
    """Leaf Blower. What the owner was up to shows in what they did next: carrying a shredder, fetching one, or going round one."""
    n, out = len(rows), [None] * len(rows)
    held = [bool(r["machine"]["carrying_shredder"]) for r in rows]
    put, take = [None] * n, [None] * n
    for i in range(n - 2, -1, -1):
        put[i] = i + 1 if held[i] and not held[i + 1] else put[i + 1]
        take[i] = i + 1 if held[i + 1] and not held[i] else take[i + 1]
    for i in range(1, n - 13):
        r, p = rows[i], rows[i]["position"]
        yaw = math.radians(r["rotation"]["yaw"])
        me, k = (p["x"], p["z"], math.sin(yaw), math.cos(yaw)), keys[i]
        side = -0.2 if k["key_d"] else 0.2 if k["key_a"] else 0.0
        goal = None
        if held[i] and put[i]:
            q = rows[put[i]]["position"]; goal = (q["x"], q["z"])
        elif not held[i] and take[i] and take[i] - i <= 35:
            m = min(rows[take[i] - 1]["shredders"], key=lambda m: m["metres"], default=None); goal = m and (m["x"], m["z"])
        if goal:
            d = math.hypot(goal[0] - me[0], goal[1] - me[1]) or 1
            seen, err = _seen(me, goal, goal, ((goal[0] - me[0]) / d, (goal[1] - me[1]) / d), 0, 0, d)
            if abs(err) > 1.6:
                continue
            out[i] = seen + [-0.75 if abs(err) >= 1 else 1, side, 1 if abs(err) < 0.4 else -1, max(-1, min(1, err * 1.6)), -1]
            continue
        mills = [m for m in r["shredders"] if m["working"]]
        m = min(mills, key=lambda m: m["metres"], default=None)
        if not m or m["metres"] > 14 or held[i]:
            continue
        soon, d = rows[i + 12]["position"], m["metres"] or 1
        t, u = math.atan2(me[1] - m["z"], me[0] - m["x"]), math.atan2(soon["z"] - m["z"], soon["x"] - m["x"])
        way, want = (1 if _wrap(u - t) >= 0 else -1), math.hypot(soon["x"] - m["x"], soon["z"] - m["z"])
        if abs(_wrap(u - t)) * d < 0.8 and abs(want - d) < 0.8:
            continue  # standing about says nothing about which way round
        a = t + way * 1.5 / max(4, d); spot = (m["x"] + math.cos(a) * d, m["z"] + math.sin(a) * d)
        seen, _ = _seen(me, spot, (m["x"], m["z"]), ((m["x"] - me[0]) / d, (m["z"] - me[1]) / d), (want - d) * 0.4, 1, 0)
        err = math.atan2(me[3] * (m["x"] - me[0]) - me[2] * (m["z"] - me[1]), -me[2] * (m["x"] - me[0]) - me[3] * (m["z"] - me[1]))
        if abs(err) > 0.9:
            continue  # gathering leaves off to the side, which is something else than going round
        off = want - d
        out[i] = seen + [1 if off < -1.4 else -1 if off > 1.4 else 0 if k["key_s"] else -0.72, 1 if seen[1] >= 0 else -1, -1, max(-1, min(1, err * 2)), 1 if abs(err) < 0.6 else -1]
    return out


def _mowing(rows, keys):
    """Strimmer. Straight stretches of at least 6 m are the owner's rows, and between two of them they were turning into the next one."""
    n, out = len(rows), [None] * len(rows)
    P = [(r["position"]["x"], r["position"]["z"]) for r in rows]
    parts, i = [], 0
    while i < n - 5:
        j, h = i + 5, None
        while j < n:
            d = math.hypot(P[j][0] - P[i][0], P[j][1] - P[i][1])
            last = math.atan2(P[j][1] - P[j - 5][1], P[j][0] - P[j - 5][0]); all_ = math.atan2(P[j][1] - P[i][1], P[j][0] - P[i][0])
            if math.hypot(P[j][0] - P[j - 5][0], P[j][1] - P[j - 5][1]) < 0.8 or d < 0.5 or abs(_wrap(last - all_)) > 0.35 or math.hypot(P[j][0] - P[j - 1][0], P[j][1] - P[j - 1][1]) > 3:
                break
            h = all_; j += 1
        if h is not None and math.hypot(P[j - 1][0] - P[i][0], P[j - 1][1] - P[i][1]) >= 6:
            parts.append((i, j - 1, math.cos(h), math.sin(h))); i = j
        else:
            i += 1
    for k, (a, b, dx, dz) in enumerate(parts):
        before = parts[k - 1][1] + 1 if k else 0
        for i in range(max(before, a - 60), b + 1):
            yaw = math.radians(rows[i]["rotation"]["yaw"]); me = (*P[i], math.sin(yaw), math.cos(yaw)); x, z = P[a]
            if i < a:
                far = math.hypot(x - me[0], z - me[1]); at, after, off, work = (x, z), (x, z), 0, 0
            else:
                along = (me[0] - x) * dx + (me[1] - z) * dz; long = math.hypot(P[b][0] - x, P[b][1] - z)
                at, end = (x + dx * (along + 6), z + dz * (along + 6)), min(long, along + 9)
                after, off, work, far = (x + dx * end, z + dz * end), (me[0] - x) * -dz + (me[1] - z) * dx, 1, 0
            seen, err = _seen(me, at, after, (dx, dz), off, work, far)
            if work and abs(err) > 0.9:
                continue
            d = max(1.5, math.hypot(at[0] - me[0], at[1] - me[1])); turning = abs(err) > 1.2
            out[i] = seen + [-0.75 if turning else 1, 0, 1 if abs(err) < 0.25 else -1 if abs(err) > 0.6 else 0, max(-1, min(1, err * 1.5 if turning else 2 * 5.5 * math.sin(err) / d / 1.8)), 1 if work else -1]
    return out


def looking_back(file, game, had, raw):
    """The plan's senses for a recording that was made before the player had that plan. None where the owner did something else."""
    import numpy as np
    try:
        rows = [json.loads(line) for line in file.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        return None
    n = min(len(rows), len(raw))
    x = np.array([r["position"]["x"] for r in rows[:n]])
    if n < 100 or np.corrcoef(x, raw[:n, had["x"]])[0, 1] < 0.999:
        return None  # the two files are not about the same moments
    keys = [{k: raw[i, had[k]] > 0.5 for k in ("key_s", "key_a", "key_d")} for i in range(n)]
    return (_circling if game == "leaf-blower" else _mowing)(rows[:n], keys) + [None] * (len(raw) - n)


def load(folder, game, senses, actions):
    """(what was sensed, what to want, which of the actions that covers), or None. Senses that a recording does not have are 0."""
    import numpy as np
    X, Y, which = [], [], None
    plan = next((s[:-6] for s in senses if s in ("row_ahead", "ring_ahead")), None)
    for name, _ in recordings(folder, game):
        file = Path(folder) / f"{name}.json"
        about = json.loads(file.read_text(encoding="utf-8"))
        had, wide = {s: i for i, s in enumerate(about["senses"])}, len(about["senses"]) + len(about["hands"])
        raw = np.fromfile(file.with_suffix(".bin"), np.float32)
        raw = raw[:len(raw) // wide * wide].reshape(-1, wide)
        if len(raw) < 20 or not np.isfinite(raw).all():
            continue
        x = np.zeros((len(raw), len(senses)), np.float32)
        for i, s in enumerate(senses):
            if s in had:
                x[:, i] = raw[:, had[s]]
        w = wants(raw[:, len(had):], about["hands"], actions)
        which = [i for i, a in enumerate(actions) if a in w]
        y = np.stack([w[actions[i]] for i in which], 1).astype(np.float32)
        if plan and f"{plan}_ahead" not in had:
            back = looking_back(file, game, had, raw)
            if back is None:
                continue
            at = [senses.index(k) for k in [f"{plan}_{k}" for k in LINE] + [f"drive_{a}" for a in ("walk", "side", "run", "turn", "blow")]]
            use = np.array([b is not None for b in back])
            x[np.ix_(use, at)] = np.array([b for b in back if b is not None], np.float32)
            x, y = x[use], y[use]
        if len(x):
            X.append(x)
            Y.append(y)
    return (np.concatenate(X), np.concatenate(Y), which) if X else None
