"""SQLite-backed store for call audits and uploaded audio."""
from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, BinaryIO, Dict, Iterator, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATABASE_PATH = DATA_DIR / "telecaller_audit.sqlite3"
CALLS_DIR = DATA_DIR / "calls"
AUDIO_UPLOAD_DIR = DATA_DIR / "uploads" / "audio"
KNOWLEDGE_UPLOAD_DIR = DATA_DIR / "uploads" / "knowledge"
KNOWLEDGE_INDEX_PATH = DATA_DIR / "knowledge_index.json"

_LEGACY_IMPORT_KEY = "legacy_json_imported"
_LEGACY_AUDIO_IMPORT_KEY = "legacy_audio_imported"
_INITIALIZATION_LOCK = threading.Lock()
_INITIALIZED_DATABASES: set[Path] = set()
_LOGGER = logging.getLogger(__name__)


def _initialize_database() -> None:
    database_path = Path(DATABASE_PATH).resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    with _INITIALIZATION_LOCK:
        if database_path in _INITIALIZED_DATABASES:
            return

        connection = sqlite3.connect(str(database_path), timeout=30)
        connection.row_factory = sqlite3.Row
        imported_audio: List[Path] = []
        try:
            connection.execute("PRAGMA busy_timeout = 30000")
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS call_records (
                    call_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at_ns INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS call_audio (
                    audio_id INTEGER PRIMARY KEY,
                    call_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content BLOB NOT NULL,
                    updated_at_ns INTEGER NOT NULL,
                    UNIQUE (call_id, filename)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS store_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

            imported = connection.execute(
                "SELECT 1 FROM store_metadata WHERE key = ?",
                (_LEGACY_IMPORT_KEY,),
            ).fetchone()
            if not imported:
                _import_legacy_calls(connection)
                connection.execute(
                    "INSERT INTO store_metadata (key, value) VALUES (?, ?)",
                    (_LEGACY_IMPORT_KEY, "1"),
                )

            audio_imported = connection.execute(
                "SELECT 1 FROM store_metadata WHERE key = ?",
                (_LEGACY_AUDIO_IMPORT_KEY,),
            ).fetchone()
            if not audio_imported:
                imported_audio = _import_legacy_audio(connection)
                connection.execute(
                    "INSERT INTO store_metadata (key, value) VALUES (?, ?)",
                    (_LEGACY_AUDIO_IMPORT_KEY, "1"),
                )

            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        _INITIALIZED_DATABASES.add(database_path)
        for path in imported_audio:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                _LOGGER.error("Audio was imported but legacy file could not be removed (%s): %s", path, exc)


def _import_legacy_calls(connection: sqlite3.Connection) -> None:
    for path in sorted(CALLS_DIR.glob("*.json")):
        try:
            call_data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            _LOGGER.warning("Unable to import legacy call record %s: %s", path, exc)
            continue

        if not isinstance(call_data, dict) or not call_data.get("call_id"):
            _LOGGER.warning("Skipping legacy call record without a call_id: %s", path)
            continue

        connection.execute(
            """
            INSERT OR IGNORE INTO call_records (call_id, payload_json, updated_at_ns)
            VALUES (?, ?, ?)
            """,
            (
                str(call_data["call_id"]),
                json.dumps(call_data, ensure_ascii=False),
                path.stat().st_mtime_ns,
            ),
        )


def _write_audio_blob(
    connection: sqlite3.Connection,
    call_id: str,
    filename: str,
    source: BinaryIO,
    size: int,
) -> None:
    stored_filename = Path(filename).name
    connection.execute(
        """
        INSERT INTO call_audio (call_id, filename, content, updated_at_ns)
        VALUES (?, ?, zeroblob(?), ?)
        ON CONFLICT(call_id, filename) DO UPDATE SET
            content = excluded.content,
            updated_at_ns = excluded.updated_at_ns
        """,
        (call_id, stored_filename, size, time.time_ns()),
    )
    row = connection.execute(
        "SELECT audio_id FROM call_audio WHERE call_id = ? AND filename = ?",
        (call_id, stored_filename),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"Unable to create audio record for call {call_id}")

    source.seek(0)
    if not hasattr(connection, "blobopen"):
        content = source.read(size + 1)
        if len(content) != size:
            raise OSError(f"Audio stream size changed while storing call {call_id}")
        connection.execute(
            "UPDATE call_audio SET content = ? WHERE call_id = ? AND filename = ?",
            (sqlite3.Binary(content), call_id, stored_filename),
        )
        return

    remaining = size
    with connection.blobopen("call_audio", "content", row["audio_id"], readonly=False) as blob:
        while remaining:
            chunk = source.read(min(1024 * 1024, remaining))
            if not chunk:
                raise OSError(f"Audio stream ended early while storing call {call_id}")
            blob.write(chunk)
            remaining -= len(chunk)
        if source.read(1):
            raise OSError(f"Audio stream changed while storing call {call_id}")


def _import_legacy_audio(connection: sqlite3.Connection) -> List[Path]:
    audio_root = AUDIO_UPLOAD_DIR.resolve()
    imported: List[Path] = []
    for path in sorted(AUDIO_UPLOAD_DIR.iterdir()):
        if not path.is_file() or path.is_symlink() or path.resolve().parent != audio_root:
            continue
        with path.open("rb") as source:
            _write_audio_blob(connection, path.stem, path.name, source, path.stat().st_size)
        imported.append(path)

    rows = connection.execute("SELECT call_id, payload_json FROM call_records").fetchall()
    for row in rows:
        data = json.loads(row["payload_json"])
        audio = data.get("audio")
        if not isinstance(audio, dict):
            continue

        recordings = connection.execute(
            "SELECT filename FROM call_audio WHERE call_id = ? ORDER BY updated_at_ns DESC",
            (row["call_id"],),
        ).fetchall()
        filenames = [recording["filename"] for recording in recordings]
        if not filenames:
            continue

        local_path = audio.get("_local_path")
        local_name = Path(local_path).name if local_path else None
        preferred_name = audio.get("storage_name") or local_name
        selected = preferred_name if preferred_name in filenames else None
        if selected is None:
            recording_ext = Path(data.get("call_metadata", {}).get("recording_name", "")).suffix.lower()
            matching = [name for name in filenames if Path(name).suffix.lower() == recording_ext]
            if matching:
                selected = matching[0]
            elif len(filenames) == 1:
                selected = filenames[0]

        if selected:
            audio.pop("_local_path", None)
            audio["storage_name"] = selected
            connection.execute(
                "UPDATE call_records SET payload_json = ? WHERE call_id = ?",
                (json.dumps(data, ensure_ascii=False), row["call_id"]),
            )

    return imported


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def ensure_dirs() -> None:
    for directory in (CALLS_DIR, AUDIO_UPLOAD_DIR, KNOWLEDGE_UPLOAD_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    _initialize_database()


def _save_call_record(connection: sqlite3.Connection, call_data: Dict[str, Any]) -> None:
    connection.execute(
        """
        INSERT INTO call_records (call_id, payload_json, updated_at_ns)
        VALUES (?, ?, ?)
        ON CONFLICT(call_id) DO UPDATE SET
            payload_json = excluded.payload_json,
            updated_at_ns = excluded.updated_at_ns
        """,
        (
            str(call_data["call_id"]),
            json.dumps(call_data, ensure_ascii=False),
            time.time_ns(),
        ),
    )


def save_call(call_data: Dict[str, Any]) -> None:
    ensure_dirs()
    with _connection() as connection:
        _save_call_record(connection, call_data)


def save_call_with_audio(call_data: Dict[str, Any], filename: str, source: BinaryIO) -> None:
    ensure_dirs()
    call_id = str(call_data["call_id"])
    source.seek(0, 2)
    size = source.tell()
    source.seek(0)
    with _connection() as connection:
        _save_call_record(connection, call_data)
        _write_audio_blob(connection, call_id, filename, source, size)


def get_call(call_id: str) -> Optional[Dict[str, Any]]:
    ensure_dirs()
    with _connection() as connection:
        row = connection.execute(
            "SELECT payload_json FROM call_records WHERE call_id = ?",
            (call_id,),
        ).fetchone()
    return json.loads(row["payload_json"]) if row else None


def has_audio(call_id: str, filename: Optional[str] = None) -> bool:
    ensure_dirs()
    with _connection() as connection:
        if filename:
            row = connection.execute(
                "SELECT 1 FROM call_audio WHERE call_id = ? AND filename = ?",
                (call_id, Path(filename).name),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT 1 FROM call_audio WHERE call_id = ? LIMIT 1",
                (call_id,),
            ).fetchone()
    return row is not None


def materialize_audio(call_id: str, directory: Path, filename: Optional[str] = None) -> Optional[Path]:
    ensure_dirs()
    directory.mkdir(parents=True, exist_ok=True)
    with _connection() as connection:
        if filename:
            row = connection.execute(
                """
                SELECT audio_id, filename FROM call_audio
                WHERE call_id = ? AND filename = ?
                """,
                (call_id, Path(filename).name),
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT audio_id, filename FROM call_audio
                WHERE call_id = ? ORDER BY updated_at_ns DESC LIMIT 1
                """,
                (call_id,),
            ).fetchone()
        if row is None:
            return None

        path = directory / Path(row["filename"]).name
        if not hasattr(connection, "blobopen"):
            content_row = connection.execute(
                "SELECT content FROM call_audio WHERE audio_id = ?",
                (row["audio_id"],),
            ).fetchone()
            path.write_bytes(content_row["content"])
        else:
            with connection.blobopen("call_audio", "content", row["audio_id"], readonly=True) as blob:
                with path.open("wb") as target:
                    while True:
                        chunk = blob.read(1024 * 1024)
                        if not chunk:
                            break
                        target.write(chunk)
    return path


def delete_call(call_id: str) -> bool:
    if not call_id or any(not (char.isalnum() or char in "-_") for char in call_id):
        raise ValueError("Invalid call ID")

    ensure_dirs()
    audio_root = AUDIO_UPLOAD_DIR.resolve()
    with _connection() as connection:
        row = connection.execute(
            "SELECT payload_json FROM call_records WHERE call_id = ?",
            (call_id,),
        ).fetchone()
        if not row:
            return False

        call_data = json.loads(row["payload_json"])
        audio_paths = set(AUDIO_UPLOAD_DIR.glob(f"{call_id}.*"))
        local_path = call_data.get("audio", {}).get("_local_path")
        if local_path:
            resolved_path = Path(local_path).resolve()
            if resolved_path.parent == audio_root:
                audio_paths.add(resolved_path)

        for audio_path in audio_paths:
            if audio_path.is_file() and audio_path.resolve().parent == audio_root:
                audio_path.unlink()

        legacy_path = CALLS_DIR / f"{call_id}.json"
        if legacy_path.is_file():
            legacy_path.unlink()

        connection.execute("DELETE FROM call_audio WHERE call_id = ?", (call_id,))
        connection.execute("DELETE FROM call_records WHERE call_id = ?", (call_id,))
        return True


def list_calls() -> List[Dict[str, Any]]:
    ensure_dirs()
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT payload_json FROM call_records
            ORDER BY updated_at_ns DESC, call_id
            """
        ).fetchall()
    return [json.loads(row["payload_json"]) for row in rows]


def update_finding_review(finding_id: str, review_status: str) -> bool:
    ensure_dirs()
    with _connection() as connection:
        rows = connection.execute(
            "SELECT call_id, payload_json FROM call_records ORDER BY updated_at_ns DESC, call_id"
        ).fetchall()
        for row in rows:
            data = json.loads(row["payload_json"])
            changed = False
            for section in ("nlp_intelligence", "risk_analysis"):
                for finding in data.get(section, {}).get("findings", []):
                    if finding.get("finding_id") == finding_id:
                        finding["review_status"] = review_status
                        changed = True
            for match in data.get("policy_analysis", {}).get("matches", []):
                if match.get("finding_id") == finding_id:
                    match["review_status"] = review_status
                    changed = True
            if changed:
                connection.execute(
                    "UPDATE call_records SET payload_json = ?, updated_at_ns = ? WHERE call_id = ?",
                    (json.dumps(data, ensure_ascii=False), time.time_ns(), row["call_id"]),
                )
                return True
    return False


def load_knowledge_index() -> Dict[str, Any]:
    ensure_dirs()
    if not KNOWLEDGE_INDEX_PATH.exists():
        return {"documents": []}
    with KNOWLEDGE_INDEX_PATH.open(encoding="utf-8") as index_file:
        return json.load(index_file)


def save_knowledge_index(index: Dict[str, Any]) -> None:
    ensure_dirs()
    KNOWLEDGE_INDEX_PATH.write_text(
        json.dumps(index, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
