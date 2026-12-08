"""Unified FastAPI backend integrating all 5 Telecaller Audit components."""
from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
import itertools
import logging
import queue
import shutil
import subprocess
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from backend import store
from backend import result_cache
from backend.transcript import assign_diarized_speakers
from backend.adapters import (
    asr_adapter,
    audio_adapter,
    diarization_adapter,
    nlp_adapter,
    rag_adapter,
)
from rag_ingest.pipeline import IngestError

AUDIO_PLAYBACK_CACHE_DIR = Path(tempfile.gettempdir()) / "telecaller_audit_playback"
_AUDIO_PLAYBACK_LOCK = threading.Lock()
_PIPELINE_LOCK = threading.Lock()
_PIPELINE_QUEUE: queue.PriorityQueue = queue.PriorityQueue()
_PIPELINE_SEQUENCE = itertools.count()
_PIPELINE_PENDING_IDS: set[str] = set()
_PIPELINE_PENDING_LOCK = threading.Lock()
_LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    calls = store.list_calls()
    _seed_completed_audio_caches(calls)
    threading.Thread(
        target=_pipeline_worker,
        name="call-pipeline-worker",
        daemon=True,
    ).start()
    threading.Thread(
        target=_resume_interrupted_calls,
        args=(calls,),
        name="call-pipeline-recovery",
        daemon=True,
    ).start()
    yield


