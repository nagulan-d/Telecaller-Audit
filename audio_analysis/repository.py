import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from .db_models import (AudioAnalysis, AudioAnalysisJob, AudioQualityRecord, EmotionSegment, ModelRun,
                        SpeakerVoiceMetric, UncertainSegment, VoiceEvent)


def create_job(db, call_id, requested_by, request) -> AudioAnalysisJob:
    job = AudioAnalysisJob(job_id=uuid.uuid4().hex, call_id=call_id, requested_by=requested_by, request=request)
    db.add(job); db.commit()
    return job


def persist_result(db, job_id: str, result: dict, audio_ref: str) -> int:
    for m in result["analysis_metadata"]["models_used"]:
        if m["name"]:
            db.add(ModelRun(submodule=m["submodule"], model_name=m["name"], model_version=m["version"]))
    a = AudioAnalysis(call_id=result["call_id"], job_id=job_id, analysis_version=result["analysis_metadata"]["analysis_version"],
                      status=result["status"], result_json=result, audio_ref=audio_ref)
    db.add(a); db.flush()
    q = result["audio_quality"]
    for r in q["per_channel_or_mix"]:
        a.quality.append(AudioQualityRecord(channel=r["channel"], snr_db=r["snr_db"], clipping_ratio=r["clipping_ratio"],
                                            noise_level=r["noise_level"], sample_rate_hz=r["original_sample_rate_hz"],
                                            quality_gate_passed=q["quality_gate_passed"]))
    for s in result["speakers"]:
        vm = s["voice_metrics"]
        a.speakers.append(SpeakerVoiceMetric(
            speaker_id=s["speaker_id"], role=s["role"], role_confidence=s["role_confidence"], speech_seconds=s["total_speech_seconds"],
            pitch_mean_hz=(vm.get("pitch_hz") or {}).get("mean"), speaking_rate_wpm=(vm.get("speaking_rate") or {}).get("wpm"),
            energy_mean_db=(vm.get("energy") or {}).get("mean_db"), pause_total_seconds=(vm.get("pauses") or {}).get("total_seconds"),
            metrics_json=vm, emotion_distribution=s["emotion_distribution"]))
        for e in s["emotion_segments"]:
            a.emotions.append(EmotionSegment(
                segment_id=f"{a.analysis_id}:{e['segment_id']}", speaker_id=e["speaker_id"],
                diarization_segment_id=e["diarization_segment_id"], transcript_segment_id=e.get("transcript_segment_id"),
                start_s=e["start_time"], end_s=e["end_time"], status=e["status"], raw_label=e["raw_label"],
                mapped_label=e["mapped_label"], score=e["score"], score_is_calibrated=e["score_is_calibrated"],
                model_name=e["model"]["name"], model_version=e["model"]["version"], features=e.get("segment_quality")))
    for ev in result["important_voice_events"]:
        a.events.append(VoiceEvent(event_id=ev["event_id"], event_type=ev["type"], speaker_id=ev["speaker_id"], start_s=ev["start_time"],
                                   end_s=ev["end_time"], measured_change=ev["measured_change"],
                                   linked_transcript_ids=ev["linked_transcript_segment_ids"]))
    for u in result["uncertain_segments"]:
        a.uncertain.append(UncertainSegment(speaker_id=u["speaker_id"], start_s=u["start_time"], end_s=u["end_time"], reason=u["reason"]))
    db.commit()
    return a.analysis_id


def latest_analysis(db, call_id: str):
    return db.scalars(select(AudioAnalysis).where(AudioAnalysis.call_id == call_id)
                      .order_by(AudioAnalysis.generated_at.desc())).first()
