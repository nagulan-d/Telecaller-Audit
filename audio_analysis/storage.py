"""Integration points with the rest of your system. Replace the bodies, keep the signatures."""
import os
from .inputs import CallInputs, load_inputs_json

AUDIO_BASE_DIR = os.getenv("AUDIO_BASE_DIR", "./recordings")
INPUTS_DIR = os.getenv("INPUTS_DIR", "./upstream_outputs")


def resolve_audio(audio_ref: str) -> str:
    """'storage://recordings/CALL_001.wav' -> local path. Blocks path traversal. Swap in S3/Blob/NAS here;
    download to a temp file, never copy into a second permanent store."""
    rel = audio_ref.replace("storage://", "", 1).lstrip("/\\")
    base = os.path.realpath(AUDIO_BASE_DIR)
    path = os.path.realpath(os.path.join(base, rel))
    if not path.startswith(base + os.sep):
        raise PermissionError("audio_ref escapes storage root")
    return path


def fetch_inputs(call_id: str, diarization_job_id=None, asr_job_id=None) -> CallInputs:
    """TODO: replace with reads from your diarization / VAD / ASR tables or services.
    Default: {INPUTS_DIR}/{call_id}.json in the format documented in inputs.load_inputs_json.
    Missing file => CallInputs() => pipeline runs degraded (fallback VAD, speaker-agnostic)."""
    p = os.path.join(INPUTS_DIR, f"{call_id}.json")
    return load_inputs_json(p) if os.path.exists(p) else CallInputs()