app = FastAPI(
    title="Telecaller Audit — Unified AI Backend",
    version="1.0.0",
    description="Integrates NLP (RoBERTa+DeBERTa), ASR (parakeet-kili), Diarization (pyannote), Audio Analysis, RAG Policy Ingestion, and CallAudit AI Dashboard.",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_id(raw: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in raw.strip()) or f"CALL_{uuid.uuid4().hex[:6]}"


def _find_legacy_audio_path(call_data: Dict[str, Any]) -> Optional[Path]:
    audio = call_data.get("audio") or {}
    local_path = audio.get("_local_path")
    if local_path and Path(local_path).is_file():
        return Path(local_path)

    call_id = _safe_id(str(call_data.get("call_id", "")))
    candidates = list(store.AUDIO_UPLOAD_DIR.glob(f"{call_id}.*"))
    recording_name = call_data.get("call_metadata", {}).get("recording_name", "")
    extension = Path(recording_name).suffix.lower()
    matching = [path for path in candidates if path.suffix.lower() == extension] if extension else []
    if matching:
        return matching[0]
    return candidates[0] if len(candidates) == 1 else None


def _create_audio_temp_file(
    call_data: Dict[str, Any],
) -> Tuple[Optional[Path], Optional[tempfile.TemporaryDirectory]]:
    temp_directory = tempfile.TemporaryDirectory(prefix="telecaller-audio-")
    try:
        source = _find_legacy_audio_path(call_data)
        if source:
            path = Path(temp_directory.name) / source.name
            shutil.copyfile(source, path)
        else:
            audio = call_data.get("audio") or {}
            storage_name = audio.get("storage_name")
            if not storage_name:
                recording_name = call_data.get("call_metadata", {}).get("recording_name", "")
                extension = Path(recording_name).suffix
                storage_name = f"{_safe_id(str(call_data.get('call_id', '')))}{extension}"
            path = store.materialize_audio(
                _safe_id(str(call_data.get("call_id", ""))),
                Path(temp_directory.name),
                storage_name,
            )
        if path is None:
            temp_directory.cleanup()
            return None, None
        return path, temp_directory
    except Exception:
        temp_directory.cleanup()
        raise


@contextmanager
def _materialized_call_audio(call_data: Dict[str, Any]) -> Iterator[Optional[Path]]:
    path, temp_directory = _create_audio_temp_file(call_data)
    try:
        yield path
    finally:
        if temp_directory:
            temp_directory.cleanup()


def _seed_call_audio_results(
    call_data: Dict[str, Any],
    fingerprint: str,
    seeded: Dict[str, set[str]],
) -> None:
    transcription = call_data.get("transcription", {})
    if (
        fingerprint not in seeded["asr"]
        and transcription.get("status") == "completed"
        and transcription.get("model") == asr_adapter.MODEL_NAME
    ):
        cached_transcription = {
            **transcription,
            "segments": [
                {**segment, "speaker_id": "UNKNOWN"}
                for segment in transcription.get("segments", [])
            ],
        }
        result_cache.save_result(
            "asr", asr_adapter.cache_model_key(), fingerprint, cached_transcription,
        )
        seeded["asr"].add(fingerprint)

    diarization = call_data.get("diarization", {})
    if (
        fingerprint not in seeded["diarization"]
        and diarization.get("status") == "completed"
        and diarization.get("model") == diarization_adapter.MODEL_ID
    ):
        result_cache.save_result(
            "diarization",
            diarization_adapter.cache_model_key(),
            fingerprint,
            diarization,
        )
        seeded["diarization"].add(fingerprint)

    if (
        fingerprint not in seeded["nlp"]
        and transcription.get("status") == "completed"
        and call_data.get("diarization", {}).get("status") == "completed"
    ):
        transcript_text = _build_transcript_from_segments(
            transcription.get("segments", []),
            diarization.get("speakers", []),
        )
        if transcript_text.strip() and nlp_adapter.seed_completed_call(
            call_data,
            transcript_text,
            rag_adapter.get_ingested_policy_rules(),
        ):
            seeded["nlp"].add(fingerprint)


def _seed_completed_audio_caches(calls: List[Dict[str, Any]]) -> None:
    pending: Dict[str, tuple[int, str]] = {}
    pending_sizes = set()
    for call_data in calls:
        statuses = call_data.get("processing_status", {}).values()
        if not any(status in ("queued", "processing") for status in statuses):
            continue
        with _materialized_call_audio(call_data) as audio_path:
            if audio_path is None:
                continue
            try:
                fingerprint = result_cache.file_fingerprint(audio_path)
                audio_size = audio_path.stat().st_size
            except OSError as exc:
                _LOGGER.warning(
                    "Unable to fingerprint queued call %s for cache warmup: %s",
                    call_data.get("call_id"),
                    exc,
                )
                continue
            pending[call_data.get("call_id", "")] = (audio_size, fingerprint)
            pending_sizes.add(audio_size)

    if not pending:
        return
    pending_fingerprints = {fingerprint for _, fingerprint in pending.values()}
    seeded = {"asr": set(), "diarization": set(), "nlp": set()}

    for call_data in calls:
        call_id = call_data.get("call_id", "")
        if call_id in pending:
            continue
        with _materialized_call_audio(call_data) as audio_path:
            if audio_path is None:
                continue
            try:
                if audio_path.stat().st_size not in pending_sizes:
                    continue
                fingerprint = result_cache.file_fingerprint(audio_path)
            except OSError as exc:
                _LOGGER.warning("Unable to fingerprint completed call %s for cache warmup: %s", call_id, exc)
                continue
            if fingerprint not in pending_fingerprints:
                continue

            _seed_call_audio_results(call_data, fingerprint, seeded)


def _seed_audio_cache_for_upload(
    audio_path: Path,
    calls: List[Dict[str, Any]],
    exclude_call_id: str,
) -> None:
    try:
        fingerprint = result_cache.file_fingerprint(audio_path)
        audio_size = audio_path.stat().st_size
    except OSError as exc:
        _LOGGER.warning("Unable to fingerprint uploaded audio %s for cache warmup: %s", audio_path, exc)
        return

    seeded = {"asr": set(), "diarization": set(), "nlp": set()}
    for call_data in calls:
        if call_data.get("call_id") == exclude_call_id:
            continue
        with _materialized_call_audio(call_data) as previous_audio:
            if previous_audio is None:
                continue
            try:
                if previous_audio.stat().st_size != audio_size:
                    continue
                previous_fingerprint = result_cache.file_fingerprint(previous_audio)
            except OSError as exc:
                _LOGGER.warning(
                    "Unable to fingerprint completed call %s for cache warmup: %s",
                    call_data.get("call_id"),
                    exc,
                )
                continue
            if previous_fingerprint != fingerprint:
                continue

            _seed_call_audio_results(call_data, fingerprint, seeded)
            if all(fingerprint in stage_results for stage_results in seeded.values()):
                return


def _aggregate_status(statuses: List[str]) -> str:
    values = [status for status in statuses if status]
    if any(status in ("queued", "processing") for status in values):
        return "processing"

    completed = "completed" in values
    has_issue = any(status in ("partial", "failed", "not_connected") for status in values)
    if completed and has_issue:
        return "partial"
    if "failed" in values:
        return "failed"
    if "partial" in values:
        return "partial"
    if "not_connected" in values:
        return "not_connected"
    return "completed" if completed else "idle"


def _build_transcript_from_segments(segments: List[Dict[str, Any]], speakers: List[Dict[str, Any]]) -> str:
    role_map = {s["speaker_id"]: ("Agent" if s.get("role") == "telecaller" else "Customer") for s in speakers}
    lines = []
    for seg in segments:
        spk = role_map.get(seg.get("speaker_id", ""), "Agent")
        text = (seg.get("text") or "").strip()
        if text:
            lines.append(f"{spk}: {text}")
    return "\n".join(lines)


def _clear_notes(call_data: Dict[str, Any], prefixes: tuple[str, ...]) -> None:
    notes = call_data.get("notes") or []
    call_data["notes"] = [note for note in notes if not note.startswith(prefixes)]


def _run_call_pipeline(
    call_id: str,
    audio_path: Path,
    recording_name: str,
    telecaller: str,
    customer: str,
    campaign: Optional[str],
    language: Optional[str],
    provided_transcript: Optional[str],
) -> None:
    call_data = store.get_call(call_id)
    if not call_data:
        return

    # 1. Diarization
    call_data["processing_status"]["diarization"] = "processing"
    store.save_call(call_data)
    diar = diarization_adapter.diarize_audio(audio_path)
    call_data["diarization"] = {
        "status": diar["status"],
        "model": diar.get("model"),
        "speakers": diar.get("speakers", []),
        "segments": diar.get("segments", []),
        "detail": diar.get("detail"),
    }
    call_data["processing_status"]["diarization"] = diar["status"]

    # 2. ASR
    call_data["processing_status"]["asr"] = "processing"
    store.save_call(call_data)
    asr = asr_adapter.transcribe_audio(audio_path, language=language)
    asr_segments = asr.get("segments") or []
    if asr.get("status") == "completed" and not any(
        (segment.get("text") or "").strip() for segment in asr_segments
    ):
        asr = {
            **asr,
            "status": "failed",
            "detail": asr.get("detail") or "ASR completed without producing transcript segments.",
        }
    segments = assign_diarized_speakers(asr_segments, diar.get("segments", []))
    call_data["transcription"] = {
        "status": asr["status"],
        "model": asr.get("model"),
        "language": asr.get("language"),
        "segments": segments,
        "detail": asr.get("detail"),
    }
    call_data["processing_status"]["asr"] = asr["status"]

    # 3. Audio Emotion & Voice Analysis
    call_data["processing_status"]["audio"] = "processing"
    store.save_call(call_data)
    _clear_notes(call_data, ("Audio analysis error:",))
    try:
        audio_res = audio_adapter.run_audio_analysis(
            call_id=call_id,
            audio_path=audio_path,
            diarization_segments=diar.get("segments"),
            transcript_segments=segments,
            audio_ref=f"/api/audio/{call_id}",
        )
        call_data["audio_intelligence"] = audio_res
        dur = audio_res.get("analysis_metadata", {}).get("audio_duration_s")
        call_data["audio"]["duration_s"] = dur
        call_data["call_metadata"]["duration_s"] = dur
        call_data["processing_status"]["audio"] = "completed" if audio_res.get("status") == "COMPLETE" else "partial"
    except Exception as exc:
        call_data["audio_intelligence"] = None
        call_data["processing_status"]["audio"] = "failed"
        call_data.setdefault("notes", []).append(f"Audio analysis error: {exc}")

    # 4. RAG Policy Context + NLP 14-point Audit
    transcript_text = provided_transcript or _build_transcript_from_segments(segments, diar.get("speakers", []))
    _clear_notes(call_data, ("Text analysis skipped:", "Transcript analysis failed:"))
    if transcript_text.strip():
        call_data["processing_status"]["nlp"] = "processing"
        call_data["processing_status"]["rag"] = "processing"
        store.save_call(call_data)
        try:
            extra_policies = rag_adapter.get_ingested_policy_rules()
            nlp_res = nlp_adapter.run_nlp_audit(call_id, transcript_text, extra_policies=extra_policies)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            call_data.setdefault("notes", []).append(f"Transcript analysis failed: {detail}")
            call_data["nlp_intelligence"] = {"status": "failed", "findings": [], "detail": detail}
            call_data["policy_analysis"] = {"status": "failed", "matches": []}
            call_data["quality_evaluation"] = {
                "status": "failed", "overall": None, "criteria": [], "review_status": "pending",
            }
            call_data["risk_analysis"] = {"status": "failed", "findings": []}
            call_data["call_summary"] = None
            call_data["performance_insights"] = None
            for key in ("nlp", "rag", "quality", "risk", "summary", "performance"):
                call_data["processing_status"][key] = "failed"
        else:
            call_data["nlp_intelligence"] = {"status": nlp_res["status"], "findings": nlp_res["findings"]}
            call_data["policy_analysis"] = {"status": nlp_res["status"], "matches": nlp_res["policy_matches"]}
            call_data["quality_evaluation"] = nlp_res["quality_evaluation"]
            call_data["risk_analysis"] = {"status": nlp_res["status"], "findings": nlp_res["risk_findings"]}
            call_data["call_summary"] = nlp_res["call_summary"]
            call_data["performance_insights"] = nlp_res["performance_insights"]
            for key in ("nlp", "rag", "quality", "risk", "summary", "performance"):
                call_data["processing_status"][key] = nlp_res["status"]
    else:
        reason = asr.get("detail") or "No transcript was provided and ASR returned no segments."
        call_data.setdefault("notes", []).append(f"Text analysis skipped: {reason}")
        call_data["nlp_intelligence"] = {"status": "idle", "findings": []}
        call_data["policy_analysis"] = {"status": "idle", "matches": []}
        call_data["quality_evaluation"] = {
            "status": "idle", "overall": None, "criteria": [], "review_status": "pending",
        }
        call_data["risk_analysis"] = {"status": "idle", "findings": []}
        call_data["call_summary"] = None
        call_data["performance_insights"] = None
        for key in ("nlp", "quality", "risk", "summary", "performance"):
            call_data["processing_status"][key] = "idle"
        call_data["processing_status"]["rag"] = "idle"

    store.save_call(call_data)


def _fail_unfinished_call(call_id: str, exc: Exception) -> None:
    call_data = store.get_call(call_id)
    if not call_data:
        return

    detail = f"{type(exc).__name__}: {exc}"
    for stage, status in call_data.get("processing_status", {}).items():
        if status in ("queued", "processing"):
            call_data["processing_status"][stage] = "failed"

    for key in ("transcription", "diarization", "nlp_intelligence", "policy_analysis", "quality_evaluation", "risk_analysis"):
        section = call_data.get(key)
        if section and section.get("status") in ("queued", "processing"):
            section["status"] = "failed"
            section["detail"] = detail

    call_data.setdefault("notes", []).append(f"Call pipeline failed: {detail}")
    store.save_call(call_data)


def _process_call_pipeline(
    call_id: str,
    audio_path: Path,
    recording_name: str,
    telecaller: str,
    customer: str,
    campaign: Optional[str],
    language: Optional[str],
    provided_transcript: Optional[str],
) -> None:
    try:
        with _PIPELINE_LOCK:
            if not audio_path.is_file():
                raise FileNotFoundError(f"Recording not found: {audio_path}")
            _run_call_pipeline(
                call_id,
                audio_path,
                recording_name,
                telecaller,
                customer,
                campaign,
                language,
                provided_transcript,
            )
    except Exception as exc:
        _LOGGER.exception("Call pipeline failed for %s", call_id)
        _fail_unfinished_call(call_id, exc)


def _enqueue_call_pipeline(priority: int, *args: Any) -> None:
    call_id = str(args[0])
    with _PIPELINE_PENDING_LOCK:
        if call_id in _PIPELINE_PENDING_IDS:
            return
        _PIPELINE_PENDING_IDS.add(call_id)
    _PIPELINE_QUEUE.put((priority, next(_PIPELINE_SEQUENCE), args))


def _enqueue_uploaded_call_pipeline(*args: Any) -> None:
    call_id, recording_name = str(args[0]), str(args[1])
    call_data = store.get_call(call_id)
    if not call_data:
        return
    try:
        with _materialized_call_audio(call_data) as audio_path:
            if audio_path is None:
                raise FileNotFoundError("Uploaded recording could not be read from SQLite.")
            _seed_audio_cache_for_upload(audio_path, store.list_calls(), call_id)
        _enqueue_call_pipeline(
            0,
            call_id,
            None,
            recording_name,
            *args[2:],
        )
    except Exception as exc:
        _LOGGER.exception("Unable to queue uploaded call %s", call_id)
        _fail_unfinished_call(call_id, exc)


def _pipeline_worker() -> None:
    while True:
        _, _, args = _PIPELINE_QUEUE.get()
        try:
            call_id, audio_path = str(args[0]), args[1]
            if audio_path is None:
                call_data = store.get_call(call_id)
                if not call_data:
                    continue
                with _materialized_call_audio(call_data) as materialized_path:
                    if materialized_path is None:
                        raise FileNotFoundError("Uploaded recording could not be read from SQLite.")
                    _process_call_pipeline(call_id, materialized_path, *args[2:])
            else:
                _process_call_pipeline(*args)
        except Exception as exc:
            _LOGGER.exception("Unable to process queued call %s", args[0])
            _fail_unfinished_call(str(args[0]), exc)
        finally:
            with _PIPELINE_PENDING_LOCK:
                _PIPELINE_PENDING_IDS.discard(str(args[0]))
            _PIPELINE_QUEUE.task_done()


def _resume_interrupted_calls(calls: Optional[List[Dict[str, Any]]] = None) -> None:
    calls = calls if calls is not None else store.list_calls()
    for call_data in calls:
        call_id = call_data.get("call_id")
        statuses = call_data.get("processing_status", {}).values()
        if not call_id or not any(status in ("queued", "processing") for status in statuses):
            continue

        try:
            with _materialized_call_audio(call_data) as audio_path:
                if audio_path is None:
                    raise FileNotFoundError("Uploaded recording could not be found in SQLite.")

            metadata = call_data.get("call_metadata", {})
            _enqueue_call_pipeline(
                1,
                call_id,
                None,
                metadata.get("recording_name") or call_id,
                metadata.get("telecaller_name") or call_data.get("telecaller", {}).get("name", "Unknown"),
                metadata.get("customer_ref") or call_data.get("customer", {}).get("ref", "Unknown"),
                metadata.get("campaign"),
                metadata.get("language"),
                None,
            )
        except Exception as exc:
            _LOGGER.exception("Unable to resume call %s", call_id)
            _fail_unfinished_call(call_id, exc)


# ------------------------------------------------------------------
# Health & Mechanism Status
# ------------------------------------------------------------------
@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/mechanisms/status")
def mechanism_status() -> List[Dict[str, Any]]:
    calls = store.list_calls()
    n_calls = len(calls)

    def feature_status(mechanism: str) -> str:
        return _aggregate_status([
            call.get("processing_status", {}).get(mechanism, "idle")
            for call in calls
        ])

    def feature_entry(mechanism: str, action: str, model: str) -> Dict[str, Any]:
        completed = sum(
            call.get("processing_status", {}).get(mechanism) == "completed"
            for call in calls
        )
        indicator = f"{completed} of {n_calls} call(s) {action}" if n_calls else "No calls processed yet"
        return {
            "id": mechanism,
            "status": feature_status(mechanism),
            "last_run": None,
            "indicator": indicator,
            "models": [model],
        }

    return [
        nlp_adapter.get_status(),
        asr_adapter.get_status(),
        diarization_adapter.get_status(),
        audio_adapter.get_status(),
        rag_adapter.get_status(),
        feature_entry("quality", "scored", "DeBERTa-v3 rule scorer"),
        feature_entry("risk", "analyzed", "DeBERTa-v3"),
        feature_entry("summary", "summarized", "Audit summarizer"),
        feature_entry("performance", "processed", "Score aggregator"),
    ]


# ------------------------------------------------------------------
# Calls & Audio Upload / Transcript Audit
# ------------------------------------------------------------------
def _call_to_row(c: Dict[str, Any]) -> Dict[str, Any]:
    risks = c.get("risk_analysis", {}).get("findings", [])
    top_risk = None
    for sev in ("critical", "high", "medium", "low"):
        if any(r.get("severity") == sev for r in risks):
            top_risk = sev
            break
    statuses = list(c.get("processing_status", {}).values())
    overall_status = _aggregate_status(statuses)
    meta = c.get("call_metadata", {})
    return {
        "call_id": c["call_id"],
        "recording_name": meta.get("recording_name", c["call_id"]),
        "telecaller": c.get("telecaller", {}).get("name") or c.get("telecaller", {}).get("id", "Unknown"),
        "customer": c.get("customer", {}).get("ref", "Unknown"),
        "duration_s": meta.get("duration_s"),
        "date": meta.get("started_at"),
        "language": meta.get("language"),
        "quality": c.get("quality_evaluation", {}).get("overall"),
        "risk": top_risk,
        "status": overall_status,
    }


@app.get("/api/calls")
def list_calls(preset: Optional[str] = None, from_dt: Optional[str] = Query(None, alias="from"), to_dt: Optional[str] = Query(None, alias="to")) -> List[Dict[str, Any]]:
    return [_call_to_row(c) for c in store.list_calls()]


@app.get("/api/calls/{call_id}")
def get_call(call_id: str) -> Dict[str, Any]:
    c = store.get_call(call_id)
    if not c:
        raise HTTPException(404, "Call not found")
    if c.get("audio", {}).get("url"):
        c["audio"]["url"] = f"/api/audio/{c['call_id']}/playback"
    return c


@app.delete("/api/calls/{call_id}")
def delete_call(call_id: str) -> Dict[str, Any]:
    cid = _safe_id(call_id)
    with _PIPELINE_LOCK:
        call_data = store.get_call(cid)
        if not call_data:
            raise HTTPException(404, "Call not found")

        with _PIPELINE_PENDING_LOCK:
            is_pending = cid in _PIPELINE_PENDING_IDS
        statuses = call_data.get("processing_status", {}).values()
        if is_pending or any(status in ("queued", "processing") for status in statuses):
            raise HTTPException(409, "Call processing must finish before it can be removed.")

        if AUDIO_PLAYBACK_CACHE_DIR.is_dir():
            with _AUDIO_PLAYBACK_LOCK:
                try:
                    for playback_path in AUDIO_PLAYBACK_CACHE_DIR.glob(f"{cid}-*.mp3"):
                        playback_path.unlink(missing_ok=True)
                except OSError as exc:
                    raise HTTPException(500, "Unable to remove the call's playback cache.") from exc

        if not store.delete_call(cid):
            raise HTTPException(404, "Call not found")
    return {"ok": True, "call_id": cid}


@app.post("/api/calls", status_code=202)
async def upload_call(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    call_id: str = Form(...),
    telecaller: str = Form(...),
    customer: str = Form(...),
    campaign: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    transcript: Optional[str] = Form(None),
) -> Dict[str, str]:
    store.ensure_dirs()
    cid = _safe_id(call_id)
    ext = Path(file.filename or "recording.wav").suffix or ".wav"
    storage_name = f"{cid}{ext}"

    now = datetime.now(timezone.utc).isoformat()
    job_id = f"job_{uuid.uuid4().hex[:8]}"
    initial: Dict[str, Any] = {
        "call_id": cid,
        "data_origin": "live",
        "telecaller": {"id": telecaller, "name": telecaller},
        "customer": {"ref": customer},
        "call_metadata": {
            "call_id": cid,
            "recording_name": file.filename or f"{cid}{ext}",
            "telecaller_id": telecaller,
            "telecaller_name": telecaller,
            "customer_ref": customer,
            "campaign": campaign,
            "started_at": now,
            "duration_s": None,
            "language": language or "auto",
        },
        "audio": {
            "url": f"/api/audio/{cid}/playback",
            "duration_s": None,
            "storage_name": storage_name,
        },
        "transcription": {"status": "queued", "segments": []},
        "diarization": {"status": "queued", "speakers": []},
        "nlp_intelligence": {"status": "queued", "findings": []},
        "audio_intelligence": None,
        "policy_analysis": {"status": "queued", "matches": []},
        "quality_evaluation": {"status": "queued", "overall": None, "criteria": [], "review_status": "pending"},
        "risk_analysis": {"status": "queued", "findings": []},
        "call_summary": None,
        "performance_insights": None,
        "processing_status": {k: "queued" for k in ("nlp", "asr", "diarization", "audio", "rag", "quality", "risk", "summary", "performance")},
    }
    store.save_call_with_audio(initial, storage_name, file.file)
    background_tasks.add_task(
        _enqueue_uploaded_call_pipeline,
        cid,
        file.filename or f"{cid}{ext}",
        telecaller,
        customer,
        campaign,
        language,
        transcript,
    )
    return {"call_id": cid, "job_id": job_id}


class TranscriptAuditRequest(BaseModel):
    call_id: str
    telecaller: str = "Agent_1"
    customer: str = "Customer_1"
    transcript: str
    campaign: Optional[str] = None
    language: Optional[str] = "en"


@app.post("/api/calls/audit-transcript")
def audit_transcript(req: TranscriptAuditRequest) -> Dict[str, Any]:
    """Direct 14-point NLP + RAG audit for text transcripts (bridges Streamlit workflow into API)."""
    cid = _safe_id(req.call_id)
    now = datetime.now(timezone.utc).isoformat()
    extra_policies = rag_adapter.get_ingested_policy_rules()
    nlp_res = nlp_adapter.run_nlp_audit(cid, req.transcript, extra_policies=extra_policies)
    segments = [
        {
            "segment_id": f"turn_{t['turn_id']}",
            "speaker_id": t["speaker"],
            "start": float((t["turn_id"] - 1) * 5),
            "end": float(t["turn_id"] * 5),
            "text": t["text"],
        }
        for t in nlp_res["turns"]
    ]
    call_data: Dict[str, Any] = {
        "call_id": cid,
        "data_origin": "live",
        "telecaller": {"id": req.telecaller, "name": req.telecaller},
        "customer": {"ref": req.customer},
        "call_metadata": {
            "call_id": cid,
            "recording_name": f"{cid}.txt",
            "telecaller_id": req.telecaller,
            "telecaller_name": req.telecaller,
            "customer_ref": req.customer,
            "campaign": req.campaign,
            "started_at": now,
            "duration_s": float(len(segments) * 5) if segments else None,
            "language": req.language,
        },
        "audio": {"url": None, "duration_s": None},
        "transcription": {"status": "completed", "model": "transcript-input", "language": req.language, "segments": segments},
        "diarization": {"status": "idle", "speakers": []},
        "nlp_intelligence": {"status": nlp_res["status"], "findings": nlp_res["findings"]},
        "audio_intelligence": None,
        "policy_analysis": {"status": nlp_res["status"], "matches": nlp_res["policy_matches"]},
        "quality_evaluation": nlp_res["quality_evaluation"],
        "risk_analysis": {"status": nlp_res["status"], "findings": nlp_res["risk_findings"]},
        "call_summary": nlp_res["call_summary"],
        "performance_insights": nlp_res["performance_insights"],
        "processing_status": {
            "nlp": nlp_res["status"],
            "asr": "idle",
            "diarization": "idle",
            "audio": "idle",
            "rag": "completed" if extra_policies else "idle",
            "quality": nlp_res["status"],
            "risk": nlp_res["status"],
            "summary": nlp_res["status"],
            "performance": nlp_res["status"],
        },
    }
    store.save_call(call_data)
    return call_data


@app.get("/api/audio/{call_id}")
def get_audio_file(call_id: str):
    c = store.get_call(call_id)
    if not c:
        raise HTTPException(404, "Call not found")
    source, temp_directory = _create_audio_temp_file(c)
    if not source:
        raise HTTPException(404, "Audio file not found")
    return FileResponse(
        source,
        background=BackgroundTask(temp_directory.cleanup) if temp_directory else None,
    )


@app.get("/api/audio/{call_id}/playback")
def get_audio_playback(call_id: str):
    c = store.get_call(call_id)
    if not c:
        raise HTTPException(404, "Call not found")
    source, temp_directory = _create_audio_temp_file(c)
    if not source:
        raise HTTPException(404, "Audio file not found")

    if source.suffix.lower() in (".mp3", ".wav"):
        return FileResponse(
            source,
            background=BackgroundTask(temp_directory.cleanup) if temp_directory else None,
        )

    playback_path = _playback_cache_path(source)
    with _AUDIO_PLAYBACK_LOCK:
        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y", "-i", str(source),
                    "-vn", "-codec:a", "libmp3lame", "-q:a", "4", str(playback_path),
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )
        except FileNotFoundError as exc:
            if temp_directory:
                temp_directory.cleanup()
            raise HTTPException(503, "ffmpeg is required to convert this recording for playback.") from exc
        except subprocess.TimeoutExpired as exc:
            playback_path.unlink(missing_ok=True)
            if temp_directory:
                temp_directory.cleanup()
            raise HTTPException(504, "Audio conversion timed out.") from exc
        if result.returncode:
            playback_path.unlink(missing_ok=True)
            if temp_directory:
                temp_directory.cleanup()
            detail = result.stderr.strip()[-300:]
            raise HTTPException(500, f"Audio conversion failed: {detail}")

    return FileResponse(
        playback_path,
        media_type="audio/mpeg",
        background=BackgroundTask(temp_directory.cleanup) if temp_directory else None,
    )


