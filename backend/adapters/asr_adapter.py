"""Parakeet Tamil Kili ONNX speech recognition adapter."""
from __future__ import annotations

import importlib.util
import json
import logging
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend import result_cache

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ASR_DIR = ROOT_DIR / "asr"
KILI_SOURCE = ASR_DIR / "kili"
KILI_MODEL_FILES = (
    "encoder.onnx",
    "encoder.onnx.data",
    "dec.npz",
    "frontend.npz",
    "meta.json",
)
MODEL_NAME = "parakeet-tamil-kili"
MODEL_PRECISION = "fp32"
WORD_PAUSE_SEGMENT_SECONDS = 0.8
_LOGGER = logging.getLogger(__name__)

_KILI_INFERENCE_SCRIPT = """
import json
import sys
from kili.infer.onnx_run import OnnxASR, load_audio

model_dir, audio_path = sys.argv[1:]
model = OnnxASR(model_dir, threads=8, precision="fp32")
text, words = model.transcribe_words(load_audio(audio_path))
print(json.dumps({"text": text, "words": words}, ensure_ascii=False))
"""


def _kili_available() -> bool:
    return (KILI_SOURCE / "infer" / "onnx_run.py").is_file()


def _onnx_dir() -> Optional[Path]:
    configured = os.getenv("KILI_ONNX_DIR")
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_dir() else None
    default_dir = KILI_SOURCE / "onnx"
    return default_dir if default_dir.is_dir() else None


def _missing_runtime_dependencies() -> List[str]:
    return [
        module
        for module in ("numpy", "onnxruntime", "soundfile", "scipy")
        if importlib.util.find_spec(module) is None
    ]


def _configuration_errors() -> List[str]:
    missing = []
    if not _kili_available():
        missing.append(f"Kili ONNX runtime not found under {KILI_SOURCE}")

    onnx_dir = _onnx_dir()
    if onnx_dir is None:
        configured = os.getenv("KILI_ONNX_DIR")
        if configured:
            missing.append(f"KILI_ONNX_DIR is not an existing directory: {configured}")
        else:
            missing.append(f"Parakeet ONNX model directory not found under {KILI_SOURCE}")
    else:
        missing.extend(
            f"model asset missing: {name}"
            for name in KILI_MODEL_FILES
            if not (onnx_dir / name).is_file()
        )

    missing.extend(
        f"runtime dependency not installed: {module}"
        for module in _missing_runtime_dependencies()
    )
    return missing


def get_status() -> Dict[str, Any]:
    missing = _configuration_errors()
    if missing:
        return {
            "id": "asr",
            "status": "not_connected",
            "last_run": None,
            "indicator": "; ".join(missing),
            "models": [MODEL_NAME],
        }

    return {
        "id": "asr",
        "status": "idle",
        "last_run": None,
        "indicator": f"Parakeet Tamil Kili {MODEL_PRECISION} ONNX ready ({_onnx_dir()})",
        "models": [MODEL_NAME],
    }


def cache_model_key() -> str:
    return f"{MODEL_NAME}:{MODEL_PRECISION}"


def _failure(detail: str, language: Optional[str], status: str = "failed") -> Dict[str, Any]:
    return {
        "status": status,
        "model": MODEL_NAME,
        "language": language or "ta-en",
        "segments": [],
        "detail": detail,
    }


def _output_detail(output: Any) -> str:
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    return str(output or "").strip()[-1000:]


def _segments_from_words(words: Any, language: str) -> List[Dict[str, Any]]:
    if not isinstance(words, list):
        raise ValueError("Parakeet Kili returned an invalid word-timestamp list.")

    segments: List[Dict[str, Any]] = []
    current_words: List[str] = []
    current_start: Optional[float] = None
    current_end: Optional[float] = None

    def flush() -> None:
        nonlocal current_start, current_end
        if current_words and current_start is not None and current_end is not None:
            segments.append({
                "segment_id": f"seg_{len(segments) + 1}",
                "speaker_id": "UNKNOWN",
                "start": current_start,
                "end": current_end,
                "text": " ".join(current_words),
                "language": language,
                "confidence": None,
            })
        current_words.clear()
        current_start = None
        current_end = None

    for word_entry in words:
        if not isinstance(word_entry, (list, tuple)) or len(word_entry) != 3:
            raise ValueError("Parakeet Kili returned a malformed word timestamp.")
        raw_text, raw_start, raw_end = word_entry
        text = str(raw_text).strip()
        if not text:
            continue

        start = float(raw_start)
        end = float(raw_end)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError("Parakeet Kili returned an invalid word time range.")

        pause = current_end is not None and start - current_end > WORD_PAUSE_SEGMENT_SECONDS
        sentence_end = bool(current_words and current_words[-1].endswith((".", "?", "!")))
        if pause or sentence_end:
            flush()

        if current_start is None:
            current_start = start
        current_end = end
        current_words.append(text)

    flush()
    return segments


def transcribe_audio(audio_path: Path, language: Optional[str] = None) -> Dict[str, Any]:
    missing = _configuration_errors()
    if missing:
        return _failure("; ".join(missing), language, status="not_connected")
    if not audio_path.is_file():
        return _failure(f"Recording not found: {audio_path}", language)

    try:
        fingerprint = result_cache.file_fingerprint(audio_path)
    except OSError as exc:
        fingerprint = None
        _LOGGER.warning("Unable to fingerprint audio for ASR caching (%s): %s", audio_path, exc)
    if fingerprint:
        cached_result = result_cache.load_result("asr", cache_model_key(), fingerprint)
        if cached_result:
            _LOGGER.info("Reusing Parakeet Kili output for identical audio %s", audio_path.name)
            return {**cached_result, "language": language or cached_result.get("language") or "ta-en"}

    onnx_dir = _onnx_dir()
    if onnx_dir is None:
        return _failure("Parakeet ONNX model directory is not configured.", language, status="not_connected")

    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    command = [
        sys.executable,
        "-c",
        _KILI_INFERENCE_SCRIPT,
        str(onnx_dir),
        str(audio_path.resolve()),
    ]
    try:
        result = subprocess.run(
            command,
            cwd=ASR_DIR,
            capture_output=True,
            check=True,
            encoding="utf-8",
            env=environment,
            text=True,
            timeout=300,
        )
    except subprocess.CalledProcessError as exc:
        detail = _output_detail(exc.stderr) or _output_detail(exc.stdout) or str(exc)
        return _failure(f"Parakeet Kili inference failed: {detail}", language)
    except subprocess.TimeoutExpired:
        return _failure("Parakeet Kili inference exceeded the 300-second timeout.", language)
    except OSError as exc:
        return _failure(f"Could not start Parakeet Kili inference: {exc}", language)

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        detail = _output_detail(result.stdout) or str(exc)
        return _failure(f"Parakeet Kili returned invalid inference output: {detail}", language)

    transcript = payload.get("text") if isinstance(payload, dict) else None
    words = payload.get("words") if isinstance(payload, dict) else None
    if not isinstance(transcript, str) or not transcript.strip() or not words:
        return _failure("Parakeet Kili did not produce transcript words.", language)

    try:
        segments = _segments_from_words(words, language or "ta-en")
    except (TypeError, ValueError, OverflowError) as exc:
        return _failure(str(exc), language)
    if not segments:
        return _failure("Parakeet Kili produced no usable timestamped transcript segments.", language)

    result = {
        "status": "completed",
        "model": MODEL_NAME,
        "language": language or "ta-en",
        "segments": segments,
        "detail": None,
    }
    if fingerprint:
        result_cache.save_result("asr", cache_model_key(), fingerprint, result)
    return result
