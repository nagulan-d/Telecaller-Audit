"""Submodule B: voice quality MEASUREMENTS (deterministic signal processing).
Nothing here is an interpretation: no 'nervous', 'confident' or 'angry'.
Pitch uses a lightweight autocorrelation tracker (numpy/scipy only). Validate it against
Parselmouth or librosa.pyin on a few of your calls before trusting absolute Hz values."""
from typing import Dict, List, Optional

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.ndimage import uniform_filter1d
from scipy.signal import medfilt

from .config import Config
from .inputs import SpeakerTurn, Word
from .quality import frame_power
from .regions import in_regions, intersect, merge_regions, subtract, total


# ---------------------------------------------------------------- pitch
def track_f0(x: np.ndarray, sr: int, cfg: Config):
    frame, hop = int(0.040 * sr), int(0.010 * sr)
    if len(x) < frame:
        return np.array([]), np.array([])
    nfr = 1 + (len(x) - frame) // hop
    lag_min, lag_max = int(sr / cfg.f0_max_hz), int(sr / cfg.f0_min_hz)
    lags_ext = np.arange(lag_min - 1, lag_max + 2)
    lags = lags_ext[1:-1]
    nfft = 1 << int(np.ceil(np.log2(2 * frame)))
    view = sliding_window_view(x, frame)
    f0 = np.full(nfr, np.nan)
    strength = np.zeros(nfr)
    rms = np.zeros(nfr)
    CH = 1000
    for s in range(0, nfr, CH):
        idx = np.arange(s, min(nfr, s + CH)) * hop
        fr = view[idx].astype(np.float64)
        fr -= fr.mean(axis=1, keepdims=True)
        F = np.fft.rfft(fr, nfft, axis=1)
        ac = np.fft.irfft(F * np.conj(F), nfft, axis=1)
        r0 = ac[:, 0]
        e = slice(s, s + len(idx))
        rms[e] = np.sqrt(np.maximum(r0, 0) / frame)
        nc = ac[:, lags_ext] / (r0[:, None] + 1e-12)
        c = nc[:, 1:-1]
        peak = c.max(axis=1)
        cand = (c >= nc[:, :-2]) & (c >= nc[:, 2:]) & (c >= 0.85 * peak[:, None])
        first = np.argmax(cand, axis=1)
        r = np.arange(len(idx))
        a, b, d = nc[r, first], nc[r, first + 1], nc[r, first + 2]
        delta = np.clip(0.5 * (a - d) / (a - 2 * b + d + 1e-12), -1, 1)
        f0[e] = sr / (lags[first] + delta)
        strength[e] = peak
    gate = max(1e-4, 10 ** (-35 / 20) * np.percentile(rms, 95))
    voiced = (strength > cfg.voicing_threshold) & (rms > gate)
    f0 = np.where(voiced, f0, np.nan)
    f0 = _clean_runs(f0)
    times = (np.arange(nfr) * hop + frame / 2) / sr
    return times, f0


def _clean_runs(f0: np.ndarray, min_run: int = 3) -> np.ndarray:
    v = ~np.isnan(f0)
    d = np.diff(np.concatenate([[0], v.astype(np.int8), [0]]))
    for s, e in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
        if e - s < min_run:
            f0[s:e] = np.nan
        else:
            k = 5 if e - s >= 5 else 3
            f0[s:e] = medfilt(f0[s:e], k)
    return f0


def _count_events(flags: np.ndarray) -> int:
    if flags.size == 0:
        return 0
    d = np.diff(np.concatenate([[0], flags.astype(np.int8), [0]]))
    return int((d == 1).sum())


