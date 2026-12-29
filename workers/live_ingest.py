# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["faster-whisper==1.2.1", "av<18", "numpy>=2", "onnxruntime>=1.20", "tokenizers<0.22"]
# ///
"""Post-stream attribution and training-prep worker for live stream sessions.

Transcribes new live utterance WAVs, correlates each spoken clip with TikTok chat/gifts
and game Moments, writes reaction/mood/chat_user/chat_message/passed_over metadata,
computes real-stream bandit rewards in `data/live_picks.jsonl`, refreshes `corpus.json`,
and exports tabular Parquet/CSV game data if present.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys
import wave
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import corpus  # noqa: E402
from picker import Event as PickerEvent, FEATURES, MiniLM, Settings, WORD, describe, reward as pick_reward  # noqa: E402
from spoken import spoken  # noqa: E402

LAUGH_RE = re.compile(r"\b(?:haha+|lmao+|lmfao+|lol+|hehe+|dead|crying)\b", re.I)
ANNOYED_RE = re.compile(r"\b(?:bro|wtf|annoying|rigged|lag|broken|why did|stop|trash|hate)\b", re.I)
SHOCK_RE = re.compile(r"\b(?:what|no way|wait what|holy|oh my god|omg|actually|crazy)\b", re.I)
HYPE_RE = re.compile(r"\b(?:let's go|lets go|huge|insane|easy|clutch|record|win|massive|boom)\b", re.I)
SARCASTIC_RE = re.compile(r"\b(?:sure|definitely|totally|genius|obviously|of course)\b", re.I)

TROLL_RE = re.compile(r"\b(?:trash|bad|bot|mid|boring|cringe|ratio|l streamer|uninstall|quit|suck)\b", re.I)
POLITICS_RE = re.compile(r"\b(?:president|election|trump|biden|vote|politics|democrat|republican|government|war)\b", re.I)
SUGGEST_RE = re.compile(
    r"\b(?:try|go to|use|turn|cut|blow|watch out|avoid|dodge|careful|look out|"
    r"wall|obstacle|tree|shredder|pond|bunker|sideline|fountain|corner|next|should|do )\b",
    re.I,
)
OPINION_RE = re.compile(r"\b(?:think|opinion|prefer|favorite|best|worst|better than|better or)\b|\?", re.I)

BAD_MOMENT_RE = re.compile(r"\b(?:crash|over|lost|jam|stall|reverse|jail|rain|fog|slow|flip|spin)\b", re.I)
GOOD_MOMENT_RE = re.compile(r"\b(?:won|record|level|streak|clear|fast|wide|triple|vacuum|magnet)\b", re.I)


class SimpleEmbedder:
    """Fallback hash-bag unit embedder when ONNX MiniLM is unavailable (e.g., offline unit tests)."""

    def __init__(self, dim: int = 128):
        self.dim = dim

    def __call__(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), np.float32)
        out = np.zeros((len(texts), self.dim), np.float32)
        for i, text in enumerate(texts):
            for tok in WORD.findall(text.lower()):
                idx = hash(tok) % self.dim
                out[i, idx] += 1.0
            norm = float(np.linalg.norm(out[i]))
            if norm > 1e-8:
                out[i] /= norm
        return out


def load_embedder(model_dir: Path | None = None):
    folder = model_dir or (ROOT / "models/all-MiniLM-L6-v2")
    if (folder / "model.onnx").exists() and (folder / "tokenizer.json").exists():
        try:
            return MiniLM(folder)
        except Exception:
            pass
    return SimpleEmbedder()


def load_transcriber():
    from faster_whisper import WhisperModel

    model = WhisperModel("large-v3-turbo", device="auto", compute_type="auto")

    def _transcribe(wav_path: Path) -> str:
        segments, _ = model.transcribe(str(wav_path), language="en", vad_filter=False)
        return " ".join(seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()).strip()

    return _transcribe


def _wav_rms(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as w:
            sw = w.getsampwidth()
            frames = w.readframes(min(w.getnframes(), w.getframerate() * 30))
            if not frames:
                return 0.0
            if sw == 2:
                arr = np.frombuffer(frames, np.int16).astype(np.float32) / 32768.0
            elif sw == 3:
                raw = np.frombuffer(frames, np.uint8).reshape(-1, 3)
                vals = (raw[:, 0].astype(np.int32) | (raw[:, 1].astype(np.int32) << 8) | (raw[:, 2].astype(np.int32) << 16))
                vals = np.where(vals >= 0x800000, vals - 0x1000000, vals)
                arr = vals.astype(np.float32) / 8388608.0
            else:
                return 0.05
            return float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
    except OSError:
        return 0.05


def predict_mood(text: str, reaction_group: str, wav_rms: float) -> str:
    low = text.lower()
    if LAUGH_RE.search(low):
        return "laughing"
    if reaction_group == "reaction-bad-game-moments" or ANNOYED_RE.search(low):
        return "annoyed" if "annoy" in low or "rigged" in low or "bro" in low else "shocked"
    if SHOCK_RE.search(low):
        return "shocked"
    if reaction_group == "reaction-good-game-moments" or HYPE_RE.search(low) or text.count("!") >= 2 or wav_rms > 0.14:
        return "hype"
    if SARCASTIC_RE.search(low):
        return "sarcastic"
    if "?" in text and len(text.split()) >= 7:
        return "serious"
    return "chill"


def classify_chat_reaction(chat_text: str) -> tuple[str, str]:
    """Return (reaction_group_id, picker_kind)."""
    if POLITICS_RE.search(chat_text):
        return "reaction-dodging-politics", "politics"
    if TROLL_RE.search(chat_text):
        return "reaction-trolls", "troll"
    if SUGGEST_RE.search(chat_text):
        return "reaction-game-suggestions", "suggestion"
    if OPINION_RE.search(chat_text):
        return "reaction-opinions", "chat"
    return "reaction-normal-chat", "chat"


def attribute_utterance(
    text: str,
    t_start_ms: int,
    candidate_chats: list[dict],
    candidate_moments: list[dict],
    embed,
    wav_rms: float,
) -> dict:
    """Attribute a spoken utterance to the most likely chat, gift/follow, game moment, or spontaneous teasing."""
    gifts = [m for m in candidate_moments if m.get("what") in ("gift", "follow")]
    moments = [m for m in candidate_moments if m.get("what") not in ("gift", "follow", "join")]

    # Score candidate chat comments
    best_chat = None
    best_chat_score = -1.0
    if candidate_chats:
        texts = [text] + [c.get("text", "") for c in candidate_chats]
        vecs = embed(texts)
        v_text = vecs[0]
        low_spoken = text.lower()
        for idx, chat in enumerate(candidate_chats):
            sim = float(vecs[idx + 1] @ v_text)
            user = str(chat.get("user", "")).strip()
            user_bonus = 0.35 if user and user.lower() in low_spoken else 0.0
            dt_s = max(0.0, (t_start_ms - int(chat.get("t_rel_ms", t_start_ms))) / 1000.0)
            recency_bonus = max(0.0, 0.25 * (1.0 - dt_s / 25.0))
            total = sim + user_bonus + recency_bonus
            if total > best_chat_score:
                best_chat_score = total
                best_chat = chat

    low = text.lower()
    # Check gift / follow trigger across full 25s window
    if gifts:
        best_gift = max(
            gifts,
            key=lambda g: (
                (1.0 if str(g.get("user", "")).lower() in low else 0.0)
                + (0.5 if str(g.get("gift", "") or g.get("event", "")).lower() in low else 0.0)
                + max(0.0, 1.0 - max(0.0, (t_start_ms - int(g.get("t_rel_ms", t_start_ms))) / 25000.0))
            ),
        )
        g_user = str(best_gift.get("user", "")).lower()
        g_name = str(best_gift.get("gift", "") or best_gift.get("event", "")).lower()
        gift_clue = (
            ("thank" in low or "appreciate" in low or "shoutout" in low or "follow" in low or "w gift" in low)
            or (g_user and g_user in low)
            or (g_name and any(w in low for w in g_name.split() if len(w) > 2))
        )
        if gift_clue or (not candidate_chats and best_chat_score < 0.45):
            reaction = "reaction-gifts-and-follows"
            what_sent = str(best_gift.get("gift") or best_gift.get("event") or "follow")
            coins = int(best_gift.get("coins") or 0)
            return {
                "reaction": reaction,
                "mood": predict_mood(text, reaction, wav_rms),
                "chat_user": str(best_gift.get("user", "")),
                "chat_message": f"sent {what_sent} ({coins} coins)" if coins else f"sent {what_sent}",
                "passed_over": [f"{c.get('user', '')}: {c.get('text', '')}".strip() for c in candidate_chats if c.get("text")],
                "answered_chat": None,
                "answered_gift": best_gift,
            }

    # Check if a candidate chat was clearly answered
    if best_chat is not None and (best_chat_score >= 0.38 or (len(candidate_chats) == 1 and not moments)):
        c_text = str(best_chat.get("text", ""))
        reaction, _kind = classify_chat_reaction(c_text)
        passed = [
            f"{c.get('user', '')}: {c.get('text', '')}".strip()
            for c in candidate_chats
            if c is not best_chat and c.get("text")
        ]
        return {
            "reaction": reaction,
            "mood": predict_mood(text, reaction, wav_rms),
            "chat_user": str(best_chat.get("user", "")),
            "chat_message": c_text,
            "passed_over": passed,
            "answered_chat": best_chat,
            "answered_gift": None,
        }

    # Check game moments
    if moments:
        latest_m = max(moments, key=lambda m: int(m.get("t_rel_ms", 0)))
        ev_desc = json.dumps(latest_m.get("raw", latest_m), ensure_ascii=False)
        reaction = "reaction-bad-game-moments" if BAD_MOMENT_RE.search(ev_desc) else "reaction-good-game-moments" if GOOD_MOMENT_RE.search(ev_desc) else "reaction-bad-game-moments"
        return {
            "reaction": reaction,
            "mood": predict_mood(text, reaction, wav_rms),
            "chat_user": str(latest_m.get("user", "game")),
            "chat_message": str(latest_m.get("event") or latest_m.get("what") or "moment"),
            "passed_over": [f"{c.get('user', '')}: {c.get('text', '')}".strip() for c in candidate_chats if c.get("text")],
            "answered_chat": None,
            "answered_gift": None,
        }

    reaction = "reaction-teasing-chat"
    return {
        "reaction": reaction,
        "mood": predict_mood(text, reaction, wav_rms),
        "chat_user": "",
        "chat_message": "",
        "passed_over": [f"{c.get('user', '')}: {c.get('text', '')}".strip() for c in candidate_chats if c.get("text")],
        "answered_chat": None,
        "answered_gift": None,
    }


def _load_events_as_picker(events_path: Path, embed) -> list[PickerEvent]:
    if not events_path.exists():
        return []
    raw_rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    texts = [str(r.get("text", "")) for r in raw_rows]
    vecs = embed(texts) if raw_rows else []
    seen_users: set[str] = set()
    out: list[PickerEvent] = []
    for idx, (r, vec) in enumerate(zip(raw_rows, vecs)):
        user = str(r.get("user", ""))
        is_new = user not in seen_users
        if user:
            seen_users.add(user)
        what = r.get("what", "event")
        text = str(r.get("text", ""))
        if what == "chat":
            _, p_kind = classify_chat_reaction(text)
        elif what == "gift":
            p_kind = "gift"
        elif what == "follow":
            p_kind = "follow"
        else:
            p_kind = "event"
        out.append(
            PickerEvent(
                id=f"{r.get('t_rel_ms', 0)}-{idx}",
                at=float(r.get("t_rel_ms", 0)) / 1000.0,
                user=user or f"anon-{idx}",
                text=text,
                kind=p_kind,
                coins=float(r.get("coins", 0)),
                new=is_new,
                vec=vec,
            )
        )
    return out


def ingest_session(
    data_dir: Path,
    session_id: str,
    *,
    transcribe_fn=None,
    embed=None,
) -> dict:
    """Ingest one session: transcribe WAVs, attribute items, write live_picks.jsonl."""
    sessions_dir = data_dir / "sessions"
    utt_path = sessions_dir / f"{session_id}.utterances.jsonl"
    events_path = sessions_dir / f"{session_id}.events.jsonl"
    if not utt_path.exists():
        return {"session": session_id, "transcribed": 0, "attributed": 0, "discarded": 0, "picks": 0}

    embed = embed or load_embedder()
    transcribe = transcribe_fn or load_transcriber()
    lines_dir = data_dir / "lines"
    picks_path = data_dir / "live_picks.jsonl"
    comment_pairs_path = data_dir / "live_comment_pairs.jsonl"
    gift_pairs_path = data_dir / "live_gift_pairs.jsonl"

    def _seen_ids(path: Path) -> set[str]:
        found: set[str] = set()
        if path.exists():
            for raw in path.read_text(encoding="utf-8").splitlines():
                if raw.strip():
                    try:
                        cid = json.loads(raw).get("clip_id")
                        if cid:
                            found.add(cid)
                    except ValueError:
                        pass
        return found

    existing_pick_clips = _seen_ids(picks_path)
    existing_comment_clips = _seen_ids(comment_pairs_path)
    existing_gift_clips = _seen_ids(gift_pairs_path)

    utterances = [json.loads(line) for line in utt_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    session_events = _load_events_as_picker(events_path, embed)
    pick_candidates: list[dict] = []
    comment_pair_rows: list[str] = []
    gift_pair_rows: list[str] = []

    transcribed = 0
    attributed = 0
    discarded = 0

    for u in utterances:
        clip_id = u["clip_id"]
        item_path = lines_dir / f"{clip_id}.json"
        wav_path = data_dir / u["wav_file"]
        if not item_path.exists() or not wav_path.exists():
            continue
        item = json.loads(item_path.read_text(encoding="utf-8"))
        line = item.get("line") or {}
        if item.get("status") == "discarded" or line.get("text_checked"):
            continue

        raw_text = str(line.get("text") or "").strip()
        if not raw_text:
            raw_text = transcribe(wav_path)
            transcribed += 1
        clean_text = spoken(raw_text).strip()
        if len(clean_text) < 2:
            item["status"] = "discarded"
            line["needs_review"] = False
            item["line"] = line
            item_path.write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
            discarded += 1
            continue

        rms = _wav_rms(wav_path)
        chats = u.get("candidate_chats") or []
        moments = u.get("candidate_moments") or []
        attr = attribute_utterance(clean_text, int(u.get("t_start_ms", 0)), chats, moments, embed, rms)

        line["text"] = clean_text
        line["text_checked"] = False
        line["needs_review"] = True
        line["live_session"] = True
        line["chat_user"] = attr["chat_user"]
        line["chat_message"] = attr["chat_message"]
        line["passed_over"] = attr["passed_over"]
        item["groups"] = [f"voice-{attr['mood']}", attr["reaction"]]
        item["line"] = line
        item_path.write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        attributed += 1

        if attr.get("answered_chat") and clip_id not in existing_comment_clips:
            existing_comment_clips.add(clip_id)
            comment_pair_rows.append(
                json.dumps(
                    {
                        "session_id": session_id,
                        "clip_id": clip_id,
                        "clip_wav": u["wav_file"],
                        "t_start_ms": int(u.get("t_start_ms", 0)),
                        "t_end_ms": int(u.get("t_end_ms", 0)),
                        "comment_user": attr["chat_user"],
                        "comment_text": attr["chat_message"],
                        "passed_over": attr["passed_over"],
                        "response_text": clean_text,
                        "mood": attr["mood"],
                        "reaction": attr["reaction"],
                    },
                    ensure_ascii=False,
                )
            )
        if attr.get("answered_gift") and clip_id not in existing_gift_clips:
            existing_gift_clips.add(clip_id)
            ag = attr["answered_gift"]
            gift_pair_rows.append(
                json.dumps(
                    {
                        "session_id": session_id,
                        "clip_id": clip_id,
                        "clip_wav": u["wav_file"],
                        "t_start_ms": int(u.get("t_start_ms", 0)),
                        "t_end_ms": int(u.get("t_end_ms", 0)),
                        "gift_user": attr["chat_user"],
                        "gift_name": str(ag.get("gift") or ag.get("event") or "follow"),
                        "game_event": str(ag.get("event") or ag.get("gift") or ""),
                        "coins": int(ag.get("coins") or 0),
                        "response_text": clean_text,
                        "mood": attr["mood"],
                        "reaction": attr["reaction"],
                    },
                    ensure_ascii=False,
                )
            )

        if attr["answered_chat"] and clip_id not in existing_pick_clips and chats:
            batch_evs = []
            c_texts = [str(c.get("text", "")) for c in chats]
            c_vecs = embed(c_texts)
            ans_at = float(u.get("t_start_ms", 0)) / 1000.0
            chosen_idx = None
            for idx, (c, vec) in enumerate(zip(chats, c_vecs)):
                _, pkind = classify_chat_reaction(str(c.get("text", "")))
                batch_evs.append(
                    PickerEvent(
                        id=f"c-{clip_id}-{idx}",
                        at=float(c.get("t_rel_ms", 0)) / 1000.0,
                        user=str(c.get("user", "viewer")),
                        text=str(c.get("text", "")),
                        kind=pkind,
                        vec=vec,
                    )
                )
                if c is attr["answered_chat"]:
                    chosen_idx = idx
            if chosen_idx is not None:
                topic = embed([clean_text])[0]
                X_mat = describe(batch_evs, topic)
                pick_candidates.append(
                    {
                        "clip_id": clip_id,
                        "session": session_id,
                        "at": ans_at,
                        "kind": batch_evs[chosen_idx].kind,
                        "x": [round(float(v), 5) for v in X_mat[chosen_idx]],
                    }
                )

    picks_written = 0
    if pick_candidates:
        pick_candidates.sort(key=lambda p: p["at"])
        settings = Settings()
        rows_to_write = []
        for idx, cand in enumerate(pick_candidates):
            following = pick_candidates[idx + 1]["at"] if idx + 1 < len(pick_candidates) else None
            r = pick_reward(cand["at"], following, session_events, settings)
            if r is None:
                r = 0.0
            if len(cand["x"]) == len(FEATURES) + 2:
                rows_to_write.append(
                    json.dumps(
                        {
                            "clip_id": cand["clip_id"],
                            "session": cand["session"],
                            "at": round(cand["at"], 2),
                            "kind": cand["kind"],
                            "x": cand["x"],
                            "chance": 1.0,
                            "reward": round(float(r), 5),
                            "lag": settings.lag,
                        }
                    )
                )
        if rows_to_write:
            with picks_path.open("a", encoding="utf-8") as fh:
                fh.write("\n".join(rows_to_write) + "\n")
            picks_written = len(rows_to_write)

    if comment_pair_rows:
        with comment_pairs_path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(comment_pair_rows) + "\n")
    if gift_pair_rows:
        with gift_pairs_path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(gift_pair_rows) + "\n")

    return {
        "session": session_id,
        "transcribed": transcribed,
        "attributed": attributed,
        "discarded": discarded,
        "picks": picks_written,
        "comment_pairs": len(comment_pair_rows),
        "gift_pairs": len(gift_pair_rows),
    }


def _write_status(status_path: Path | None, payload: dict) -> None:
    if status_path:
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest live session voice clips and events.")
    parser.add_argument("data_dir", help="Path to data directory")
    parser.add_argument("--session", default="all", help="Session ID or 'all'")
    parser.add_argument("--status", default=None, help="Optional status JSON path")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    status_path = Path(args.status) if args.status else None
    sessions_dir = data_dir / "sessions"

    if args.session == "all":
        session_ids = sorted(p.name[: -len(".utterances.jsonl")] for p in sessions_dir.glob("*.utterances.jsonl"))
    else:
        session_ids = [args.session]

    _write_status(status_path, {"state": "running", "message": "Preparing transcription & attribution...", "transcribed": 0, "attributed": 0, "discarded": 0, "picks": 0, "comment_pairs": 0, "gift_pairs": 0, "tabular_rows": 0})

    totals = Counter()
    embed = load_embedder()
    transcriber = load_transcriber() if session_ids else None
    for sid in session_ids:
        _write_status(status_path, {"state": "running", "message": f"Processing {sid}...", **{k: int(totals[k]) for k in ("transcribed", "attributed", "discarded", "picks", "comment_pairs", "gift_pairs")}, "tabular_rows": 0})
        res = ingest_session(data_dir, sid, transcribe_fn=transcriber, embed=embed)
        for k in ("transcribed", "attributed", "discarded", "picks", "comment_pairs", "gift_pairs"):
            totals[k] += res[k]

    corpus.main(data_dir)

    tabular_rows = 0
    try:
        import game_export

        exp = game_export.export_all(data_dir / "games/mine", data_dir / "games/tabular")
        tabular_rows = sum(int(e.get("rows", 0)) for e in exp)
    except Exception:
        pass

    final = {
        "state": "done",
        "message": (
            f"Ingested {totals['attributed']} clips ({totals['comment_pairs']} comments, "
            f"{totals['gift_pairs']} gifts, {totals['picks']} picker rows, {tabular_rows} tabular steps)"
        ),
        "transcribed": int(totals["transcribed"]),
        "attributed": int(totals["attributed"]),
        "discarded": int(totals["discarded"]),
        "picks": int(totals["picks"]),
        "comment_pairs": int(totals["comment_pairs"]),
        "gift_pairs": int(totals["gift_pairs"]),
        "tabular_rows": int(tabular_rows),
    }
    _write_status(status_path, final)
    print(json.dumps(final), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