def _playback_cache_path(source: Path) -> Path:
    stat = source.stat()
    return source.parent / f"{source.stem}-{stat.st_size}-{stat.st_mtime_ns}.mp3"


@app.get("/api/audio-analysis/result/{call_id}")
def get_audio_analysis(call_id: str) -> Dict[str, Any]:
    c = store.get_call(call_id)
    if not c or not c.get("audio_intelligence"):
        raise HTTPException(404, "Audio analysis result not found for this call")
    return c["audio_intelligence"]


# ------------------------------------------------------------------
# Overview, NLP, Policy/RAG, Quality, Risk, Alerts, Summaries, Reports
# ------------------------------------------------------------------
@app.get("/api/overview")
def overview() -> Dict[str, Any]:
    calls = store.list_calls()
    rows = [_call_to_row(c) for c in calls]
    qualities = [r["quality"] for r in rows if r["quality"] is not None]
    avg_q = round(sum(qualities) / len(qualities), 1) if qualities else None
    all_risks = [
        {"alert_id": f.get("finding_id", ""), "call_id": c["call_id"], "kind": f.get("result", "risk"), "severity": f.get("severity", "medium"), "message": f.get("evidence") or f.get("result", ""), "time": c.get("call_metadata", {}).get("started_at") or ""}
        for c in calls
        for f in c.get("risk_analysis", {}).get("findings", [])
    ]
    outcomes: Dict[str, int] = {}
    langs: Dict[str, int] = {}
    for c in calls:
        out = (c.get("call_summary") or {}).get("outcome") or "Pending"
        outcomes[out] = outcomes.get(out, 0) + 1
        lang = c.get("call_metadata", {}).get("language") or "unknown"
        langs[lang] = langs.get(lang, 0) + 1

    return {
        "kpis": [
            {"id": "total_calls", "label": "Total Calls Audited", "value": str(len(calls)), "delta_pct": None, "trend": []},
            {"id": "avg_quality", "label": "Avg Quality Score", "value": f"{avg_q}%" if avg_q is not None else None, "delta_pct": None, "trend": []},
            {"id": "risk_flags", "label": "Risk Flags", "value": str(len(all_risks)), "delta_pct": None, "trend": []},
            {"id": "policy_docs", "label": "Policy Docs", "value": str(len(rag_adapter.list_documents())), "delta_pct": None, "trend": []},
        ],
        "calls_over_time": [{"label": r["call_id"], "value": r["quality"] or 0} for r in rows[:10]],
        "outcomes": [{"label": k, "value": v} for k, v in outcomes.items()],
        "languages": [{"label": k, "value": v} for k, v in langs.items()],
        "quality_distribution": [{"label": r["call_id"], "value": r["quality"] or 0} for r in rows],
        "recent_calls": rows[:10],
        "alerts": all_risks[:10],
    }


