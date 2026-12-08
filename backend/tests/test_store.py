from io import BytesIO
import json

from backend import store


def _use_temporary_store(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(store, "DATA_DIR", data_dir)
    monkeypatch.setattr(store, "DATABASE_PATH", data_dir / "telecaller_audit.sqlite3")
    monkeypatch.setattr(store, "CALLS_DIR", data_dir / "calls")
    monkeypatch.setattr(store, "AUDIO_UPLOAD_DIR", data_dir / "uploads" / "audio")
    monkeypatch.setattr(store, "KNOWLEDGE_UPLOAD_DIR", data_dir / "uploads" / "knowledge")
    monkeypatch.setattr(store, "KNOWLEDGE_INDEX_PATH", data_dir / "knowledge_index.json")


def test_store_imports_legacy_call_json_once(monkeypatch, tmp_path):
    _use_temporary_store(monkeypatch, tmp_path)
    store.CALLS_DIR.mkdir(parents=True)
    store.AUDIO_UPLOAD_DIR.mkdir(parents=True)
    audio_path = store.AUDIO_UPLOAD_DIR / "LEGACY_01.wav"
    audio_path.write_bytes(b"legacy audio bytes")
    legacy_call = {
        "call_id": "LEGACY_01",
        "call_metadata": {"recording_name": "legacy.wav"},
        "audio": {"_local_path": str(audio_path)},
        "transcription": {"segments": [{"text": "வணக்கம்"}]},
    }
    legacy_path = store.CALLS_DIR / "LEGACY_01.json"
    legacy_path.write_text(json.dumps(legacy_call, ensure_ascii=False), encoding="utf-8")

    imported = store.get_call("LEGACY_01")
    assert imported["audio"] == {"storage_name": "LEGACY_01.wav"}
    assert not audio_path.exists()
    materialized = store.materialize_audio("LEGACY_01", tmp_path / "materialized", "LEGACY_01.wav")
    assert materialized is not None
    assert materialized.read_bytes() == b"legacy audio bytes"

    legacy_path.write_text('{"call_id": "LEGACY_01", "stale": true}', encoding="utf-8")
    assert store.get_call("LEGACY_01") == imported


def test_store_saves_and_updates_calls_in_sqlite(monkeypatch, tmp_path):
    _use_temporary_store(monkeypatch, tmp_path)
    call = {
        "call_id": "SQLITE_01",
        "nlp_intelligence": {
            "findings": [{"finding_id": "FINDING_01", "review_status": "pending"}]
        },
        "risk_analysis": {"findings": []},
        "policy_analysis": {"matches": []},
    }

    store.save_call(call)
    assert store.get_call("SQLITE_01") == call
    store.save_call_with_audio(call, "SQLITE_01.wav", BytesIO(b"raw audio bytes"))
    assert store.has_audio("SQLITE_01", "SQLITE_01.wav")
    materialized = store.materialize_audio(
        "SQLITE_01",
        tmp_path / "materialized",
        "SQLITE_01.wav",
    )
    assert materialized is not None
    assert materialized.read_bytes() == b"raw audio bytes"
    assert store.update_finding_review("FINDING_01", "approved") is True
    assert store.get_call("SQLITE_01")["nlp_intelligence"]["findings"][0]["review_status"] == "approved"
    assert store.update_finding_review("MISSING_FINDING", "approved") is False
    assert [item["call_id"] for item in store.list_calls()] == ["SQLITE_01"]
    assert store.delete_call("SQLITE_01") is True
    assert not store.has_audio("SQLITE_01")
