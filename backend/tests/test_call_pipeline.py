import asyncio
from io import BytesIO
import subprocess
import queue
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend import result_cache
from backend import main
from backend.adapters import asr_adapter, diarization_adapter, nlp_adapter


def _call_data():
    return {
        "call_id": "TEST_CALL",
        "audio": {},
        "call_metadata": {},
        "transcription": {"status": "queued", "segments": []},
        "diarization": {"status": "queued", "speakers": []},
        "nlp_intelligence": {"status": "queued", "findings": []},
        "policy_analysis": {"status": "queued", "matches": []},
        "quality_evaluation": {"status": "queued", "overall": None, "criteria": [], "review_status": "pending"},
        "risk_analysis": {"status": "queued", "findings": []},
        "processing_status": {
            key: "queued"
            for key in ("nlp", "asr", "diarization", "audio", "rag", "quality", "risk", "summary", "performance")
        },
    }


def _mock_audio_pipeline(monkeypatch):
    monkeypatch.setattr(
        main.diarization_adapter,
        "diarize_audio",
        lambda _: {"status": "not_connected", "speakers": [], "segments": [], "detail": "diarization unavailable"},
    )
    monkeypatch.setattr(
        main.asr_adapter,
        "transcribe_audio",
        lambda *_args, **_kwargs: {"status": "not_connected", "segments": [], "detail": "ASR unavailable"},
    )
    monkeypatch.setattr(
        main.audio_adapter,
        "run_audio_analysis",
        lambda **_kwargs: {"status": "PARTIAL", "analysis_metadata": {"audio_duration_s": 1.0}},
    )


def _touch_recording(tmp_path, name):
    path = tmp_path / name
    path.touch()
    return path


def test_upload_endpoint_saves_audio_and_schedules_pipeline(monkeypatch, tmp_path):
    audio_dir = tmp_path / "uploads"
    audio_dir.mkdir()
    saved_calls = []
    saved_audio = []
    enqueue = Mock()
    monkeypatch.setattr(main.store, "ensure_dirs", lambda: None)
    monkeypatch.setattr(main.store, "AUDIO_UPLOAD_DIR", audio_dir)
    monkeypatch.setattr(
        main.store,
        "save_call_with_audio",
        lambda call, filename, source: (
            saved_calls.append(call),
            saved_audio.append((filename, source.read())),
        ),
    )
    monkeypatch.setattr(main, "_enqueue_uploaded_call_pipeline", enqueue)

    response = TestClient(main.app).post(
        "/api/calls",
        data={"call_id": "UPLOAD_TEST_01", "telecaller": "Agent", "customer": "Customer"},
        files={"file": ("sample.wav", b"test audio data", "audio/wav")},
    )

    assert response.status_code == 202
    assert response.json()["call_id"] == "UPLOAD_TEST_01"
    assert saved_audio == [("UPLOAD_TEST_01.wav", b"test audio data")]
    assert saved_calls[0]["audio"]["storage_name"] == "UPLOAD_TEST_01.wav"
    assert "_local_path" not in saved_calls[0]["audio"]
    assert saved_calls[0]["processing_status"]["asr"] == "queued"
    enqueue.assert_called_once()