@app.get("/api/nlp/findings")
def nlp_findings() -> List[Dict[str, Any]]:
    out = []
    for c in store.list_calls():
        tc = c.get("telecaller", {}).get("name") or c.get("telecaller", {}).get("id", "Unknown")
        for f in c.get("nlp_intelligence", {}).get("findings", []):
            out.append({**f, "call_id": c["call_id"], "telecaller": tc})
    return out


@app.get("/api/policy/matches")
def policy_matches() -> List[Dict[str, Any]]:
    out = []
    for c in store.list_calls():
        for m in c.get("policy_analysis", {}).get("matches", []):
            out.append({**m, "call_id": c["call_id"]})
    return out


@app.get("/api/policy/search")
def search_policies(q: str = "") -> List[Dict[str, Any]]:
    return rag_adapter.search_policies(q)


@app.get("/api/knowledge/documents")
def list_documents() -> List[Dict[str, Any]]:
    return rag_adapter.list_documents()


@app.post("/api/knowledge/documents")
async def upload_document(
    file: UploadFile = File(...),
    company_id: str = Form("DEFAULT"),
    version: str = Form("1.0"),
    effective_date: Optional[str] = Form(None),
) -> Dict[str, Any]:
    store.ensure_dirs()
    doc_id = f"DOC_{uuid.uuid4().hex[:8]}"
    filename = file.filename or f"{doc_id}.txt"
    dest = store.KNOWLEDGE_UPLOAD_DIR / f"{doc_id}_{filename}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    try:
        return rag_adapter.ingest_policy_file(
            file_path=dest,
            document_id=doc_id,
            name=filename,
            company_id=company_id,
            version=version,
            effective_date=effective_date,
        )
    except IngestError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/quality/overview")
