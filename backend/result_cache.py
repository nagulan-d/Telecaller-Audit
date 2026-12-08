"""Persistent cache for deterministic results on content-identical inputs."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

CACHE_ROOT = Path(__file__).resolve().parents[1] / "data" / "cache" / "audio_processing"
CACHE_SCHEMA_VERSION = 1
_LOGGER = logging.getLogger(__name__)


def content_fingerprint(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def file_fingerprint(audio_path: Path) -> str:
    digest = hashlib.sha256()
    with audio_path.open("rb") as audio_file:
        while True:
            block = audio_file.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def load_result(stage: str, model: str, fingerprint: str) -> Optional[Dict[str, Any]]:
    cache_path = CACHE_ROOT / stage / f"{fingerprint}.json"
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        _LOGGER.warning("Unable to read %s audio cache entry %s: %s", stage, cache_path, exc)
        return None

    if not isinstance(payload, dict):
        _LOGGER.warning("Ignoring invalid %s audio cache entry %s", stage, cache_path)
        return None
    if (
        payload.get("schema_version") != CACHE_SCHEMA_VERSION
        or payload.get("model") != model
        or payload.get("audio_fingerprint") != fingerprint
    ):
        return None

    result = payload.get("result")
    if isinstance(result, dict) and result.get("status") == "completed":
        return result
    _LOGGER.warning("Ignoring incomplete %s audio cache entry %s", stage, cache_path)
    return None


def save_result(stage: str, model: str, fingerprint: str, result: Dict[str, Any]) -> bool:
    if result.get("status") != "completed":
        return False

    cache_path = CACHE_ROOT / stage / f"{fingerprint}.json"
    temp_path = cache_path.with_name(f".{cache_path.name}.{uuid.uuid4().hex}.tmp")
    payload = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "model": model,
        "audio_fingerprint": fingerprint,
        "result": result,
    }
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
        os.replace(temp_path, cache_path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        _LOGGER.warning("Unable to write %s audio cache entry %s: %s", stage, cache_path, exc)
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
        return False