def test_upload_stores_audio_blob_and_serves_it_without_persistent_file(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(main.store, "DATABASE_PATH", data_dir / "telecaller_audit.sqlite3")
    monkeypatch.setattr(main.store, "CALLS_DIR", data_dir / "calls")
    monkeypatch.setattr(main.store, "AUDIO_UPLOAD_DIR", data_dir / "uploads" / "audio")
    monkeypatch.setattr(main.store, "KNOWLEDGE_UPLOAD_DIR", data_dir / "uploads" / "knowledge")
    monkeypatch.setattr(main.store, "KNOWLEDGE_INDEX_PATH", data_dir / "knowledge_index.json")
    monkeypatch.setattr(main, "_enqueue_uploaded_call_pipeline", Mock())
    recording = b"raw sqlite audio payload"

    with TestClient(main.app) as client:
        response = client.post(
            "/api/calls",
            data={"call_id": "SQLITE_AUDIO_TEST", "telecaller": "Agent", "customer": "Customer"},
            files={"file": ("sample.wav", recording, "audio/wav")},
        )

        assert response.status_code == 202
        assert main.store.has_audio("SQLITE_AUDIO_TEST", "SQLITE_AUDIO_TEST.wav")
        assert list(main.store.AUDIO_UPLOAD_DIR.iterdir()) == []
        audio_response = client.get("/api/audio/SQLITE_AUDIO_TEST")
        assert audio_response.status_code == 200
        assert audio_response.content == recording


def test_delete_call_removes_completed_call_and_uploaded_audio(monkeypatch, tmp_path):
    calls_dir = tmp_path / "calls"
    audio_dir = tmp_path / "audio"
    playback_dir = tmp_path / "playback"
    calls_dir.mkdir()
    audio_dir.mkdir()
    monkeypatch.setattr(main.store, "CALLS_DIR", calls_dir)
    monkeypatch.setattr(main.store, "AUDIO_UPLOAD_DIR", audio_dir)
    monkeypatch.setattr(main.store, "DATABASE_PATH", tmp_path / "calls.sqlite3")
    monkeypatch.setattr(main, "AUDIO_PLAYBACK_CACHE_DIR", playback_dir)
    call_id = "DELETE_CALL_TEST"
    playback_dir.mkdir()
    playback_cache = playback_dir / f"{call_id}-cache.mp3"
    playback_cache.write_bytes(b"playback cache")
    call = _call_data()
    call["call_id"] = call_id
    call["audio"] = {"storage_name": f"{call_id}.m4a"}
    call["processing_status"] = {key: "completed" for key in call["processing_status"]}
    main.store.save_call_with_audio(call, f"{call_id}.m4a", BytesIO(b"recording"))

    response = TestClient(main.app).delete(f"/api/calls/{call_id}")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "call_id": call_id}
    assert not (calls_dir / f"{call_id}.json").exists()
    assert main.store.get_call(call_id) is None
    assert not main.store.has_audio(call_id)
    assert not playback_cache.exists()
    assert TestClient(main.app).get(f"/api/calls/{call_id}").status_code == 404


def test_delete_call_returns_not_found_for_missing_call():
    response = TestClient(main.app).delete("/api/calls/MISSING_DELETE_TEST")

    assert response.status_code == 404


def test_delete_call_rejects_a_call_still_processing(monkeypatch, tmp_path):
    calls_dir = tmp_path / "calls"
    audio_dir = tmp_path / "audio"
    calls_dir.mkdir()
    audio_dir.mkdir()
    monkeypatch.setattr(main.store, "CALLS_DIR", calls_dir)
    monkeypatch.setattr(main.store, "AUDIO_UPLOAD_DIR", audio_dir)
    monkeypatch.setattr(main.store, "DATABASE_PATH", tmp_path / "calls.sqlite3")
    call_id = "ACTIVE_CALL_TEST"
    call = _call_data()
    call["call_id"] = call_id
    call["audio"] = {"storage_name": f"{call_id}.wav"}
    main.store.save_call_with_audio(call, f"{call_id}.wav", BytesIO(b"recording"))

    response = TestClient(main.app).delete(f"/api/calls/{call_id}")

    assert response.status_code == 409
    assert main.store.get_call(call_id) is not None
    assert main.store.has_audio(call_id, f"{call_id}.wav")


def test_pipeline_marks_text_stages_idle_when_asr_has_no_transcript(monkeypatch, tmp_path):
    call = _call_data()
    _mock_audio_pipeline(monkeypatch)
    monkeypatch.setattr(main.store, "get_call", lambda _: call)
    monkeypatch.setattr(main.store, "save_call", lambda _: None)
    monkeypatch.setattr(main.rag_adapter, "get_ingested_policy_rules", lambda: [])
    run_nlp = Mock(side_effect=AssertionError("NLP must not run without text"))
    monkeypatch.setattr(main.nlp_adapter, "run_nlp_audit", run_nlp)

    recording = _touch_recording(tmp_path, "test.ogg")
    main._process_call_pipeline("TEST_CALL", recording, "test.ogg", "Agent", "Customer", None, None, None)

    for key in ("nlp", "rag", "quality", "risk", "summary", "performance"):
        assert call["processing_status"][key] == "idle"
    assert call["transcription"]["status"] == "not_connected"
    assert call["transcription"]["detail"] == "ASR unavailable"
    assert call["diarization"]["detail"] == "diarization unavailable"
    assert call["nlp_intelligence"]["status"] == "idle"
    assert call["quality_evaluation"]["status"] == "idle"
    assert any("Text analysis skipped" in note for note in call["notes"])
    run_nlp.assert_not_called()


