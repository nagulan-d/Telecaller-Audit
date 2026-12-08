"""Stage 4 + 11: RECORDING quality (a property of the line, not of the speaker).
SNR here is an ESTIMATE from frame energies, not a calibrated measurement."""
from typing import Dict, List, Optional

import numpy as np
from scipy.signal import welch

from .config import Config
from .regions import in_regions, merge_regions

EPS = 1e-12


def frame_power(x: np.ndarray, frame: int, hop: int):
    """Mean-square power per frame via cumulative sums (memory-light for long calls)."""
    n = len(x)
    if n < frame:
        return np.array([float(np.mean(x.astype(np.float64) ** 2))]), np.array([0])
    cs = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    starts = np.arange(0, n - frame + 1, hop)
    return (cs[starts + frame] - cs[starts]) / frame, starts


def estimate_snr(x: np.ndarray, sr: int, cfg: Config, speech_regions=None) -> Dict:
    frame, hop = int(sr * cfg.frame_ms / 1000), int(sr * cfg.hop_ms / 1000)
    power, starts = frame_power(x, frame, hop)
    centers = (starts + frame / 2) / sr
    method = "percentile"
    if speech_regions:
        mask = in_regions(centers, speech_regions)
        if mask.sum() >= 10 and (~mask).sum() >= 10:
            sig, noi, method = power[mask], power[~mask], "vad_split"
    if method == "percentile":
        order = np.sort(power)
        k = max(1, len(order) // 10)
        noi = order[:k]
        sig = order[len(order) // 2:]
    # median for the VAD split: frames next to speech edges leak speech energy into the "noise" set
    noise_p = float(np.median(noi)) if method == "vad_split" else float(np.mean(noi))
    sig_p = float(np.mean(sig))
    snr = 10 * np.log10(max(sig_p - noise_p, EPS) / max(noise_p, EPS))
    return {"snr_db": float(min(snr, 60.0)), "noise_power": noise_p, "method": method}


def clipping_ratio(x: np.ndarray, cfg: Config) -> float:
    """Share of samples that sit at full scale in runs of >= 3 samples (flat tops)."""
    m = np.abs(x) >= cfg.clip_level
    if not m.any():
        return 0.0
    d = np.diff(np.concatenate([[0], m.astype(np.int8), [0]]))
    run_starts, run_ends = np.where(d == 1)[0], np.where(d == -1)[0]
    lens = run_ends - run_starts
    return float(lens[lens >= 3].sum() / len(x))


def bandwidth_hz(x: np.ndarray, sr: int) -> float:
    seg = x[: sr * 120]
    f, p = welch(seg, fs=sr, nperseg=min(1024, len(seg)))
    c = np.cumsum(p) / max(np.sum(p), EPS)
    return float(f[np.searchsorted(c, 0.95)])


def noise_label(snr: float, cfg: Config) -> str:
    return "Low" if snr >= cfg.snr_good_db else "Medium" if snr >= cfg.snr_fair_db else "High"


def assess_recording(channels: Dict[str, np.ndarray], original_sr: int, cfg: Config,
                     speech_regions=None) -> Dict:
    rows: List[Dict] = []
    notes: List[str] = []
    for name, x in channels.items():
        s = estimate_snr(x, cfg.working_sr, cfg, speech_regions)
        clip = clipping_ratio(x, cfg)
        bw = bandwidth_hz(x, cfg.working_sr)
        rows.append({"channel": name, "snr_db": round(s["snr_db"], 2), "snr_method": s["method"],
                     "clipping_ratio": round(clip, 5), "noise_level": noise_label(s["snr_db"], cfg),
                     "bandwidth_95pct_hz": round(bw, 0), "original_sample_rate_hz": original_sr,
                     "_noise_power": s["noise_power"]})
    main = next(r for r in rows if r["channel"] == "mix")
    if original_sr <= 8000 or main["bandwidth_95pct_hz"] < 3800:
        notes.append("Narrowband (telephone-like) audio: pitch and emotion are less reliable.")
    if main["clipping_ratio"] > cfg.clipping_gate_ratio:
        notes.append("Clipping detected: loudness and spectral measures are distorted.")
    if main["snr_db"] < cfg.snr_gate_db:
        notes.append("Low SNR: results marked unreliable; emotion prediction skipped.")
    passed = main["snr_db"] >= cfg.snr_gate_db and main["clipping_ratio"] <= cfg.clipping_gate_ratio
    rq = "Good" if (main["snr_db"] >= cfg.snr_good_db and main["clipping_ratio"] < 0.005) else \
         "Fair" if passed and main["snr_db"] >= cfg.snr_fair_db else "Poor"
    noise_power = main.pop("_noise_power")
    for r in rows:
        r.pop("_noise_power", None)
    return {"per_channel_or_mix": rows, "recording_quality": rq, "quality_gate_passed": passed,
            "notes": notes, "_noise_power": noise_power}


def segment_gate(seg: np.ndarray, noise_power: float, cfg: Config) -> Dict:
    p = float(np.mean(seg.astype(np.float64) ** 2)) if len(seg) else 0.0
    snr = 10 * np.log10(max(p - noise_power, EPS) / max(noise_power, EPS)) if p > 0 else -60.0
    clip = clipping_ratio(seg, cfg) if len(seg) else 0.0
    ok = snr >= cfg.segment_snr_gate_db and clip <= cfg.clipping_gate_ratio * 5
    return {"snr_db": float(min(snr, 60.0)), "clipping_ratio": clip, "passed": bool(ok)}
