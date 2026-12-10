import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from backend import result_cache
from backend.adapters import asr_adapter, audio_adapter, diarization_adapter


def _configure_kili(monkeypatch, tmp_path):
    monkeypatch.setattr(result_cache, "CACHE_ROOT", tmp_path / "cache")
    model_dir = tmp_path / "onnx"
    model_dir.mkdir()
    for name in asr_adapter.KILI_MODEL_FILES:
        (model_dir / name).touch()
    monkeypatch.setattr(asr_adapter, "_kili_available", lambda: True)
    monkeypatch.setattr(asr_adapter, "_onnx_dir", lambda: model_dir)
    monkeypatch.setattr(asr_adapter, "_missing_runtime_dependencies", lambda: [])
    return model_dir


def test_parakeet_kili_returns_timestamped_utterances(monkeypatch, tmp_path):
    model_dir = _configure_kili(monkeypatch, tmp_path)
    recording = tmp_path / "call.wav"
    recording.touch()

    def run(command, **kwargs):
        assert command[1] == "-c"
        assert 'precision="fp32"' in command[2]
        assert command[-2:] == [str(model_dir), str(recording)]
        assert kwargs["cwd"] == asr_adapter.ASR_DIR
        assert kwargs["check"] is True
        return SimpleNamespace(
            stdout=json.dumps({
                "text": "hello there thanks",
                "words": [["hello", 0.25, 0.5], ["there", 0.6, 0.9], ["thanks", 1.8, 2.1]],
            }),
            stderr="",
        )

    monkeypatch.setattr(asr_adapter.subprocess, "run", run)

    result = asr_adapter.transcribe_audio(recording)

    assert result["status"] == "completed"
    assert result["model"] == "parakeet-tamil-kili"
    assert [segment["text"] for segment in result["segments"]] == ["hello there", "thanks"]
    assert result["segments"][0]["start"] == 0.25
    assert result["segments"][0]["end"] == 0.9
    assert result["segments"][0]["speaker_id"] == "UNKNOWN"
    assert result["segments"][0]["confidence"] is None


def test_parakeet_kili_failure_does_not_fall_back_to_another_model(monkeypatch, tmp_path):
    _configure_kili(monkeypatch, tmp_path)
    recording = tmp_path / "call.wav"
    recording.touch()

    def run(command, **_kwargs):
        raise subprocess.CalledProcessError(1, command, stderr="ONNX model failed")

    monkeypatch.setattr(asr_adapter.subprocess, "run", run)

    result = asr_adapter.transcribe_audio(recording)

    assert result["status"] == "failed"
    assert result["model"] == "parakeet-tamil-kili"
    assert "ONNX model failed" in result["detail"]
    assert result["segments"] == []


def test_parakeet_kili_empty_transcript_fails(monkeypatch, tmp_path):
    _configure_kili(monkeypatch, tmp_path)
    recording = tmp_path / "call.wav"
    recording.touch()
    monkeypatch.setattr(
        asr_adapter.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout='{"text": "", "words": []}',
            stderr="",
        ),
    )

    result = asr_adapter.transcribe_audio(recording)

    assert result["status"] == "failed"
    assert result["segments"] == []
    assert "did not produce transcript words" in result["detail"]


def test_parakeet_kili_is_required_and_no_fallback_is_available(monkeypatch):
    monkeypatch.setattr(asr_adapter, "_kili_available", lambda: False)
    monkeypatch.setattr(asr_adapter, "_onnx_dir", lambda: None)
    monkeypatch.setattr(asr_adapter, "_missing_runtime_dependencies", lambda: [])
    monkeypatch.setattr(
        asr_adapter.subprocess,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("unexpected inference")),
    )

    result = asr_adapter.transcribe_audio(Path("missing.wav"))

    assert result["status"] == "not_connected"
    assert result["model"] == "parakeet-tamil-kili"
    assert "Kili ONNX runtime not found" in result["detail"]


def test_parakeet_kili_reuses_results_for_identical_audio(monkeypatch, tmp_path):
    model_dir = _configure_kili(monkeypatch, tmp_path)
    recording = tmp_path / "call.wav"
    recording.write_bytes(b"same audio")
    expected = {
        "status": "completed",
        "model": asr_adapter.MODEL_NAME,
        "language": "ta-en",
        "segments": [{"segment_id": "seg_1", "speaker_id": "UNKNOWN", "start": 0.0, "end": 1.0, "text": "hello"}],
        "detail": None,
    }
    fingerprint = result_cache.file_fingerprint(recording)
    result_cache.save_result("asr", asr_adapter.cache_model_key(), fingerprint, expected)
    monkeypatch.setattr(
        asr_adapter.subprocess,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("ASR should be skipped on a cache hit")),
    )

    result = asr_adapter.transcribe_audio(recording)

    assert result == expected


def test_cached_pyannote_model_is_found_without_a_token(monkeypatch, tmp_path):
    snapshot = tmp_path / "hub" / "models--pyannote--speaker-diarization-community-1" / "snapshots" / "local"
    (snapshot / "segmentation").mkdir(parents=True)
    (snapshot / "embedding").mkdir()
    (snapshot / "config.yaml").write_text("pipeline: test", encoding="utf-8")
    (snapshot / "segmentation" / "pytorch_model.bin").touch()
    (snapshot / "embedding" / "pytorch_model.bin").touch()
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(diarization_adapter, "_pyannote_available", lambda: True)

    assert diarization_adapter._cached_model_path() == snapshot
    assert diarization_adapter.get_status()["status"] == "idle"