# ---------------------------------------------------------------- main entry
def compute_voice_metrics(mix: np.ndarray, sr: int, cfg: Config, clean_by_spk: Dict[str, List],
                          turn_spans: Dict[str, List], speech, words: Optional[List[Word]],
                          units, call_duration: float, quality_gate_passed: bool) -> Dict:
    t_f, f0 = track_f0(mix, sr, cfg)
    frame, hop = int(sr * cfg.frame_ms / 1000), int(sr * cfg.hop_ms / 1000)
    power, starts = frame_power(mix, frame, hop)
    t_e = (starts + frame / 2) / sr
    db_e = 10 * np.log10(power + 1e-12)
    rms_e = np.sqrt(power)

    speech_clean = {s: (intersect(r, speech) if speech is not None else r) for s, r in clean_by_spk.items()}
    all_db = np.concatenate([db_e[in_regions(t_e, r)] for r in speech_clean.values()] or [np.array([])])
    call_med_db = float(np.median(all_db)) if all_db.size else 0.0

    out: Dict[str, Dict] = {}
    for spk, reg in clean_by_spk.items():
        sp_reg = speech_clean[spk]
        speech_s = total(sp_reg)
        mf = in_regions(t_f, reg)
        f_sp = f0[mf & ~np.isnan(f0)]
        out[spk] = {"total_speech_seconds": round(speech_s, 2)}

        # pitch
        if f_sp.size:
            med = float(np.median(f_sp))
            st = 12 * np.log2(f_sp / med)
            std_st = float(np.std(st))
            label = "Low" if std_st < cfg.pitch_var_low_st else "Moderate" if std_st < cfg.pitch_var_high_st else "High"
            ok = bool(f_sp.size >= cfg.min_voiced_frames_reliable and quality_gate_passed)
            both = mf[1:] & mf[:-1] & ~np.isnan(f0[1:]) & ~np.isnan(f0[:-1])
            jump = np.zeros(len(f0) - 1, dtype=bool)
            jump[both] = 12 * np.abs(np.log2(f0[1:][both] / f0[:-1][both])) > cfg.pitch_jump_semitones
            pitch = {"mean": round(float(np.mean(f_sp)), 1), "median": round(med, 1),
                     "min": round(float(np.percentile(f_sp, 2)), 1), "max": round(float(np.percentile(f_sp, 98)), 1),
                     "range_basis": "p02-p98", "std_hz": round(float(np.std(f_sp)), 1),
                     "std_semitones": round(std_st, 2), "variation_label": label,
                     "voiced_seconds": round(f_sp.size * 0.01, 2),
                     "voiced_ratio_of_speech": round(f_sp.size * 0.01 / max(speech_s, 1e-6), 3),
                     "sudden_change_candidates": _count_events(jump), "reliable": ok}
            pitch_cv = float(np.std(f_sp) / np.mean(f_sp))
        else:
            med, pitch, pitch_cv = None, {"mean": None, "reliable": False, "note": "no voiced frames"}, None
        out[spk]["pitch_hz"] = pitch

        # energy (relative to THIS recording; microphone gain is not separable from loudness)
        me = in_regions(t_e, sp_reg)
        d_sp, r_sp = db_e[me], rms_e[me]
        if d_sp.size:
            jumps = 0
            idx = np.where(me)[0]
            runs = np.split(idx, np.where(np.diff(idx) != 1)[0] + 1)
            for run in runs:
                if len(run) >= 25:
                    sm = uniform_filter1d(db_e[run], 5)
                    jumps += _count_events(np.abs(sm[20:] - sm[:-20]) > cfg.loudness_jump_db)
            energy = {"mean_db": round(float(d_sp.mean()), 2), "std_db": round(float(d_sp.std()), 2),
                      "p10_db": round(float(np.percentile(d_sp, 10)), 2), "p90_db": round(float(np.percentile(d_sp, 90)), 2),
                      "mean_rms": round(float(r_sp.mean()), 5),
                      "relative_to_call_median_db": round(float(np.median(d_sp) - call_med_db), 2),
                      "low_volume_fraction": round(float((d_sp < call_med_db - cfg.low_volume_below_median_db).mean()), 3),
                      "loudness_jump_candidates": jumps,
                      "note": "relative to this recording; includes microphone gain effects"}
            energy_cv = float(r_sp.std() / max(r_sp.mean(), 1e-9))
        else:
            energy, energy_cv = {"mean_db": None}, None
        out[spk]["energy"] = energy

        # stability: descriptive only, never read as nervousness/dishonesty
        out[spk]["stability"] = {"pitch_cv": None if pitch_cv is None else round(pitch_cv, 3),
                                 "energy_cv": None if energy_cv is None else round(energy_cv, 3),
                                 "tremor": "not_computed",
                                 "interpretation": "descriptive only"}

    # speaking rate
    out_units: Dict[str, Dict] = {}
    for spk in clean_by_spk:
        out[spk]["speaking_rate"] = _rate(spk, words, clean_by_spk, speech_clean, turn_spans, units, cfg)

    # pauses + latency
    pauses, latency, pause_events = _pauses(speech, turn_spans, cfg)
    for spk in clean_by_spk:
        out[spk]["pauses"] = pauses.get(spk, {"count_short": 0, "count_long": 0, "total_seconds": 0.0})
        out[spk]["response_latency_s"] = latency.get(spk)

    # call-level silence (nobody speaking)
    all_speech = merge_regions([r for v in speech_clean.values() for r in v] + (speech or []))
    silences = [(a, b) for a, b in subtract([(0.0, call_duration)], all_speech) if b - a >= cfg.long_silence_s]

    # per-unit feature summaries (acoustic_feature_records)
    unit_feats: Dict[str, Dict] = {}
    for u in units:
        if not u.eligible:
            continue
        spk_med = np.nanmedian(f0[in_regions(t_f, clean_by_spk[u.speaker_id])]) if np.any(~np.isnan(f0)) else np.nan
        mf = (t_f >= u.start) & (t_f < u.end) & ~np.isnan(f0)
        me = (t_e >= u.start) & (t_e < u.end) & in_regions(t_e, speech_clean[u.speaker_id])
        feat = {"voiced_frames": int(mf.sum()), "energy_frames": int(me.sum())}
        if mf.sum() >= 20 and not np.isnan(spk_med):
            feat["f0_median_hz"] = round(float(np.median(f0[mf])), 1)
            feat["f0_median_st_vs_speaker"] = round(float(12 * np.log2(np.median(f0[mf]) / spk_med)), 2)
        if me.sum() >= 20:
            feat["energy_mean_db"] = round(float(db_e[me].mean()), 2)
        unit_feats[u.unit_id] = feat

    return {"speakers": out, "pause_events": pause_events, "silence_regions": silences,
            "unit_features": unit_feats}


