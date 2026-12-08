"""Adapter for telecaller_audio_analysis (Audio Emotion & Voice Analysis)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, List, Optional


def _deps_available() -> bool:
    return importlib.util.find_spec("scipy") is not None and importlib.util.find_spec("numpy") is not None


def get_status() -> Dict[str, Any]:
    if _deps_available():
        return {
            "id": "audio",
            "status": "idle",
            "last_run": None,
            "indicator": "Audio quality & voice metrics pipeline ready",
            "models": ["audio_analysis (Submodule B)", "emotion2vec/SpeechBrain (optional)"],
        }
    return {
        "id": "audio",
        "status": "not_connected",
        "last_run": None,
        "indicator": "scipy/numpy missing for audio_analysis",
        "models": ["audio_analysis"],
    }


def run_audio_analysis(
    call_id: str,
    audio_path: Path,
    diarization_segments: Optional[List[Dict[str, Any]]] = None,
    transcript_segments: Optional[List[Dict[str, Any]]] = None,
    audio_ref: Optional[str] = None,
) -> Dict[str, Any]:
    from audio_analysis.inputs import CallInputs, SpeakerTurn, TranscriptSegment as AATranscriptSeg
    from audio_analysis.pipeline import analyze_call

    turns: List[SpeakerTurn] = []
    if diarization_segments:
        # Map first speaker -> Agent, second -> Customer
        seen_speakers: List[str] = []
        for seg in diarization_segments:
            spk = seg.get("speaker", "UNKNOWN")
            if spk not in seen_speakers:
                seen_speakers.append(spk)
            role = "Agent" if seen_speakers.index(spk) == 0 else "Customer"
            turns.append(SpeakerTurn(speaker_id=spk, start=float(seg["start"]), end=float(seg["end"]), role=role))

    t_segs: List[AATranscriptSeg] = []
    if transcript_segments:
        for i, seg in enumerate(transcript_segments):
            t_segs.append(
                AATranscriptSeg(
                    segment_id=str(seg.get("segment_id", f"seg_{i+1}")),
                    speaker_id=str(seg.get("speaker_id", "UNKNOWN")),
                    start=float(seg.get("start", 0.0)),
                    end=float(seg.get("end", 0.0)),
                )
            )

    inputs = CallInputs(turns=turns, transcript_segments=t_segs)
    return analyze_call(call_id=call_id, audio_path=str(audio_path), inputs=inputs, backend=None, audio_ref=audio_ref)
