"""Stages 1-3: load, validate, convert. The original file is never modified."""
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

from .config import Config


class AudioError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass
class AudioInfo:
    duration_s: float
    sample_rate: int
    channels: int
    peak: float


def _norm(data: np.ndarray) -> np.ndarray:
    if data.dtype == np.uint8:
        return (data.astype(np.float32) - 128.0) / 128.0
    if np.issubdtype(data.dtype, np.integer):
        return data.astype(np.float32) / float(np.iinfo(data.dtype).max + 1)
    return data.astype(np.float32)


def _load_scipy(path: str) -> Tuple[np.ndarray, int]:
    sr, data = wavfile.read(path)
    data = _norm(data)
    if data.ndim == 1:
        data = data[:, None]
    return data.T.copy(), int(sr)


def _load_ffmpeg(path: str) -> Tuple[np.ndarray, int]:
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    try:
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-acodec", "pcm_s16le", tmp.name],
                           capture_output=True)
        if r.returncode != 0:
            raise AudioError("UNSUPPORTED_FORMAT", r.stderr.decode(errors="ignore")[:300])
        return _load_scipy(tmp.name)
    except FileNotFoundError:
        raise AudioError("UNSUPPORTED_FORMAT", "ffmpeg not found on PATH and file is not readable as WAV")
    finally:
        os.unlink(tmp.name)


def load_audio(path: str) -> Tuple[np.ndarray, int]:
    """Return (audio[channels, samples] float32 in [-1, 1], sample_rate)."""
    if not os.path.exists(path):
        raise AudioError("AUDIO_NOT_FOUND", path)
    try:
        import soundfile as sf  # optional but preferred
        data, sr = sf.read(path, dtype="float32", always_2d=True)
        return data.T.copy(), int(sr)
    except ImportError:
        pass
    except Exception:
        pass  # fall through to other readers
    if path.lower().endswith(".wav"):
        try:
            return _load_scipy(path)
        except Exception:
            pass
    return _load_ffmpeg(path)


def validate(audio: np.ndarray, sr: int, cfg: Config) -> AudioInfo:
    if audio.size == 0:
        raise AudioError("INVALID_AUDIO", "empty file")
    if not np.isfinite(audio).all():
        raise AudioError("INVALID_AUDIO", "contains NaN/inf")
    dur = audio.shape[1] / sr
    peak = float(np.max(np.abs(audio)))
    if dur < cfg.min_duration_s:
        raise AudioError("INVALID_AUDIO", f"too short ({dur:.2f}s)")
    if dur > cfg.max_duration_s:
        raise AudioError("INVALID_AUDIO", f"too long ({dur:.0f}s)")
    if peak < 1e-4:
        raise AudioError("INVALID_AUDIO", "digital silence")
    return AudioInfo(dur, sr, audio.shape[0], peak)


def resample(x: np.ndarray, sr: int, target: int) -> np.ndarray:
    if sr == target:
        return x.astype(np.float32)
    g = math.gcd(sr, target)
    return resample_poly(x, target // g, sr // g).astype(np.float32)


def to_working(audio: np.ndarray, sr: int, cfg: Config) -> Dict[str, np.ndarray]:
    """Per-channel 16 kHz mono copies plus the 'mix' used by the models."""
    chans = {f"ch{i}": resample(audio[i], sr, cfg.working_sr) for i in range(audio.shape[0])}
    chans["mix"] = resample(audio.mean(axis=0), sr, cfg.working_sr)
    return chans
