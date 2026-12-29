# /// script
# requires-python = ">=3.11"
# dependencies = ["pytest", "numpy>=2"]
# ///
import json
from pathlib import Path
import sys
import wave
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workers.live_ingest import ingest_session
from workers.picker import Picker, FEATURES
from workers.corpus import build as build_corpus
from workers.demos import own as load_own_demos


def _write_test_wav(path: Path, seconds: float = 1.0, rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
    pcm = (np.sin(2 * np.pi * 220 * t) * 0.2 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def test_live_ingest_attribution_picker_rewards_and_corpus(tmp_path: Path):
    data = tmp_path / "data"
    (data / "lines").mkdir(parents=True)
    (data / "sessions").mkdir(parents=True)

    sid = "live-20261229-120000"
    c1 = "clip-001"
    c2 = "clip-002"
    _write_test_wav(data / "lines" / f"{c1}.wav")
    _write_test_wav(data / "lines" / f"{c2}.wav")

    for cid, ts in ((c1, [5000, 7500]), (c2, [45000, 47000])):
        (data / "lines" / f"{cid}.json").write_text(
            json.dumps({
                "id": cid,
                "kind": "line",
                "file": f"{cid}.wav",
                "added": 0,
                "status": "kept",
                "sha256": "abc",
                "groups": ["voice-chill"],
                "line": {"seconds": 1.0, "sample_rate": 24000, "text": "", "text_checked": False, "needs_review": True, "live_session": True, "clip_offset_ms": ts, "warnings": []},
            }),
            encoding="utf-8",
        )

    utts = [
        {
            "clip_id": c1, "wav_file": f"lines/{c1}.wav", "t_start_ms": 5000, "t_end_ms": 7500, "duration_s": 2.5, "sample_rate": 24000, "warnings": [],
            "candidate_chats": [
                {"t_rel_ms": 3000, "what": "chat", "user": "alex", "text": "watch out for the stone wall ahead!"},
                {"t_rel_ms": 4000, "what": "chat", "user": "spammer", "text": "first"},
            ],
            "candidate_moments": [],
        },
        {
            "clip_id": c2, "wav_file": f"lines/{c2}.wav", "t_start_ms": 45000, "t_end_ms": 47000, "duration_s": 2.0, "sample_rate": 24000, "warnings": [],
            "candidate_chats": [],
            "candidate_moments": [{"t_rel_ms": 44000, "what": "gift", "user": "gifter99", "gift": "Leaf Truck", "coins": 5, "event": "Leaf Truck"}],
        },
    ]
    (data / "sessions" / f"{sid}.utterances.jsonl").write_text("\n".join(json.dumps(u) for u in utts) + "\n", encoding="utf-8")

    # Engagement arrives lag=10..30s after c1 at t=5s
    evts = [
        {"timestamp_ms": 1, "t_rel_ms": 3000, "what": "chat", "user": "alex", "text": "watch out for the stone wall ahead!"},
        {"timestamp_ms": 2, "t_rel_ms": 4000, "what": "chat", "user": "spammer", "text": "first"},
        {"timestamp_ms": 3, "t_rel_ms": 18000, "what": "chat", "user": "viewerA", "text": "haha nice dodge!"},
        {"timestamp_ms": 4, "t_rel_ms": 22000, "what": "gift", "user": "viewerB", "gift": "Rose", "coins": 10},
        {"timestamp_ms": 5, "t_rel_ms": 44000, "what": "gift", "user": "gifter99", "gift": "Leaf Truck", "coins": 5},
    ]
    (data / "sessions" / f"{sid}.events.jsonl").write_text("\n".join(json.dumps(e) for e in evts) + "\n", encoding="utf-8")

    from workers.live_ingest import SimpleEmbedder
    embed = SimpleEmbedder()
    transcripts = {
        c1: "Yo alex yeah I saw the stone wall right there, good callout",
        c2: "Thank you so much gifter99 for the Leaf Truck!",
    }
    res = ingest_session(data, sid, transcribe_fn=lambda p: transcripts[p.stem], embed=embed)
    assert res["attributed"] == 2
    assert res["picks"] == 1
    assert res["comment_pairs"] == 1
    assert res["gift_pairs"] == 1

    item1 = json.loads((data / "lines" / f"{c1}.json").read_text(encoding="utf-8"))
    assert "reaction-game-suggestions" in item1["groups"]
    assert item1["line"]["chat_user"] == "alex"
    assert any("spammer" in p for p in item1["line"]["passed_over"])

    item2 = json.loads((data / "lines" / f"{c2}.json").read_text(encoding="utf-8"))
    assert "reaction-gifts-and-follows" in item2["groups"]
    assert item2["line"]["chat_user"] == "gifter99"

    # Explicit comment->response and gift->response datasets + demos.own() training integration
    cpairs = [json.loads(l) for l in (data / "live_comment_pairs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(cpairs) == 1
    assert cpairs[0]["comment_text"] == "watch out for the stone wall ahead!"
    assert "stone wall" in cpairs[0]["response_text"]

    gpairs = [json.loads(l) for l in (data / "live_gift_pairs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(gpairs) == 1
    assert gpairs[0]["gift_name"] == "Leaf Truck"
    assert gpairs[0]["coins"] == 5
    assert "Thank you" in gpairs[0]["response_text"]

    own_examples = load_own_demos(data)
    assert any(e["kind"] == "chat" and e["user"] == "alex" and "stone wall" in e["said"] for e in own_examples)
    assert any(e["kind"] == "gift" and e["user"] == "gifter99" and "Thank you" in e["said"] for e in own_examples)

    # Picker automatically reads live_picks.jsonl alongside picked.jsonl
    picks = [json.loads(l) for l in (data / "live_picks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(picks) == 1
    assert len(picks[0]["x"]) == len(FEATURES) + 2

    from workers.live_ingest import SimpleEmbedder
    p = Picker(SimpleEmbedder(), log=data / "picked.jsonl")
    assert len(p.y) == 1

    rows = build_corpus(data)
    assert len(rows) == 2
