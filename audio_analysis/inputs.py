"""Contracts for data that OTHER mechanisms provide (diarization, VAD, ASR).
This module consumes them; it never re-runs them (except the VAD fallback)."""
import json
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SpeakerTurn:
    speaker_id: str
    start: float
    end: float
    role: Optional[str] = None
    role_confidence: Optional[float] = None
    overlap: bool = False
    segment_id: Optional[str] = None


@dataclass
class Word:
    text: str
    start: float
    end: float
    speaker_id: Optional[str] = None


@dataclass
class TranscriptSegment:
    segment_id: str
    start: float
    end: float
    speaker_id: Optional[str] = None


@dataclass
class CallInputs:
    turns: Optional[List[SpeakerTurn]] = None            # None => diarization unavailable
    speech_regions: Optional[List[tuple]] = None         # None => run fallback VAD
    words: Optional[List[Word]] = None                   # None => no speaking rate
    transcript_segments: List[TranscriptSegment] = field(default_factory=list)
    diarization_job_id: Optional[str] = None
    asr_job_id: Optional[str] = None


def load_inputs_json(path: str) -> CallInputs:
    """Expected JSON (adapt the adapter, not the pipeline, to your other modules):
    {"diarization_job_id":..,"asr_job_id":..,
     "turns":[{"speaker_id":"SPEAKER_00","start":0.0,"end":5.2,"role":"Telecaller","segment_id":"SEG_1","overlap":false}],
     "speech_regions":[[0.1,5.0],...],
     "words":[{"text":"vanakkam","start":0.2,"end":0.7,"speaker_id":"SPEAKER_00"}],
     "transcript_segments":[{"segment_id":"ASR_1","start":0.0,"end":5.2,"speaker_id":"SPEAKER_00"}]}"""
    d = json.load(open(path, encoding="utf-8"))
    return CallInputs(
        turns=[SpeakerTurn(**t) for t in d["turns"]] if d.get("turns") else None,
        speech_regions=[tuple(r) for r in d["speech_regions"]] if d.get("speech_regions") else None,
        words=[Word(**w) for w in d["words"]] if d.get("words") else None,
        transcript_segments=[TranscriptSegment(**s) for s in d.get("transcript_segments", [])],
        diarization_job_id=d.get("diarization_job_id"), asr_job_id=d.get("asr_job_id"))
