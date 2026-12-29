# /// script
# requires-python = ">=3.11"
# dependencies = ["torch==2.10.*", "numpy", "pyarrow>=18"]
# ///
"""Button-triggered trainer that trains Strimmer & Leaf Blower using ALL collected human play + RL."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import game_export  # noqa: E402

GAMES = ("strimmer", "leaf-blower")


def write_status(path: Path | None, state: str, game: str, message: str, percent: float) -> None:
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"state": state, "game": game, "message": message, "percent": round(percent, 3)}, indent=2), encoding="utf-8")


def train_game(data_dir: Path, game: str, seconds: int, status_path: Path | None, base_pct: float, span_pct: float) -> dict:
    mine_dir = data_dir / "games/mine"
    players_dir = ROOT / "games/players"
    current_json = players_dir / f"{game}.json"
    current_pt = players_dir / f"{game}.pt"
    cand_json = players_dir / f"{game}-collected-candidate.json"
    cand_pt = players_dir / f"{game}-collected-candidate.pt"

    train_mine_dir = mine_dir
    recordings = sorted(mine_dir.glob(f"{game}-*.bin")) if mine_dir.exists() else []

    if game == "strimmer" and recordings:
        replayed = data_dir / "games/replayed_collect"
        write_status(status_path, "running", game, f"Replaying {len(recordings)} Strimmer recordings with labeled map senses...", base_pct + 0.1 * span_pct)
        subprocess.run(["node", str(ROOT / "games/replay.mjs"), str(mine_dir), str(replayed)], check=False)
        if any(replayed.glob(f"{game}-*.bin")):
            train_mine_dir = replayed

    minutes = max(0.5, seconds / 60.0)
    cmd = [
        "uv", "run", "--no-project", "--quiet", "--script", str(ROOT / "games/train.py"),
        game,
        "--minutes", f"{minutes:.2f}",
        "--out", str(cand_json),
    ]
    if current_pt.exists() and current_json.exists():
        cmd.extend(["--resume", str(current_json)])
    if recordings:
        cmd.extend(["--mine", str(train_mine_dir), "--like-me", "0.25"])

    write_status(status_path, "running", game, f"Training {game} from {len(recordings)} human recordings ({seconds}s RL + imitation)...", base_pct + 0.25 * span_pct)
    subprocess.run(cmd, check=True)

    # Judge candidate vs existing player if candidate produced a model
    promoted = False
    mean_old = None
    mean_new = None
    if cand_json.exists():
        write_status(status_path, "running", game, f"Judging new {game} player...", base_pct + 0.85 * span_pct)
        try:
            proc = subprocess.run(
                ["node", str(ROOT / "games/judge.mjs"), game, str(current_json), str(cand_json), "--tries", "12", "--seed", "7"],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            old_scores = res.get("old") or []
            new_scores = res.get("new") or []
            mean_old = sum(old_scores) / len(old_scores) if old_scores else None
            mean_new = sum(new_scores) / len(new_scores) if new_scores else None
            if mean_old is None or (mean_new is not None and mean_new >= mean_old - 0.01):
                shutil.copy2(cand_json, current_json)
                if cand_pt.exists():
                    shutil.copy2(cand_pt, current_pt)
                promoted = True
        except Exception:
            if not current_json.exists():
                shutil.copy2(cand_json, current_json)
                if cand_pt.exists():
                    shutil.copy2(cand_pt, current_pt)
                promoted = True

    return {
        "game": game,
        "recordings": len(recordings),
        "promoted": promoted,
        "mean_old": mean_old,
        "mean_new": mean_new,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train game AI using all collected human + tabular data.")
    parser.add_argument("data_dir")
    parser.add_argument("--game", choices=["strimmer", "leaf-blower", "all"], default="all")
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--status", default=None)
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    status_path = Path(args.status) if args.status else None
    targets = list(GAMES) if args.game == "all" else [args.game]

    write_status(status_path, "running", args.game, "Exporting tabular RL Parquet/CSV tables...", 0.02)
    exported = game_export.export_all(data_dir / "games/mine", data_dir / "games/tabular")

    results = []
    span = 0.9 / max(1, len(targets))
    for i, g in enumerate(targets):
        results.append(train_game(data_dir, g, args.seconds, status_path, 0.08 + i * span, span))

    summary_msg = "; ".join(
        f"{r['game']}: {'promoted' if r['promoted'] else 'kept current'} ({r['recordings']} rec)" for r in results
    )
    write_status(status_path, "done", args.game, f"Done ({sum(e['rows'] for e in exported)} tabular rows). {summary_msg}", 1.0)
    print(json.dumps({"results": results, "tabular_rows": sum(e["rows"] for e in exported)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
