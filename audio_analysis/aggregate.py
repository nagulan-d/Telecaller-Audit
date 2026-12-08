"""Stages 14-16: per-speaker aggregation, voice events (co-occurrence only), transcript links."""
from typing import Dict, List, Optional

import numpy as np

from .config import Config


def emotion_distribution(segs: List[Dict]) -> Dict:
    """Share of ANALYSED speech seconds per label (not segment count)."""
    pred = [s for s in segs if s["status"] in ("predicted", "low_confidence")]
    analysed = sum(s["speech_seconds"] for s in pred)
    total_speech = sum(s["speech_seconds"] for s in segs)
    def share(key):
        acc: Dict[str, float] = {}
        for s in pred:
            lab = s[key] if s["status"] == "predicted" else "uncertain"
            acc[lab] = acc.get(lab, 0.0) + s["speech_seconds"]
        return {k: round(100 * v / analysed, 1) for k, v in sorted(acc.items())} if analysed else {}
    return {"basis": "analysed_speech_seconds", "mapped_pct": share("mapped_label"), "raw_pct": share("raw_label"),
            "coverage": {"analysed_seconds": round(analysed, 2), "total_speech_seconds": round(total_speech, 2)}}


def link_transcript(seg: Dict, transcript_segments) -> Optional[str]:
    best, best_ov = None, 0.0
    for t in transcript_segments:
        if t.speaker_id not in (None, seg["speaker_id"]):
            continue
        ov = min(seg["end_time"], t.end) - max(seg["start_time"], t.start)
        if ov > best_ov:
            best, best_ov = t.segment_id, ov
    return best


def _robust_z(vals: np.ndarray, floor: float):
    med = np.median(vals)
    mad = max(1.4826 * np.median(np.abs(vals - med)), floor)
    return med, mad


def detect_events(emotion_segs: List[Dict], unit_feats: Dict[str, Dict], pause_events: List[Dict],
                  silences: List, transcript_segments, cfg: Config) -> List[Dict]:
    """Events describe WHAT changed and WHEN. They never say a statement caused it."""
    events: List[Dict] = []
    def ids(a, b):
        return [t.segment_id for t in transcript_segments if min(b, t.end) - max(a, t.start) > 0]

    by_spk: Dict[str, List[Dict]] = {}
    for s in emotion_segs:
        f = unit_feats.get(s["unit_id"])
        if f:
            by_spk.setdefault(s["speaker_id"], []).append({**s, **f})
    for spk, rows in by_spk.items():
        pit = [r for r in rows if "f0_median_st_vs_speaker" in r]
        ene = [r for r in rows if "energy_mean_db" in r]
        pit_base = _robust_z(np.array([r["f0_median_st_vs_speaker"] for r in pit]), 0.5) if len(pit) >= cfg.min_units_for_baseline else None
        ene_base = _robust_z(np.array([r["energy_mean_db"] for r in ene]), 1.0) if len(ene) >= cfg.min_units_for_baseline else None
        for r in rows:
            ch, hit = {}, False
            if pit_base and "f0_median_st_vs_speaker" in r:
                z = (r["f0_median_st_vs_speaker"] - pit_base[0]) / pit_base[1]
                ch["pitch_st_vs_speaker_baseline"] = round(r["f0_median_st_vs_speaker"] - pit_base[0], 2); ch["pitch_z"] = round(z, 2)
                hit |= abs(z) >= cfg.event_z
            if ene_base and "energy_mean_db" in r:
                z = (r["energy_mean_db"] - ene_base[0]) / ene_base[1]
                ch["energy_db_vs_speaker_baseline"] = round(r["energy_mean_db"] - ene_base[0], 2); ch["energy_z"] = round(z, 2)
                hit |= abs(z) >= cfg.event_z
            if hit:
                events.append({"type": "pitch_energy_shift", "speaker_id": spk, "start_time": r["start_time"],
                               "end_time": r["end_time"], "measured_change": ch,
                               "linked_transcript_segment_ids": ids(r["start_time"], r["end_time"]),
                               "context_note": "co-occurrence in time only; no causal claim"})
        prev = None
        for r in sorted(rows, key=lambda r: r["start_time"]):
            if r["status"] != "predicted":
                continue
            if prev and r["mapped_label"] == "negative_agitated" and prev["mapped_label"] != "negative_agitated":
                events.append({"type": "emotion_label_shift", "speaker_id": spk, "start_time": r["start_time"],
                               "end_time": r["end_time"],
                               "measured_change": {"from": prev["mapped_label"], "to": r["mapped_label"], "score": r["score"],
                                                   "score_is_calibrated": False},
                               "linked_transcript_segment_ids": ids(r["start_time"], r["end_time"]),
                               "context_note": "model output, uncalibrated; needs human review; no causal claim"})
            prev = r
    for p in pause_events:
        events.append({"type": "long_pause", "speaker_id": p["speaker_id"], "start_time": p["start_time"], "end_time": p["end_time"],
                       "measured_change": {"duration_s": p["duration"]}, "linked_transcript_segment_ids": ids(p["start_time"], p["end_time"]),
                       "context_note": "timing fact only; not evidence of hesitation"})
    for a, b in silences:
        events.append({"type": "long_silence", "speaker_id": None, "start_time": round(a, 3), "end_time": round(b, 3),
                       "measured_change": {"duration_s": round(b - a, 2)}, "linked_transcript_segment_ids": ids(a, b),
                       "context_note": "no speaker active; may be hold, dead air or recording gap"})
    events.sort(key=lambda e: e["start_time"])
    for i, e in enumerate(events, 1):
        e["event_id"] = f"EV_{i:03d}"
    return events
