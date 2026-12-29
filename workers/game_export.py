# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2", "pyarrow>=18"]
# ///
"""Export live gameplay recordings (`*.tabular.jsonl` + `.json`) into typed Parquet and CSV RL tables."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


def _load_meta(stem_path: Path) -> dict:
    json_path = stem_path.with_suffix(".json")
    if json_path.exists():
        return json.loads(json_path.read_text(encoding="utf-8"))
    return {}


def _read_tabular_rows(src: Path, meta: dict) -> list[dict]:
    sense_names: list[str] = list(meta.get("senses") or [])
    rows: list[dict] = []
    for raw_line in src.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        rec = json.loads(line)
        vec = rec.pop("sense_vec", None)
        if vec is not None:
            for idx, val in enumerate(vec):
                col = f"sense_{sense_names[idx]}" if idx < len(sense_names) else f"sense_{idx}"
                rec[col] = float(val)
        rows.append(rec)
    return rows


def _rows_from_legacy(jsonl_path: Path, meta: dict) -> list[dict]:
    """Build flat tabular rows when only legacy .jsonl + .bin exist."""
    sense_names: list[str] = list(meta.get("senses") or [])
    hand_names: list[str] = list(meta.get("hands") or ["walk", "side", "run", "turn", "blow"])
    wide = len(sense_names) + len(hand_names)
    bin_path = jsonl_path.with_suffix(".bin")
    raw = np.empty((0, wide), np.float32)
    if wide > 0 and bin_path.exists():
        flat = np.fromfile(bin_path, np.float32)
        n_bin = len(flat) // wide
        raw = flat[: n_bin * wide].reshape(n_bin, wide)

    session_id = meta.get("session_id") or jsonl_path.stem
    game = meta.get("game") or jsonl_path.stem.split("-")[0]
    rows: list[dict] = []
    for idx, line in enumerate(jsonl_path.read_text(encoding="utf-8").splitlines()):
        line = line.strip()
        if not line:
            continue
        f = json.loads(line)
        pos = f.get("position") or {}
        rot = f.get("rotation") or {}
        spd = f.get("speed") or {}
        hand = f.get("hand") or {}
        mac = f.get("machine") or {}
        dng = f.get("danger") or {}
        lvl = f.get("levels") or {}
        mf = f.get("map_features") or {}
        keys = set(hand.get("keys") or [])
        acts = f.get("hands") or {}
        gifts = f.get("gifts") or []

        row = {
            "session_id": session_id,
            "episode_id": 1,
            "step_idx": int(f.get("moment", idx)),
            "timestamp_ms": 0,
            "game": f.get("game", game),
            "map": f.get("map", "garden" if game == "leaf-blower" else "stadium"),
            "level": int(lvl.get("level", 1)),
            "streak": int(lvl.get("streak", 0)),
            "is_live_stream": False,
            "pos_x": float(pos.get("x", 0.0)),
            "pos_y": float(pos.get("y", 0.0)),
            "pos_z": float(pos.get("z", 0.0)),
            "yaw_deg": float(rot.get("yaw", 0.0)),
            "speed_total": float(spd.get("metres_a_second", 0.0)),
            "turn_rate": float(rot.get("turning", 0.0)),
            "sprinting": "ShiftLeft" in keys,
            "carrying_shredder": bool(mac.get("carrying_shredder", False)),
            "riding_mower": bool(mac.get("riding", False)),
            "in_jail": bool(dng.get("in_jail", False)),
            "dist_wall_m": float(mf.get("dist_wall_m", 99.0)),
            "wall_label": str(mf.get("wall_label", "none")),
            "wall_ahead": float(mf.get("wall_ahead", 0.0)),
            "wall_right": float(mf.get("wall_right", 0.0)),
            "dist_obstacle_m": float(mf.get("dist_obstacle_m", 99.0)),
            "obstacle_label": str(mf.get("obstacle_label", "none")),
            "obstacle_ahead": float(mf.get("obstacle_ahead", 0.0)),
            "obstacle_right": float(mf.get("obstacle_right", 0.0)),
            "dist_dip_m": float(mf.get("dist_dip_m", 99.0)),
            "dip_label": str(mf.get("dip_label", "none")),
            "dip_ahead": float(mf.get("dip_ahead", 0.0)),
            "dip_right": float(mf.get("dip_right", 0.0)),
            "dip_depth_here": float(mf.get("dip_depth_here", 0.0)),
            "dist_boundary_m": float(mf.get("dist_boundary_m", 99.0)),
            "boundary_label": str(mf.get("boundary_label", "none")),
            "dist_goal_m": float(mf.get("dist_goal_m", 99.0)),
            "goal_label": str(mf.get("goal_label", "none")),
            "act_walk": float(acts.get("walk", 0.0)),
            "act_side": float(acts.get("side", 0.0)),
            "act_run": float(acts.get("run", 0.0)),
            "act_turn": float(acts.get("turn", 0.0)),
            "act_blow": float(acts.get("blow", 0.0)),
            "key_w": "KeyW" in keys,
            "key_s": "KeyS" in keys,
            "key_a": "KeyA" in keys,
            "key_d": "KeyD" in keys,
            "key_run": "ShiftLeft" in keys,
            "key_fire": "Space" in keys,
            "reward_step": 0.0,
            "score_cum": 0.0,
            "done": False,
            "terminal_reason": "none",
            "gift_event": "|".join(str(g.get("event", "")) for g in gifts) if gifts else "none",
            "gift_count": len(gifts),
            "gift_coins": sum(int(g.get("coins", 0)) for g in gifts),
            "gift_by": str(gifts[0].get("by", "")) if gifts else "",
        }
        if idx < len(raw):
            for s_idx, s_name in enumerate(sense_names):
                row[f"sense_{s_name}"] = float(raw[idx, s_idx])
        rows.append(row)
    return rows


def _arrow_table(rows: list[dict]) -> pa.Table:
    if not rows:
        return pa.table({})
    keys: list[str] = []
    seen = set()
    for r in rows:
        for k in r:
            if k not in seen:
                seen.add(k)
                keys.append(k)
    cols = {}
    for k in keys:
        vals = [r.get(k) for r in rows]
        non_null = [v for v in vals if v is not None]
        if non_null and all(isinstance(v, bool) for v in non_null):
            cols[k] = pa.array([bool(v) if v is not None else False for v in vals], type=pa.bool_())
        elif non_null and all(isinstance(v, int) and not isinstance(v, bool) for v in non_null):
            cols[k] = pa.array([int(v) if v is not None else 0 for v in vals], type=pa.int64())
        elif non_null and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null):
            cols[k] = pa.array([float(v) if v is not None else 0.0 for v in vals], type=pa.float32())
        else:
            cols[k] = pa.array([str(v) if v is not None else "" for v in vals], type=pa.string())
    return pa.table(cols)


def export_recording(src: Path, out_root: Path, *, force: bool = False, meta_dir: Path | None = None) -> dict | None:
    """Export one `.tabular.jsonl` (or legacy `.jsonl`) source into Parquet + CSV under `out_root/<session_id>/`."""
    is_tabular = src.name.endswith(".tabular.jsonl")
    stem = src.name[: -len(".tabular.jsonl")] if is_tabular else src.stem
    if stem.startswith("dropper-"):
        return None
    meta = _load_meta((meta_dir or src.parent) / stem)
    rows = _read_tabular_rows(src, meta) if is_tabular else _rows_from_legacy(src, meta)
    if not rows:
        return None

    session_id = str(rows[0].get("session_id") or meta.get("session_id") or stem)
    game = str(rows[0].get("game") or meta.get("game") or stem.split("-")[0])
    out_dir = out_root / session_id
    out_dir.mkdir(parents=True, exist_ok=True)
    pq_path = out_dir / f"{stem}.parquet"
    csv_path = out_dir / f"{stem}.csv"

    if not force and pq_path.exists() and csv_path.exists() and pq_path.stat().st_mtime >= src.stat().st_mtime:
        return {"stem": stem, "session_id": session_id, "game": game, "rows": len(rows), "parquet": str(pq_path), "csv": str(csv_path), "skipped": True}

    table = _arrow_table(rows)
    pq.write_table(table, pq_path, compression="zstd")

    col_names = table.column_names
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=col_names, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in col_names})

    episodes = len({r.get("episode_id", 1) for r in rows})
    return {
        "stem": stem,
        "session_id": session_id,
        "game": game,
        "rows": len(rows),
        "episodes": episodes,
        "columns": len(col_names),
        "parquet": str(pq_path),
        "csv": str(csv_path),
        "skipped": False,
    }


def export_all(mine_dir: Path, out_root: Path, *, force: bool = False) -> list[dict]:
    if not mine_dir.exists():
        return []
    tab_raw_dir = mine_dir.with_name("tabular-raw")
    tabular_files = sorted(tab_raw_dir.glob("*.tabular.jsonl")) if tab_raw_dir.exists() else []
    tabular_files.extend(p for p in sorted(mine_dir.glob("*.tabular.jsonl")) if p not in tabular_files)
    tabular_stems = {p.name[: -len(".tabular.jsonl")] for p in tabular_files}
    results: list[dict] = []
    for p in tabular_files:
        res = export_recording(p, out_root, force=force, meta_dir=mine_dir)
        if res:
            results.append(res)
    for p in sorted(mine_dir.glob("*.jsonl")):
        if p.name.endswith(".tabular.jsonl") or p.stem in tabular_stems:
            continue
        res = export_recording(p, out_root, force=force, meta_dir=mine_dir)
        if res:
            results.append(res)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export tabular RL game trajectories to Parquet & CSV.")
    parser.add_argument("mine_dir", nargs="?", default="data/games/mine")
    parser.add_argument("out_root", nargs="?", default="data/games/tabular")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    summary = export_all(Path(args.mine_dir), Path(args.out_root), force=args.force)
    print(json.dumps({"exported": summary, "total_files": len(summary), "total_rows": sum(r["rows"] for r in summary)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