def test_pipeline_marks_empty_completed_asr_result_failed(monkeypatch, tmp_path):
    call = _call_data()
    _mock_audio_pipeline(monkeypatch)
    monkeypatch.setattr(main.store, "get_call", lambda _: call)
    monkeypatch.setattr(main.store, "save_call", lambda _: None)
    monkeypatch.setattr(
        main.asr_adapter,
        "transcribe_audio",
        lambda *_args, **_kwargs: {"status": "completed", "segments": []},
    )
    monkeypatch.setattr(main.nlp_adapter, "run_nlp_audit", Mock(side_effect=AssertionError("NLP must not run")))

    recording = _touch_recording(tmp_path, "test.ogg")
    main._process_call_pipeline("TEST_CALL", recording, "test.ogg", "Agent", "Customer", None, None, None)

    assert call["transcription"]["status"] == "failed"
    assert call["processing_status"]["asr"] == "failed"
    assert "without producing transcript segments" in call["transcription"]["detail"]
    assert any("Text analysis skipped" in note for note in call["notes"])


def test_pipeline_runner_marks_unhandled_errors_failed(monkeypatch, tmp_path):
    call = _call_data()
    audio_path = tmp_path / "test.ogg"
    audio_path.touch()
    monkeypatch.setattr(main.store, "get_call", lambda _: call)
    monkeypatch.setattr(main.store, "save_call", lambda _: None)
    monkeypatch.setattr(main, "_run_call_pipeline", Mock(side_effect=RuntimeError("unexpected failure")))

    main._process_call_pipeline("TEST_CALL", audio_path, "test.ogg", "Agent", "Customer", None, None, None)

    assert all(status == "failed" for status in call["processing_status"].values())
    assert call["transcription"]["status"] == "failed"
    assert any("RuntimeError: unexpected failure" in note for note in call["notes"])


def test_startup_recovery_resumes_calls_left_processing(monkeypatch, tmp_path):
    call = _call_data()
    call["telecaller"] = {"name": "Agent"}
    call["customer"] = {"ref": "Customer"}
    call["call_metadata"] = {
        "recording_name": "recording.ogg",
        "telecaller_name": "Agent",
        "customer_ref": "Customer",
        "language": "ta",
        "campaign": "support",
    }
    audio_path = tmp_path / "recording.ogg"
    monkeypatch.setattr(main.store, "list_calls", lambda: [call])
    monkeypatch.setattr(main, "_create_audio_temp_file", lambda _call: (audio_path, None))
    enqueue = Mock()
    monkeypatch.setattr(main, "_enqueue_call_pipeline", enqueue)

    main._resume_interrupted_calls()

    enqueue.assert_called_once_with(
        1, "TEST_CALL", None, "recording.ogg", "Agent", "Customer", "support", "ta", None,
    )


def test_fresh_uploads_are_prioritized_over_recovery(monkeypatch):
    monkeypatch.setattr(main, "_PIPELINE_QUEUE", queue.PriorityQueue())
    monkeypatch.setattr(main, "_PIPELINE_PENDING_IDS", set())
    import threading

    monkeypatch.setattr(main, "_PIPELINE_PENDING_LOCK", threading.Lock())
    main._enqueue_call_pipeline(1, "RECOVERED_CALL")
    main._enqueue_call_pipeline(0, "NEW_CALL")

    _, _, args = main._PIPELINE_QUEUE.get_nowait()

    assert args[0] == "NEW_CALL"


