"""Celery worker:  celery -A audio_analysis.tasks worker --pool=solo --loglevel=info
(--pool=solo is required on Windows; the default prefork pool does not work there.)"""
import os
from datetime import datetime, timezone
from celery import Celery

from .audio_io import AudioError
from .config import Config
from .db_models import AudioAnalysisJob, SessionLocal
from .emotion import load_backend
from .pipeline import analyze_call
from .repository import persist_result
from .storage import fetch_inputs, resolve_audio

app = Celery("audio_analysis", broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
             backend=os.getenv("REDIS_URL", "redis://localhost:6379/1"))
app.conf.task_acks_late = True
_backend = None   # loaded once per worker process (model load is slow)


def _get_backend(cfg):
    global _backend
    if _backend is None:
        try:
            _backend = load_backend(cfg)
        except Exception:   # model unavailable -> run submodule B only, never block the job
            _backend = False
    return _backend or None


@app.task(bind=True, autoretry_for=(OSError, ConnectionError), retry_backoff=True, max_retries=3)
def analyze_call_task(self, job_id: str, call_id: str, audio_ref: str, diarization_job_id=None, asr_job_id=None):
    cfg = Config(emotion_backend=os.getenv("EMOTION_BACKEND", "emotion2vec"))
    with SessionLocal() as db:
        job = db.get(AudioAnalysisJob, job_id)
        job.status = "RUNNING"; db.commit()
        try:
            path = resolve_audio(audio_ref)
            res = analyze_call(call_id, path, fetch_inputs(call_id, diarization_job_id, asr_job_id),
                               _get_backend(cfg), cfg, audio_ref=audio_ref)
            persist_result(db, job_id, res, audio_ref)
            job.status = res["status"]
        except AudioError as e:              # deterministic: do not retry
            job.status, job.error_code, job.error_detail = "FAILED", e.code, e.detail
        job.finished_at = datetime.now(timezone.utc); db.commit()
