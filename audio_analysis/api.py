"""FastAPI:  uvicorn audio_analysis.api:app --reload
AUTH: JWT bearer with a 'role' claim (set JWT_SECRET). Replace get_user with your system's auth."""
import os
from typing import Optional

import jwt  # PyJWT
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from .db_models import AudioAnalysisJob, EmotionSegment, SessionLocal, SpeakerVoiceMetric
from .repository import create_job, latest_analysis
from .tasks import analyze_call_task

app = FastAPI(title="Audio Emotion & Voice Analysis", version="1.0")
ALLOWED = {"supervisor", "auditor", "admin"}          # who may view voice analysis
SENSITIVE_ALLOWED = {"supervisor", "admin"}           # who may fetch evidence audio (extend with your RBAC)


def get_user(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    try:
        claims = jwt.decode(authorization[7:], os.environ["JWT_SECRET"], algorithms=["HS256"])
    except Exception:
        raise HTTPException(401, "invalid token")
    if claims.get("role") not in ALLOWED:
        raise HTTPException(403, "role not permitted")
    return claims


def get_db():
    with SessionLocal() as db:
        yield db


class AnalyzeRequest(BaseModel):
    call_id: str
    audio_ref: str                         # e.g. storage://recordings/CALL_001.wav
    diarization_job_id: Optional[str] = None
    asr_job_id: Optional[str] = None


@app.post("/api/audio-analysis/analyze", status_code=202)
def analyze(req: AnalyzeRequest, user=Depends(get_user), db=Depends(get_db)):
    job = create_job(db, req.call_id, user.get("sub"), req.model_dump())
    analyze_call_task.delay(job.job_id, req.call_id, req.audio_ref, req.diarization_job_id, req.asr_job_id)
    return {"job_id": job.job_id, "call_id": req.call_id, "status": job.status}


@app.get("/api/audio-analysis/status/{job_id}")
def status(job_id: str, user=Depends(get_user), db=Depends(get_db)):
    j = db.get(AudioAnalysisJob, job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return {"job_id": j.job_id, "call_id": j.call_id, "status": j.status, "error_code": j.error_code,
            "error_detail": j.error_detail, "finished_at": j.finished_at}


def _latest(db, call_id):
    a = latest_analysis(db, call_id)
    if not a:
        raise HTTPException(404, "no analysis for this call")
    return a


@app.get("/api/audio-analysis/result/{call_id}")
def result(call_id: str, user=Depends(get_user), db=Depends(get_db)):
    return _latest(db, call_id).result_json


@app.get("/api/audio-analysis/emotions/{call_id}")
def emotions(call_id: str, speaker_id: Optional[str] = None, user=Depends(get_user), db=Depends(get_db)):
    a = _latest(db, call_id)
    q = select(EmotionSegment).where(EmotionSegment.analysis_id == a.analysis_id).order_by(EmotionSegment.start_s)
    if speaker_id:
        q = q.where(EmotionSegment.speaker_id == speaker_id)
    return {"call_id": call_id, "analysis_version": a.analysis_version,
            "notice": a.result_json["analysis_metadata"]["limitations_notice"],
            "segments": [{c.name: getattr(r, c.name) for c in EmotionSegment.__table__.columns} for r in db.scalars(q)]}


@app.get("/api/audio-analysis/voice-metrics/{call_id}")
def voice_metrics(call_id: str, user=Depends(get_user), db=Depends(get_db)):
    a = _latest(db, call_id)
    rows = db.scalars(select(SpeakerVoiceMetric).where(SpeakerVoiceMetric.analysis_id == a.analysis_id))
    return {"call_id": call_id, "audio_quality": a.result_json["audio_quality"],
            "speakers": [{"speaker_id": r.speaker_id, "role": r.role, "speech_seconds": r.speech_seconds,
                          "metrics": r.metrics_json} for r in rows]}
