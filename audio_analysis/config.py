"""All tunable values live here. Every number is a STARTING VALUE to be tuned on your own
Tamil / English / Tanglish recordings; none of them is a validated threshold."""
from dataclasses import dataclass


@dataclass
class Config:
    analysis_version: str = "1.0"
    working_sr: int = 16000

    # --- validation ---
    min_duration_s: float = 1.0
    max_duration_s: float = 4 * 3600.0

    # --- recording quality ---
    frame_ms: float = 25.0
    hop_ms: float = 10.0
    clip_level: float = 0.99          # |sample| at/above this, in runs >= 3 samples, counts as clipped
    snr_good_db: float = 20.0
    snr_fair_db: float = 10.0
    snr_gate_db: float = 5.0          # below this the whole call is "low quality"
    clipping_gate_ratio: float = 0.02
    segment_snr_gate_db: float = 3.0  # per-segment gate for emotion prediction

    # --- segment building ---
    merge_gap_s: float = 0.5
    max_window_s: float = 6.0         # long turns are split so the timeline has resolution
    min_emotion_speech_s: float = 1.0 # shorter segments -> insufficient_evidence

    # --- pitch ---
    f0_min_hz: float = 60.0
    f0_max_hz: float = 400.0
    voicing_threshold: float = 0.35
    pitch_jump_semitones: float = 3.0     # per 10 ms hop between voiced frames
    pitch_var_low_st: float = 2.0         # std in semitones: < low => Low, < high => Moderate
    pitch_var_high_st: float = 4.5
    min_voiced_frames_reliable: int = 100

    # --- pauses ---
    short_pause_s: float = 0.3
    long_pause_s: float = 1.5
    long_silence_s: float = 3.0           # nobody speaking

    # --- energy ---
    loudness_jump_db: float = 12.0
    low_volume_below_median_db: float = 15.0

    # --- emotion ---
    emotion_backend: str = "emotion2vec"  # emotion2vec | speechbrain | none
    emotion2vec_model: str = "iic/emotion2vec_plus_base"
    min_score: float = 0.50               # below -> status "low_confidence", never a forced label
    min_margin: float = 0.10              # top1 - top2 below this -> "low_confidence"

    # --- events ---
    event_z: float = 2.0
    min_units_for_baseline: int = 5