def test_recovery_seeds_exact_audio_results_from_completed_calls(monkeypatch, tmp_path):
    monkeypatch.setattr(result_cache, "CACHE_ROOT", tmp_path / "cache")
    recording = tmp_path / "recording.wav"
    recording.write_bytes(b"same long recording")
    fingerprint = result_cache.file_fingerprint(recording)
    completed = {
        "call_id": "COMPLETED_CALL",
        "audio": {"_local_path": str(recording)},
        "call_metadata": {"recording_name": recording.name},
        "transcription": {
            "status": "completed",
            "model": asr_adapter.MODEL_NAME,
            "language": "ta-en",
            "segments": [{"segment_id": "seg_1", "speaker_id": "SPEAKER_00", "start": 0.0, "end": 1.0, "text": "hello"}],
        },
        "diarization": {
            "status": "completed",
            "model": diarization_adapter.MODEL_ID,
            "speakers": [{"speaker_id": "SPEAKER_00", "role": "telecaller"}],
            "segments": [{"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"}],
        },
        "processing_status": {key: "completed" for key in ("asr", "diarization")},
    }
    pending = {
        "call_id": "PENDING_CALL",
        "audio": {"_local_path": str(recording)},
        "call_metadata": {"recording_name": recording.name},
        "processing_status": {"asr": "processing", "diarization": "queued"},
    }

    main._seed_completed_audio_caches([pending, completed])

    cached_asr = result_cache.load_result("asr", asr_adapter.cache_model_key(), fingerprint)
    cached_diarization = result_cache.load_result(
        "diarization", diarization_adapter.cache_model_key(), fingerprint,
    )
    assert cached_asr["segments"][0]["speaker_id"] == "UNKNOWN"
    assert cached_diarization == completed["diarization"]


def test_upload_seeds_cache_from_matching_completed_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(result_cache, "CACHE_ROOT", tmp_path / "cache")
    monkeypatch.setattr(asr_adapter, "cache_model_key", lambda: "parakeet:test")
    monkeypatch.setattr(diarization_adapter, "cache_model_key", lambda *_args: "pyannote:test")
    monkeypatch.setattr(main.rag_adapter, "get_ingested_policy_rules", lambda: [])
    monkeypatch.setattr(
        nlp_adapter,
        "_get_auditor",
        lambda: (_ for _ in ()).throw(AssertionError("NLP cache should avoid model inference")),
    )
    upload = tmp_path / "new.wav"
    previous = tmp_path / "previous.wav"
    upload.write_bytes(b"identical recording")
    previous.write_bytes(b"identical recording")
    completed = {
        "call_id": "PREVIOUS_CALL",
        "audio": {"_local_path": str(previous)},
        "call_metadata": {"recording_name": previous.name},
        "transcription": {
            "status": "completed",
            "model": asr_adapter.MODEL_NAME,
            "segments": [{"segment_id": "seg_1", "speaker_id": "SPEAKER_00", "text": "hello"}],
        },
        "diarization": {"status": "completed", "model": diarization_adapter.MODEL_ID, "segments": []},
        "nlp_intelligence": {
            "status": "completed",
            "findings": [{
                "finding_id": "PREVIOUS_CALL_sentiment",
                "category": "sentiment",
                "result": "positive",
                "review_status": "approved",
            }],
        },
        "policy_analysis": {
            "status": "completed",
            "matches": [{"finding_id": "PREVIOUS_CALL_pol", "status": "followed", "review_status": "rejected"}],
        },
        "quality_evaluation": {"status": "completed", "overall": 90, "criteria": [], "review_status": "pending"},
        "risk_analysis": {"status": "completed", "findings": []},
        "call_summary": {"short": "previous summary"},
        "performance_insights": {"strengths": [], "improvements": []},
    }

    main._seed_audio_cache_for_upload(upload, [completed], "NEW_CALL")

    fingerprint = result_cache.file_fingerprint(upload)
    cached_asr = result_cache.load_result("asr", "parakeet:test", fingerprint)
    cached_diarization = result_cache.load_result("diarization", "pyannote:test", fingerprint)
    assert cached_asr["segments"][0]["speaker_id"] == "UNKNOWN"
    assert cached_diarization == completed["diarization"]

    transcript = "Agent: hello"
    nlp_fingerprint = nlp_adapter._result_fingerprint(transcript, nlp_adapter._effective_policies([]))
    cached_nlp = result_cache.load_result("nlp", nlp_adapter.NLP_CACHE_MODEL, nlp_fingerprint)
    assert cached_nlp is not None
    result = nlp_adapter.run_nlp_audit("NEW_CALL", transcript)
    assert result["findings"][0]["finding_id"].startswith("NEW_CALL_sentiment_")
    assert result["findings"][0]["review_status"] == "pending"
    assert result["policy_matches"][0]["finding_id"].startswith("NEW_CALL_pol_")
    assert result["policy_matches"][0]["review_status"] == "pending"


