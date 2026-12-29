# /// script
# requires-python = ">=3.11"
# dependencies = ["pytest", "numpy>=2", "pyarrow>=18"]
# ///
import json
from pathlib import Path
import sys
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workers.game_export import export_all


def test_export_tabular_parquet_and_csv(tmp_path: Path):
    mine_dir = tmp_path / "mine"
    tab_dir = tmp_path / "tabular"
    mine_dir.mkdir(parents=True)

    stem = "leaf-blower-20261229120000"
    (mine_dir / f"{stem}.json").write_text(
        json.dumps({"game": "leaf-blower", "senses": ["x", "z", "dist_wall"], "hands": ["walk", "side", "run", "turn", "blow"], "session_id": "sess-01"}),
        encoding="utf-8",
    )
    rows = [
        {
            "session_id": "sess-01",
            "episode_id": 1,
            "step_idx": i,
            "timestamp_ms": 1700000000000 + i * 100,
            "game": "leaf-blower",
            "map": "garden",
            "level": 1,
            "streak": 0,
            "is_live_stream": True,
            "dist_wall_m": 12.5 - i,
            "wall_label": "wall_nw",
            "dist_obstacle_m": 4.0,
            "obstacle_label": "fountain",
            "dist_dip_m": 20.0,
            "dip_label": "pond_dip",
            "reward_step": 0.5,
            "done": i == 2,
            "sense_vec": [1.0 + i, -2.0, 0.6],
        }
        for i in range(3)
    ]
    (mine_dir / f"{stem}.tabular.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    summary = export_all(mine_dir, tab_dir)
    assert len(summary) == 1
    assert summary[0]["rows"] == 3
    pq_file = Path(summary[0]["parquet"])
    csv_file = Path(summary[0]["csv"])
    assert pq_file.exists() and csv_file.exists()

    table = pq.read_table(pq_file)
    assert table.num_rows == 3
    assert "sense_dist_wall" in table.column_names
    assert table["wall_label"].to_pylist() == ["wall_nw", "wall_nw", "wall_nw"]
    assert table["obstacle_label"].to_pylist() == ["fountain", "fountain", "fountain"]
    assert table["dip_label"].to_pylist() == ["pond_dip", "pond_dip", "pond_dip"]