def quality_overview() -> Dict[str, Any]:
    calls = store.list_calls()
    rows = [_call_to_row(c) for c in calls]
    scored = [r for r in rows if r["quality"] is not None]
    avg = round(sum(r["quality"] for r in scored) / len(scored), 1) if scored else None
    crit_totals: Dict[str, List[float]] = {}
    crit_labels: Dict[str, str] = {}
    for c in calls:
        for cr in c.get("quality_evaluation", {}).get("criteria", []):
            if cr.get("score") is not None:
                crit_totals.setdefault(cr["id"], []).append(float(cr["score"]))
                crit_labels[cr["id"]] = cr.get("label", cr["id"])
    by_criterion = [
        {"id": cid, "label": crit_labels[cid], "avg": round(sum(vals) / len(vals), 1)}
        for cid, vals in crit_totals.items()
    ]
    sorted_rows = sorted(scored, key=lambda r: r["quality"] or 0)
    return {
        "average": avg,
        "by_criterion": by_criterion,
        "trend": [{"label": r["call_id"], "value": r["quality"] or 0} for r in scored],
        "low": sorted_rows[:5],
        "high": list(reversed(sorted_rows[-5:])),
    }


@app.get("/api/risk/findings")
def risk_findings() -> List[Dict[str, Any]]:
    out = []
    for c in store.list_calls():
        for f in c.get("risk_analysis", {}).get("findings", []):
            out.append({**f, "call_id": c["call_id"]})
    return out


