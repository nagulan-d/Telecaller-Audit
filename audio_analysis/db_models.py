"""PostgreSQL schema (SQLAlchemy 2.0). Audio is stored by REFERENCE only (audio_ref + timestamps).
Raw emotion/speaker embeddings are deliberately NOT stored (biometric-like; opt-in later)."""
import os
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, create_engine, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


class Base(DeclarativeBase):
    pass


class ModelRun(Base):
    __tablename__ = "model_runs"
    model_run_id: Mapped[int] = mapped_column(primary_key=True)
    submodule: Mapped[str] = mapped_column(String(1))            # 'A' or 'B'
    model_name: Mapped[str] = mapped_column(String(120))
    model_version: Mapped[Optional[str]] = mapped_column(String(200))
    config: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AudioAnalysisJob(Base):
    __tablename__ = "audio_analysis_jobs"
    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="QUEUED")   # QUEUED/RUNNING/COMPLETE/PARTIAL/FAILED
    error_code: Mapped[Optional[str]] = mapped_column(String(40))
    error_detail: Mapped[Optional[str]] = mapped_column(Text)
    requested_by: Mapped[Optional[str]] = mapped_column(String(120))
    request: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_jobs_job_status", "job_id", "status"),)


class AudioAnalysis(Base):
    __tablename__ = "audio_analyses"
    analysis_id: Mapped[int] = mapped_column(primary_key=True)
    call_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("audio_analysis_jobs.job_id"))
    analysis_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16))                     # COMPLETE / PARTIAL / FAILED
    result_json: Mapped[dict] = mapped_column(JSONB)
    audio_ref: Mapped[str] = mapped_column(String(500))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    quality = relationship("AudioQualityRecord", cascade="all, delete-orphan")
    speakers = relationship("SpeakerVoiceMetric", cascade="all, delete-orphan")
    emotions = relationship("EmotionSegment", cascade="all, delete-orphan")
    events = relationship("VoiceEvent", cascade="all, delete-orphan")
    uncertain = relationship("UncertainSegment", cascade="all, delete-orphan")


class AudioQualityRecord(Base):
    __tablename__ = "audio_quality_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("audio_analyses.analysis_id"), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    snr_db: Mapped[Optional[float]] = mapped_column(Float)
    clipping_ratio: Mapped[Optional[float]] = mapped_column(Float)
    noise_level: Mapped[Optional[str]] = mapped_column(String(10))
    sample_rate_hz: Mapped[Optional[int]] = mapped_column(Integer)
    quality_gate_passed: Mapped[bool] = mapped_column(Boolean)


class SpeakerVoiceMetric(Base):
    __tablename__ = "speaker_voice_metrics"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("audio_analyses.analysis_id"))
    speaker_id: Mapped[str] = mapped_column(String(64))
    role: Mapped[Optional[str]] = mapped_column(String(40))
    role_confidence: Mapped[Optional[float]] = mapped_column(Float)
    speech_seconds: Mapped[Optional[float]] = mapped_column(Float)
    pitch_mean_hz: Mapped[Optional[float]] = mapped_column(Float)
    speaking_rate_wpm: Mapped[Optional[float]] = mapped_column(Float)
    energy_mean_db: Mapped[Optional[float]] = mapped_column(Float)
    pause_total_seconds: Mapped[Optional[float]] = mapped_column(Float)
    metrics_json: Mapped[dict] = mapped_column(JSONB)
    emotion_distribution: Mapped[Optional[dict]] = mapped_column(JSONB)
    __table_args__ = (Index("ix_svm_analysis_speaker", "analysis_id", "speaker_id"),)


class EmotionSegment(Base):
    __tablename__ = "emotion_segments"
    segment_id: Mapped[str] = mapped_column(String(64), primary_key=True)   # '<analysis_id>:<EM_0001>'
    analysis_id: Mapped[int] = mapped_column(ForeignKey("audio_analyses.analysis_id"))
    speaker_id: Mapped[str] = mapped_column(String(64))
    diarization_segment_id: Mapped[Optional[str]] = mapped_column(String(64))
    transcript_segment_id: Mapped[Optional[str]] = mapped_column(String(64))
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32))
    raw_label: Mapped[Optional[str]] = mapped_column(String(32))
    mapped_label: Mapped[Optional[str]] = mapped_column(String(32))
    score: Mapped[Optional[float]] = mapped_column(Float)
    score_is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    model_name: Mapped[Optional[str]] = mapped_column(String(120))
    model_version: Mapped[Optional[str]] = mapped_column(String(200))
    features: Mapped[Optional[dict]] = mapped_column(JSONB)                 # acoustic_feature_records (per-segment summary)
    __table_args__ = (Index("ix_em_analysis_spk_start", "analysis_id", "speaker_id", "start_s"),)


class VoiceEvent(Base):
    __tablename__ = "voice_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("audio_analyses.analysis_id"), index=True)
    event_id: Mapped[str] = mapped_column(String(16))
    event_type: Mapped[str] = mapped_column(String(40))
    speaker_id: Mapped[Optional[str]] = mapped_column(String(64))
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    measured_change: Mapped[Optional[dict]] = mapped_column(JSONB)
    linked_transcript_ids: Mapped[Optional[list]] = mapped_column(JSONB)


class UncertainSegment(Base):
    __tablename__ = "uncertain_segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("audio_analyses.analysis_id"), index=True)
    speaker_id: Mapped[Optional[str]] = mapped_column(String(64))
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(48))


engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg2://user:pass@localhost:5432/telecaller_audit"),
                       pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