def test_pipeline_marks_downstream_stages_failed_when_nlp_raises(monkeypatch, tmp_path):
    call = _call_data()
    _mock_audio_pipeline(monkeypatch)
    monkeypatch.setattr(main.store, "get_call", lambda _: call)
    monkeypatch.setattr(main.store, "save_call", lambda _: None)
    monkeypatch.setattr(main.rag_adapter, "get_ingested_policy_rules", lambda: [])

    def fail_audit(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(main.nlp_adapter, "run_nlp_audit", fail_audit)
    transcript = "Agent: Hello.\nCustomer: I need help."

    recording = _touch_recording(tmp_path, "test.ogg")
    main._process_call_pipeline("TEST_CALL", recording, "test.ogg", "Agent", "Customer", None, None, transcript)

    for key in ("nlp", "rag", "quality", "risk", "summary", "performance"):
        assert call["processing_status"][key] == "failed"
    assert call["nlp_intelligence"]["detail"] == "RuntimeError: model unavailable"
    assert call["quality_evaluation"]["status"] == "failed"
    assert any("Transcript analysis failed" in note for note in call["notes"])


def test_pipeline_persists_diarization_turns_and_speaker_aligned_transcript(monkeypatch, tmp_path):
    call = _call_data()
    call["notes"] = ["Audio analysis error: stale failure", "Text analysis skipped: no old transcript"]
    segment = {"segment_id": "seg_1", "start": 0.0, "end": 1.0, "text": "hello", "speaker_id": "UNKNOWN"}
    diarization_segment = {"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"}
    monkeypatch.setattr(main.store, "get_call", lambda _: call)
    monkeypatch.setattr(main.store, "save_call", lambda _: None)
    monkeypatch.setattr(
        main.diarization_adapter,
        "diarize_audio",
        lambda _: {
            "status": "completed",
            "speakers": [{"speaker_id": "SPEAKER_00", "role": "telecaller", "speaking_seconds": 1.0, "turns": 1}],
            "segments": [diarization_segment],
        },
    )
    monkeypatch.setattr(
        main.asr_adapter,
        "transcribe_audio",
        lambda *_args, **_kwargs: {"status": "completed", "segments": [segment]},
    )
    monkeypatch.setattr(
        main.audio_adapter,
        "run_audio_analysis",
        lambda **_kwargs: {"status": "PARTIAL", "analysis_metadata": {"audio_duration_s": 1.0}},
    )
    monkeypatch.setattr(main.rag_adapter, "get_ingested_policy_rules", lambda: [])
    monkeypatch.setattr(main.nlp_adapter, "run_nlp_audit", Mock(side_effect=RuntimeError("test failure")))

    recording = _touch_recording(tmp_path, "test.wav")
    main._process_call_pipeline("TEST_CALL", recording, "test.wav", "Agent", "Customer", None, "auto", None)

    assert call["diarization"]["segments"] == [diarization_segment]
    assert call["transcription"]["segments"][0]["speaker_id"] == "SPEAKER_00"
    assert not any(note.startswith(("Audio analysis error:", "Text analysis skipped:")) for note in call["notes"])


def test_aggregate_status_does_not_call_partial_pipeline_completed():
    assert main._aggregate_status(["completed", "not_connected", "partial"]) == "partial"
    assert main._aggregate_status(["completed", "idle"]) == "completed"
    assert main._aggregate_status(["queued", "completed"]) == "processing"
    assert main._aggregate_status(["idle", "not_connected"]) == "not_connected"


def test_ogg_playback_is_converted_and_cached_as_mp3(monkeypatch, tmp_path):
    source = tmp_path / "recording.ogg"
    source.write_bytes(b"OggS")
    cache = tmp_path / "cache"
    monkeypatch.setattr(main, "AUDIO_PLAYBACK_CACHE_DIR", cache)
    monkeypatch.setattr(
        main.store,
        "get_call",
        lambda _: {"audio": {"_local_path": str(source)}},
    )

    def convert(command, **_kwargs):
        Path(command[-1]).write_bytes(b"mp3")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    run_ffmpeg = Mock(side_effect=convert)
    monkeypatch.setattr(main.subprocess, "run", run_ffmpeg)

    first = main.get_audio_playback("TEST_CALL")
    second = main.get_audio_playback("TEST_CALL")

    assert first.media_type == second.media_type == "audio/mpeg"
    assert Path(first.path).read_bytes() == Path(second.path).read_bytes() == b"mp3"
    assert run_ffmpeg.call_count == 2
    asyncio.run(first.background())
    asyncio.run(second.background())