@app.get("/api/alerts")
def list_alerts() -> List[Dict[str, Any]]:
    out = []
    for c in store.list_calls():
        for f in c.get("risk_analysis", {}).get("findings", []):
            out.append({
                "alert_id": f.get("finding_id", ""),
                "call_id": c["call_id"],
                "kind": f.get("result", "risk"),
                "severity": f.get("severity", "medium"),
                "message": f.get("evidence") or f.get("result", ""),
                "time": c.get("call_metadata", {}).get("started_at") or "",
            })
    return out


@app.get("/api/summaries")
def list_summaries() -> List[Dict[str, Any]]:
    out = []
    for c in store.list_calls():
        s = c.get("call_summary")
        if s:
            out.append({
                "call_id": c["call_id"],
                "short": s.get("short", ""),
                "outcome": s.get("outcome"),
                "follow_ups": len(s.get("follow_ups", [])),
                "date": c.get("call_metadata", {}).get("started_at"),
            })
    return out


@app.get("/api/telecallers")
def list_telecallers() -> List[Dict[str, Any]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for c in store.list_calls():
        tid = c.get("telecaller", {}).get("id", "Unknown")
        grouped.setdefault(tid, []).append(c)

    out = []
    for tid, items in grouped.items():
        quals = [c.get("quality_evaluation", {}).get("overall") for c in items if c.get("quality_evaluation", {}).get("overall") is not None]
        durs = [c.get("call_metadata", {}).get("duration_s") for c in items if c.get("call_metadata", {}).get("duration_s") is not None]
        strengths = []
        weaknesses = []
        for c in items:
            pi = c.get("performance_insights") or {}
            strengths.extend(pi.get("strengths", []))
            weaknesses.extend(pi.get("improvements", []))
        out.append({
            "id": tid,
            "name": items[0].get("telecaller", {}).get("name") or tid,
            "calls": len(items),
            "avg_quality": round(sum(quals) / len(quals), 1) if quals else None,
            "avg_duration_s": round(sum(durs) / len(durs), 1) if durs else None,
            "trend": quals,
            "strengths": list(dict.fromkeys(strengths))[:4],
            "weaknesses": list(dict.fromkeys(weaknesses))[:4],
        })
    return out


@app.get("/api/reports/{report_type}")
def get_report(report_type: str) -> Dict[str, Any]:
    rows = [_call_to_row(c) for c in store.list_calls()]
    return {
        "columns": ["Call ID", "Telecaller", "Customer", "Language", "Quality", "Risk", "Status"],
        "rows": [[r["call_id"], r["telecaller"], r["customer"], r["language"], r["quality"], r["risk"], r["status"]] for r in rows],
    }


class ReviewPatch(BaseModel):
    review_status: str


@app.patch("/api/findings/{finding_id}/review")
def update_review(finding_id: str, body: ReviewPatch) -> Dict[str, bool]:
    ok = store.update_finding_review(finding_id, body.review_status)
    if not ok:
        raise HTTPException(404, "Finding not found")
    return {"ok": True}