def _rate(spk, words, clean_by_spk, speech_clean, turn_spans, units, cfg) -> Dict:
    if not words:
        return {"wpm": None, "basis": "unavailable", "reason": "no_word_timestamps"}
    own = []
    for w in words:
        mid = (w.start + w.end) / 2
        s = w.speaker_id
        if s is None:
            s = next((k for k, regs in turn_spans.items() if any(a <= mid < b for a, b in regs)), None)
        if s == spk and any(a <= mid < b for a, b in clean_by_spk[spk]):
            own.append(mid)
    speech_s = total(speech_clean[spk])
    if speech_s < 2.0 or len(own) < 3:
        return {"wpm": None, "basis": "unavailable", "reason": "too_little_speech_or_words"}
    mids = np.array(own)
    per_unit = []
    for u in units:
        if u.speaker_id == spk and u.eligible and u.speech_seconds >= 2.0:
            n = int(((mids >= u.start) & (mids < u.end)).sum())
            if n >= 3:
                per_unit.append({"unit_id": u.unit_id, "wpm": round(n / (u.speech_seconds / 60), 1)})
    vals = np.array([p["wpm"] for p in per_unit])
    if vals.size >= cfg.min_units_for_baseline:
        mu, sd = float(vals.mean()), float(max(vals.std(), 1.0))
        for p in per_unit:
            z = (p["wpm"] - mu) / sd
            p["vs_speaker_baseline"] = "fast" if z >= cfg.event_z else "slow" if z <= -cfg.event_z else "typical"
    return {"wpm": round(len(own) / (speech_s / 60), 1), "wpm_std_across_segments": round(float(vals.std()), 1) if vals.size else None,
            "word_count": len(own), "basis": "words / speech_seconds (clean single-speaker speech)",
            "per_segment": per_unit,
            "note": "words are language-dependent (Tamil is agglutinative); compare a speaker with themselves, not across languages"}


def _pauses(speech, turn_spans, cfg):
    if speech is None:
        return {}, {}, []
    S = {s: merge_regions(intersect(r, speech)) for s, r in turn_spans.items()}
    pauses, events = {}, []
    for spk, regs in S.items():
        others = merge_regions([r for k, v in S.items() if k != spk for r in v])
        durs = []
        for (a1, b1), (a2, b2) in zip(regs[:-1], regs[1:]):
            g = a2 - b1
            if g >= cfg.short_pause_s and total(intersect([(b1, a2)], others)) == 0:
                durs.append(g)
                if g >= cfg.long_pause_s:
                    events.append({"speaker_id": spk, "start_time": round(b1, 3), "end_time": round(a2, 3), "duration": round(g, 2)})
        d = np.array(durs)
        pauses[spk] = {"count_short": int(((d >= cfg.short_pause_s) & (d < cfg.long_pause_s)).sum()),
                       "count_long": int((d >= cfg.long_pause_s).sum()),
                       "total_seconds": round(float(d.sum()), 2), "mean_seconds": round(float(d.mean()), 2) if d.size else None,
                       "short_threshold_s": cfg.short_pause_s, "long_threshold_s": cfg.long_pause_s,
                       "note": "pauses are timing facts, not evidence of hesitation"}
    labelled = sorted([(a, b, s) for s, regs in S.items() for a, b in regs])
    lat: Dict[str, List[float]] = {}
    for (a1, b1, s1), (a2, b2, s2) in zip(labelled[:-1], labelled[1:]):
        if s1 != s2 and a2 >= b1:
            lat.setdefault(s2, []).append(a2 - b1)
    latency = {s: {"mean": round(float(np.mean(v)), 2), "median": round(float(np.median(v)), 2),
                   "p90": round(float(np.percentile(v, 90)), 2), "n": len(v)} for s, v in lat.items()}
    return pauses, latency, events
