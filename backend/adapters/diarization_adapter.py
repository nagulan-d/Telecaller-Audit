"""Adapter for 2_pyannote-diarization."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from backend import result_cache

MODEL_ID = "pyannote/speaker-diarization-community-1"
CACHED_AUDIO_PATH = Path(__file__).resolve().parents[2] / "diarization" / "input" / "second_call.wav"
CACHED_RESULT_PATH = Path(__file__).resolve().parents[2] / "diarization" / "output" / "diarization.json"
_LOGGER = logging.getLogger(__name__)


def _assign_speaker_roles(speakers: List[Dict[str, Any]]) -> None:
    for index, speaker in enumerate(speakers):
        speaker_id = str(speaker.get("speaker_id", "")).upper()
        if speaker_id == "SPEAKER_01":
            speaker["role"] = "telecaller"
        elif speaker_id == "SPEAKER_00":
            speaker["role"] = "customer"
        elif index == 0:
            speaker["role"] = "telecaller"
        elif index == 1:
            speaker["role"] = "customer"


def _cached_model_path() -> Path | None:
    configured = os.getenv("PYANNOTE_MODEL_DIR")
    if configured:
        path = Path(configured).expanduser()
        return path if (path / "config.yaml").is_file() else None

    cache_root = Path(
        os.getenv(
            "HF_HUB_CACHE",
            str(Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"),
        )
    )
    snapshots = cache_root / "models--pyannote--speaker-diarization-community-1" / "snapshots"
    if not snapshots.is_dir():
        return None
    available = [
        path for path in snapshots.iterdir()
        if path.is_dir()
        and (path / "config.yaml").is_file()
        and (path / "segmentation" / "pytorch_model.bin").is_file()
        and (path / "embedding" / "pytorch_model.bin").is_file()
    ]
    return max(available, key=lambda path: path.stat().st_mtime) if available else None


def _pyannote_available() -> bool:
    try:
        return importlib.util.find_spec("pyannote") is not None and importlib.util.find_spec("pyannote.audio") is not None
    except ModuleNotFoundError:
        return False


def cache_model_key(num_speakers: int = 2) -> str:
    local_model = _cached_model_path()
    if local_model is None:
        return f"{MODEL_ID}:remote:speakers={num_speakers}"

    digest = hashlib.sha256()
    for relative_path in (
        "config.yaml",
        "segmentation/pytorch_model.bin",
        "embedding/pytorch_model.bin",
    ):
        model_file = local_model / relative_path
        try:
            stat = model_file.stat()
        except OSError:
            continue
        digest.update(f"{relative_path}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8"))
    return f"{MODEL_ID}:{digest.hexdigest()}:speakers={num_speakers}"


def _pcm_fingerprint(audio_path: Path) -> str | None:
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(audio_path),
                "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", "16000", "-",
            ],
            capture_output=True,
            timeout=300,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if result.returncode:
        return None
    return hashlib.sha256(result.stdout).hexdigest()


def _matching_cached_result(audio_path: Path) -> Dict[str, Any] | None:
    if not CACHED_AUDIO_PATH.is_file() or not CACHED_RESULT_PATH.is_file():
        return None
    source_fingerprint = _pcm_fingerprint(audio_path)
    if not source_fingerprint or source_fingerprint != _pcm_fingerprint(CACHED_AUDIO_PATH):
        return None

    cached = json.loads(CACHED_RESULT_PATH.read_text(encoding="utf-8"))
    if cached.get("audio_file") != CACHED_AUDIO_PATH.name:
        return None
    segments = cached.get("segments", [])
    speaker_totals: Dict[str, Dict[str, Any]] = {}
    speaker_order: List[str] = []
    for segment in segments:
        speaker_id = str(segment.get("speaker", ""))
        if not speaker_id:
            continue
        if speaker_id not in speaker_totals:
            speaker_order.append(speaker_id)
        stats = speaker_totals.setdefault(
            speaker_id,
            {"speaker_id": speaker_id, "role": "unknown", "speaking_seconds": 0.0, "turns": 0},
        )
        duration = float(segment.get("duration", float(segment["end"]) - float(segment["start"])))
        stats["speaking_seconds"] = round(stats["speaking_seconds"] + duration, 3)
        stats["turns"] += 1

    speakers = [speaker_totals[speaker_id] for speaker_id in speaker_order]
    _assign_speaker_roles(speakers)
    return {
        "status": "completed",
        "model": cached.get("model", MODEL_ID),
        "speakers": speakers,
        "segments": segments,
        "detail": "Reused diarization output for audio with an identical decoded waveform.",
    }


def get_status() -> Dict[str, Any]:
    has_pkg = _pyannote_available()
    has_token = bool(os.getenv("HF_TOKEN"))
    local_model = _cached_model_path()
    if has_pkg and (has_token or local_model):
        return {
            "id": "diarization",
            "status": "idle",
            "last_run": None,
            "indicator": f"{MODEL_ID} ready" + (" (cached)" if local_model and not has_token else ""),
            "models": [MODEL_ID],
        }
    reasons = []
    if not has_pkg:
        reasons.append("pyannote.audio not installed")
    if not has_token and not local_model:
        reasons.append("HF_TOKEN not set")
    return {
        "id": "diarization",
        "status": "not_connected",
        "last_run": None,
        "indicator": "; ".join(reasons),
        "models": [MODEL_ID],
    }


def diarize_audio(audio_path: Path, num_speakers: int = 2) -> Dict[str, Any]:
    """Run pyannote speaker diarization (mirrors diarization/scripts/diarize.py)."""
    fingerprint = None
    if audio_path.is_file():
        try:
            fingerprint = result_cache.file_fingerprint(audio_path)
        except OSError as exc:
            _LOGGER.warning("Unable to fingerprint audio for diarization caching (%s): %s", audio_path, exc)
    cache_model = cache_model_key(num_speakers)
    if fingerprint:
        cached_result = result_cache.load_result("diarization", cache_model, fingerprint)
        if cached_result:
            _LOGGER.info("Reusing diarization output for identical audio %s", audio_path.name)
            _assign_speaker_roles(cached_result.get("speakers", []))
            return cached_result

    try:
        cached_result = _matching_cached_result(audio_path)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        cached_result = None
    if cached_result:
        if fingerprint:
            result_cache.save_result("diarization", cache_model, fingerprint, cached_result)
        return cached_result

    if not _pyannote_available():
        return {
            "status": "not_connected",
            "model": MODEL_ID,
            "speakers": [],
            "segments": [],
            "detail": "pyannote.audio is not installed in this Python environment.",
        }
    token = os.getenv("HF_TOKEN")
    local_model = _cached_model_path()
    if not token and not local_model:
        return {
            "status": "not_connected",
            "model": MODEL_ID,
            "speakers": [],
            "segments": [],
            "detail": "HF_TOKEN environment variable is not configured.",
        }

    try:
        import soundfile as sf
        import torch
        from pyannote.audio import Pipeline
        from pyannote.audio.pipelines import SpeakerDiarization
        from pyannote.audio.pipelines.speaker_diarization import DiarizeOutput
        from pyannote.core import Annotation

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if local_model:
            pipeline = Pipeline.from_pretrained(str(local_model))
        else:
            pipeline = Pipeline.from_pretrained(MODEL_ID, token=token)
        if pipeline is None:
            raise RuntimeError(f"Failed to load the pyannote pipeline: {MODEL_ID}")
        if not isinstance(pipeline, SpeakerDiarization):
            raise TypeError(f"Unexpected pipeline type: {type(pipeline).__name__}")
        pipeline.to(device)

        audio, sample_rate = sf.read(str(audio_path), dtype="float32", always_2d=True)
        waveform = torch.from_numpy(audio.T.copy())
        result = pipeline.apply(
            {"waveform": waveform, "sample_rate": sample_rate},
            num_speakers=num_speakers,
        )
        annotation = result.speaker_diarization if isinstance(result, DiarizeOutput) else result
        if not isinstance(annotation, Annotation):
            raise TypeError(f"Unexpected diarization output type: {type(annotation).__name__}")

        segments: List[Dict[str, Any]] = []
        speaker_stats: Dict[str, Dict[str, Any]] = {}
        speaker_order: List[str] = []
        for track in annotation.itertracks(yield_label=True):
            if len(track) != 3:
                raise RuntimeError("Diarization track is missing its speaker label.")
            turn, _, label = track
            speaker = str(label)
            dur = round(float(turn.end - turn.start), 3)
            segments.append({
                "start": round(float(turn.start), 3),
                "end": round(float(turn.end), 3),
                "duration": dur,
                "speaker": speaker,
            })
            if speaker not in speaker_stats:
                speaker_order.append(speaker)
            st = speaker_stats.setdefault(speaker, {"speaker_id": speaker, "role": "unknown", "speaking_seconds": 0.0, "turns": 0})
            st["speaking_seconds"] = round(st["speaking_seconds"] + dur, 3)
            st["turns"] += 1

        ordered = [speaker_stats[speaker_id] for speaker_id in speaker_order]
        _assign_speaker_roles(ordered)

        result = {
            "status": "completed",
            "model": MODEL_ID,
            "speakers": ordered,
            "segments": segments,
        }
        if fingerprint:
            result_cache.save_result("diarization", cache_model, fingerprint, result)
        return result
    except Exception as exc:
        return {
            "status": "failed",
            "model": MODEL_ID,
            "speakers": [],
            "segments": [],
            "detail": f"{type(exc).__name__}: {exc}",
        }
