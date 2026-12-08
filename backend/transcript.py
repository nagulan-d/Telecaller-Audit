"""Helpers for connecting transcript segments to diarized speech."""
from __future__ import annotations

from typing import Any, Dict, List


def assign_diarized_speakers(
    transcript_segments: List[Dict[str, Any]],
    diarization_segments: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Assign each timestamped transcript segment to its strongest-overlap speaker."""
    aligned: List[Dict[str, Any]] = []
    for transcript in transcript_segments:
        segment = dict(transcript)
        try:
            start = float(segment["start"])
            end = float(segment["end"])
        except (KeyError, TypeError, ValueError):
            aligned.append(segment)
            continue

        if end <= start:
            aligned.append(segment)
            continue

        best_speaker = None
        best_overlap = 0.0
        for diarization in diarization_segments:
            speaker_id = diarization.get("speaker_id", diarization.get("speaker"))
            if not speaker_id:
                continue
            try:
                diarized_start = float(diarization["start"])
                diarized_end = float(diarization["end"])
            except (KeyError, TypeError, ValueError):
                continue

            overlap = min(end, diarized_end) - max(start, diarized_start)
            if overlap > best_overlap:
                best_overlap = overlap
                best_speaker = str(speaker_id)

        if best_speaker is not None:
            segment["speaker_id"] = best_speaker
        aligned.append(segment)

    return aligned
