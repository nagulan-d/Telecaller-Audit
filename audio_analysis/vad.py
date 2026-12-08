"""VAD fallback. Prefer the pipeline's existing VAD (Silero). This energy VAD only runs when
no VAD segments are supplied; it is crude and will struggle in heavy noise."""
import numpy as np
from .config import Config
from .quality import frame_power
from .regions import merge_regions


def energy_vad(x: np.ndarray, sr: int, cfg: Config, margin_db: float = 12.0, hangover_s: float = 0.2):
    frame, hop = int(sr * cfg.frame_ms / 1000), int(sr * cfg.hop_ms / 1000)
    power, starts = frame_power(x, frame, hop)
    db = 10 * np.log10(power + 1e-12)
    floor = np.percentile(db, 10)
    active = db > floor + margin_db
    regs = []
    i = 0
    while i < len(active):
        if active[i]:
            j = i
            while j < len(active) and active[j]:
                j += 1
            regs.append((starts[i] / sr, (starts[j - 1] + frame) / sr))
            i = j
        else:
            i += 1
    regs = merge_regions(regs, gap=hangover_s)
    return [(a, b) for a, b in regs if b - a >= 0.1]


def silero_vad(x: np.ndarray, sr: int):
    """Optional: needs `pip install silero-vad` (MIT). Expects 16 kHz audio."""
    import torch
    from silero_vad import load_silero_vad, get_speech_timestamps
    model = load_silero_vad()
    ts = get_speech_timestamps(torch.from_numpy(x), model, sampling_rate=sr, return_seconds=True)
    return [(t["start"], t["end"]) for t in ts]
