"""Orchestrates the 19 stages. Submodule B and A fail independently -> status PARTIAL."""
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .aggregate import detect_events, emotion_distribution, link_transcript
from .audio_io import AudioError, load_audio, to_working, validate
from .config import Config
from .emotion import EmotionBackend, run_emotion
from .inputs import CallInputs, SpeakerTurn
from .quality import assess_recording
from .regions import merge_regions
from .segments import build_units
from .vad import energy_vad
from .voice_metrics import compute_voice_metrics

LIMITS = ("Voice-based emotion output is probabilistic and must not be used alone for disciplinary "
          "or employment decisions. Voice measurements describe delivery, not internal state or performance.")


def analyze_call(call_id: str, audio_path: str, inputs: Optional[CallInputs] = None,
                 backend: Optional[EmotionBackend] = None, cfg: Optional[Config] = None,
                 audio_ref: Optional[str] = None) -> Dict:
    cfg, inputs = cfg or Config(), inputs or CallInputs()
    stages: Dict[str, Dict] = {}
    notes: List[str] = []
    t0 = time.time()

    def mark(name, status="ok", detail=None):
        stages[name] = {"status": status, **({"detail": detail} if detail else {})}

    # stages 1-3 (hard failures: nothing can run without valid audio)
    audio, sr = load_audio(audio_path)
    info = validate(audio, sr, cfg)
    chans = to_working(audio, sr, cfg)
    mix = chans["mix"]
    mark("validate_convert")

    # stage 6: VAD (reuse upstream result, fallback only if missing)
    if inputs.speech_regions:
        speech, vad_src = merge_regions(inputs.speech_regions), "upstream"
    else:
        speech, vad_src = energy_vad(mix, cfg.working_sr, cfg), "fallback_energy_vad"
        notes.append("No upstream VAD supplied; crude energy VAD used.")
    mark("vad", detail=vad_src)

    # stage 4
    q = assess_recording(chans, info.sample_rate, cfg, speech)
    noise_power = q.pop("_noise_power")
    passed = q["quality_gate_passed"]
    mark("recording_quality")

    # stage 5: diarization (reuse; degrade gracefully)
    if inputs.turns:
        turns, diar = inputs.turns, True
    else:
        turns = [SpeakerTurn("UNKNOWN", a, b, role="Unknown") for a, b in speech]
        diar = False
        notes.append("Diarization unavailable: speaker-agnostic mode, no per-speaker separation, overlap not detected.")
    mark("diarization", "ok" if diar else "degraded")

    units, clean, spans, uncertain = build_units(turns, speech, cfg)
    mark("segment_builder")

    # submodule B
    try:
        vm = compute_voice_metrics(mix, cfg.working_sr, cfg, clean, spans, speech, inputs.words, units,
                                   info.duration_s, passed)
        mark("voice_quality_B")
    except Exception as e:  # noqa: BLE001
        vm = {"speakers": {s: {} for s in clean}, "pause_events": [], "silence_regions": [], "unit_features": {}}
        mark("voice_quality_B", "failed", f"{type(e).__name__}: {e}")

    # submodule A
    try:
        emo = run_emotion(units, mix, cfg.working_sr, backend, noise_power, passed, cfg)
        mark("emotion_A", "ok" if backend else "disabled")
    except Exception as e:  # noqa: BLE001
        emo = []
        mark("emotion_A", "failed", f"{type(e).__name__}: {e}")
    if backend and any(s["status"] == "model_error" for s in emo):
        stages["emotion_A"]["status"] = "partial"

    for s in emo:
        s["transcript_segment_id"] = link_transcript(s, inputs.transcript_segments)
        s["evidence"]["audio_ref"] = audio_ref or audio_path
    uncertain += [{"start_time": s["start_time"], "end_time": s["end_time"], "speaker_id": s["speaker_id"],
                   "reason": s["status"] if s["status"] != "low_confidence" else "low_confidence"}
                  for s in emo if s["status"] in ("model_error", "skipped_low_quality", "low_confidence")]

    events = detect_events(emo, vm["unit_features"], vm["pause_events"], vm["silence_regions"],
                           inputs.transcript_segments, cfg)

    roles = {t.speaker_id: (t.role, t.role_confidence) for t in reversed(turns)}
    speakers = []
    for spk in sorted(clean):
        segs = [s for s in emo if s["speaker_id"] == spk]
        m = vm["speakers"].get(spk, {})
        speakers.append({"speaker_id": spk, "role": roles[spk][0], "role_confidence": roles[spk][1],
                         "role_source": "diarization_module" if diar else "none",
                         "total_speech_seconds": m.get("total_speech_seconds"),
                         "voice_metrics": {k: v for k, v in m.items() if k != "total_speech_seconds"},
                         "emotion_segments": segs, "emotion_distribution": emotion_distribution(segs)})

    failed = [k for k, v in stages.items() if v["status"] in ("failed", "partial")]
    status = "PARTIAL" if failed or not diar else "COMPLETE"
    return {"schema_version": "1.0", "call_id": call_id, "status": status,
            "sources": {"audio_ref": audio_ref or audio_path, "diarization_job_id": inputs.diarization_job_id,
                        "asr_job_id": inputs.asr_job_id, "vad_source": vad_src},
            "audio_quality": q, "speakers": speakers, "important_voice_events": events,
            "uncertain_segments": uncertain, "stage_status": stages, "notes": notes,
            "analysis_metadata": {
                "models_used": [{"submodule": "A", "name": getattr(backend, "name", None), "version": getattr(backend, "version", None)},
                                {"submodule": "B", "name": "numpy/scipy autocorrelation F0 + frame energy", "version": cfg.analysis_version}],
                "analysis_version": cfg.analysis_version, "audio_duration_s": round(info.duration_s, 2),
                "processing_seconds": round(time.time() - t0, 2),
                "generated_at": datetime.now(timezone.utc).isoformat(), "limitations_notice": LIMITS}}