def test_diarization_reuses_results_for_identical_audio(monkeypatch, tmp_path):
    monkeypatch.setattr(result_cache, "CACHE_ROOT", tmp_path / "cache")
    monkeypatch.setattr(diarization_adapter, "cache_model_key", lambda *_args: "pyannote:test")
    recording = tmp_path / "call.wav"
    recording.write_bytes(b"same audio")
    expected = {
        "status": "completed",
        "model": diarization_adapter.MODEL_ID,
        "speakers": [
            {"speaker_id": "SPEAKER_00", "role": "customer", "speaking_seconds": 1.0, "turns": 1},
            {"speaker_id": "SPEAKER_01", "role": "telecaller", "speaking_seconds": 1.0, "turns": 1},
        ],
        "segments": [
            {"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"},
            {"start": 1.0, "end": 2.0, "speaker": "SPEAKER_01"},
        ],
    }
    fingerprint = result_cache.file_fingerprint(recording)
    result_cache.save_result(
        "diarization",
        "pyannote:test",
        fingerprint,
        {
            **expected,
            "speakers": [
                {**expected["speakers"][0], "role": "telecaller"},
                {**expected["speakers"][1], "role": "customer"},
            ],
        },
    )
    monkeypatch.setattr(
        diarization_adapter,
        "_pyannote_available",
        lambda: (_ for _ in ()).throw(AssertionError("Pyannote should be skipped on a cache hit")),
    )

    result = diarization_adapter.diarize_audio(recording)

    assert result == expected


def test_diarization_reuses_results_only_for_identical_audio(monkeypatch, tmp_path):
    source = tmp_path / "second_call.wav"
    result_file = tmp_path / "diarization.json"
    source.touch()
    result_file.write_text(
        json.dumps({
            "model": diarization_adapter.MODEL_ID,
            "audio_file": source.name,
            "segments": [
                {"start": 0.0, "end": 1.0, "duration": 1.0, "speaker": "SPEAKER_00"},
                {"start": 1.0, "end": 2.0, "duration": 1.0, "speaker": "SPEAKER_01"},
            ],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(diarization_adapter, "CACHED_AUDIO_PATH", source)
    monkeypatch.setattr(diarization_adapter, "CACHED_RESULT_PATH", result_file)
    monkeypatch.setattr(diarization_adapter, "_pcm_fingerprint", lambda _path: "same-audio")

    result = diarization_adapter.diarize_audio(tmp_path / "uploaded.mpeg")

    assert result["status"] == "completed"
    assert [(speaker["speaker_id"], speaker["role"]) for speaker in result["speakers"]] == [
        ("SPEAKER_00", "customer"),
        ("SPEAKER_01", "telecaller"),
    ]
    assert result["segments"][0]["speaker"] == "SPEAKER_00"
    monkeypatch.setattr(
        diarization_adapter,
        "_pcm_fingerprint",
        lambda path: "same-audio" if path == source else "different-audio",
    )
    assert diarization_adapter._matching_cached_result(tmp_path / "different.mpeg") is None


def test_audio_analysis_maps_asr_segments_to_its_contract(monkeypatch, tmp_path):
    from audio_analysis import pipeline

    def analyze_call(*, call_id, audio_path, inputs, backend, audio_ref):
        assert call_id == "CALL_1"
        assert audio_path == str(tmp_path / "call.wav")
        assert inputs.transcript_segments[0].segment_id == "seg_1"
        assert inputs.transcript_segments[0].speaker_id == "SPEAKER_00"
        assert inputs.turns[0].role == "Agent"
        assert audio_ref == "/api/audio/CALL_1"
        return {"status": "COMPLETE"}

    monkeypatch.setattr(pipeline, "analyze_call", analyze_call)

    result = audio_adapter.run_audio_analysis(
        call_id="CALL_1",
        audio_path=tmp_path / "call.wav",
        diarization_segments=[{"speaker": "SPEAKER_00", "start": 0.0, "end": 1.0}],
        transcript_segments=[{
            "segment_id": "seg_1",
            "speaker_id": "SPEAKER_00",
            "start": 0.0,
            "end": 1.0,
            "text": "spoken text is consumed by NLP",
        }],
        audio_ref="/api/audio/CALL_1",
    )

    assert result["status"] == "COMPLETE"


def test_call_audio_resolves_stale_persisted_path(monkeypatch, tmp_path):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    recording = audio_dir / "CALL_1.mpeg"
    recording.write_bytes(b"recording")
    call = {
        "call_id": "CALL_1",
        "audio": {"_local_path": r"E:\old-machine\CALL_1.mpeg"},
        "call_metadata": {"recording_name": "CALL_1.mpeg"},
    }
    monkeypatch.setattr("backend.main.store.AUDIO_UPLOAD_DIR", audio_dir)
    monkeypatch.setattr("backend.main.store.save_call", lambda _call: None)

    from backend.main import _materialized_call_audio

    with _materialized_call_audio(call) as materialized:
        assert materialized is not None
        assert materialized.read_bytes() == recording.read_bytes()
        assert materialized != recording
    assert not materialized.exists()
