"""Stage 7: build analysis units = clean, single-speaker speech. Overlap, short and
speech-free regions are dropped and recorded, never silently analysed."""
import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from .config import Config
from .inputs import SpeakerTurn
from .regions import intersect, merge_regions, subtract, total


@dataclass
class AnalysisUnit:
    unit_id: str
    speaker_id: str
    start: float
    end: float
    speech_seconds: float
    diarization_segment_id: Optional[str]
    eligible: bool
    skip_reason: Optional[str] = None


def build_units(turns: List[SpeakerTurn], speech_regions, cfg: Config):
    by_spk: Dict[str, List] = {}
    for t in turns:
        by_spk.setdefault(t.speaker_id, []).append((t.start, t.end))
    by_spk = {s: merge_regions(r) for s, r in by_spk.items()}

    overlap: List = []
    spk = list(by_spk)
    for i in range(len(spk)):
        for j in range(i + 1, len(spk)):
            overlap += intersect(by_spk[spk[i]], by_spk[spk[j]])
    overlap = merge_regions(overlap)

    speech = merge_regions(speech_regions) if speech_regions else None
    units: List[AnalysisUnit] = []
    clean_by_spk: Dict[str, List] = {s: [] for s in spk}
    uncertain: List[Dict] = []
    n = 0
    for t in sorted(turns, key=lambda t: t.start):
        span = [(t.start, t.end)]
        ov = intersect(span, overlap)
        for a, b in ov:
            uncertain.append({"start_time": round(a, 3), "end_time": round(b, 3),
                              "speaker_id": t.speaker_id, "reason": "overlap"})
        pieces = intersect(span, speech) if speech is not None else span
        if t.overlap and not ov:           # diarizer flagged overlap but we cannot localise it
            uncertain.append({"start_time": t.start, "end_time": t.end,
                              "speaker_id": t.speaker_id, "reason": "overlap_flagged_by_diarization"})
            continue
        pieces = merge_regions(subtract(pieces, overlap), gap=cfg.merge_gap_s)
        clean_by_spk[t.speaker_id] += pieces
        for a, b in pieces:
            k = max(1, math.ceil((b - a) / cfg.max_window_s))
            step = (b - a) / k
            for c in range(k):
                s, e = a + c * step, a + (c + 1) * step
                sp = total(intersect([(s, e)], speech)) if speech is not None else (e - s)
                n += 1
                ok = sp >= cfg.min_emotion_speech_s
                units.append(AnalysisUnit(f"U_{n:04d}", t.speaker_id, s, e, sp, t.segment_id, ok,
                                          None if ok else "too_short"))
                if not ok:
                    uncertain.append({"start_time": round(s, 3), "end_time": round(e, 3),
                                      "speaker_id": t.speaker_id, "reason": "too_short"})
    clean_by_spk = {s: merge_regions(r) for s, r in clean_by_spk.items()}
    return units, clean_by_spk, by_spk, uncertain
