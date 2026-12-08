"""Submodule A: speech emotion recognition (probabilistic, uncalibrated).
Backends are pluggable. Both real backends below are UNTESTED on your machine: run
`python -m audio_analysis.cli --selftest-backend emotion2vec` after installing, and check
the model license (emotion2vec: custom model-license) before any commercial use.
No frustrated/confused/stressed/uncertain classes exist natively; we never claim them."""
from typing import Dict, List, Optional, Protocol

import numpy as np

from .config import Config
from .quality import segment_gate

# Starting mapping from native labels to a coarse taxonomy. Revise after testing on your data.
COARSE = {"neutral": "neutral", "happy": "positive_engaged", "surprised": "positive_engaged",
          "angry": "negative_agitated", "disgusted": "negative_agitated", "fearful": "negative_agitated",
          "sad": "negative_low", "other": "uncertain", "unknown": "uncertain",
          "neu": "neutral", "hap": "positive_engaged", "ang": "negative_agitated"}
SB_NAMES = {"neu": "neutral", "ang": "angry", "hap": "happy", "sad": "sad"}


class EmotionBackend(Protocol):
    name: str
    version: str
    def predict(self, wave16k: np.ndarray) -> Dict[str, float]: ...


class Emotion2VecBackend:
    """pip install funasr modelscope torch  (check Python 3.12 wheels first)."""
    def __init__(self, model_id: str):
        from funasr import AutoModel  # lazy: heavy import
        self.model = AutoModel(model=model_id, disable_update=True)
        self.name, self.version = "emotion2vec", model_id

    def predict(self, wave16k: np.ndarray) -> Dict[str, float]:
        res = self.model.generate(wave16k.astype(np.float32), granularity="utterance", extract_embedding=False)
        r = res[0]
        return {l.split("/")[-1].strip().lower(): float(s) for l, s in zip(r["labels"], r["scores"])}


class SpeechBrainBackend:
    """License-clean English/IEMOCAP baseline (Apache-2.0). Compare, don't rely on it for Tamil."""
    def __init__(self):
        from speechbrain.inference.interfaces import foreign_class
        self.clf = foreign_class(source="speechbrain/emotion-recognition-wav2vec2-IEMOCAP",
                                 pymodule_file="custom_interface.py", classname="CustomEncoderWav2vec2Classifier")
        self.name, self.version = "speechbrain-wav2vec2-iemocap", "hf-latest"

    def predict(self, wave16k: np.ndarray) -> Dict[str, float]:
        import torch
        probs, _, _, _ = self.clf.classify_batch(torch.from_numpy(wave16k.astype(np.float32))[None, :])
        p = probs.squeeze().tolist()
        return {SB_NAMES[k]: float(v) for k, v in zip(["ang", "hap", "neu", "sad"], p)}


def load_backend(cfg: Config) -> Optional[EmotionBackend]:
    if cfg.emotion_backend == "none":
        return None
    if cfg.emotion_backend == "emotion2vec":
        return Emotion2VecBackend(cfg.emotion2vec_model)
    if cfg.emotion_backend == "speechbrain":
        return SpeechBrainBackend()
    raise ValueError(f"unknown emotion backend {cfg.emotion_backend}")


def decide(scores: Dict[str, float], cfg: Config):
    """Never force a label: weak or ambiguous predictions become low_confidence."""
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    (top, s1), s2 = ranked[0], (ranked[1][1] if len(ranked) > 1 else 0.0)
    if top in ("other", "unknown"):
        return "low_confidence", top, "uncertain", s1
    if s1 < cfg.min_score or (s1 - s2) < cfg.min_margin:
        return "low_confidence", top, "uncertain", s1
    return "predicted", top, COARSE.get(top, "uncertain"), s1


def run_emotion(units, mix: np.ndarray, sr: int, backend: Optional[EmotionBackend], noise_power: float,
                quality_gate_passed: bool, cfg: Config) -> List[Dict]:
    """One record per unit, always with a status. A failing unit never aborts the rest."""
    out = []
    for u in units:
        rec = {"segment_id": f"EM_{u.unit_id[2:]}", "unit_id": u.unit_id, "speaker_id": u.speaker_id,
               "diarization_segment_id": u.diarization_segment_id,
               "start_time": round(u.start, 3), "end_time": round(u.end, 3),
               "speech_seconds": round(u.speech_seconds, 2), "status": None, "raw_label": None,
               "mapped_label": None, "score": None, "score_is_calibrated": False,
               "all_scores": None, "model": {"name": getattr(backend, "name", None), "version": getattr(backend, "version", None)},
               "evidence": {"start": round(u.start, 3), "end": round(u.end, 3)}}
        if backend is None:
            rec["status"] = "skipped_model_disabled"
        elif not u.eligible:
            rec["status"] = "insufficient_evidence"; rec["reason"] = u.skip_reason
        elif not quality_gate_passed:
            rec["status"] = "skipped_low_quality"; rec["reason"] = "call_quality_gate"
        else:
            seg = mix[int(u.start * sr): int(u.end * sr)]
            g = segment_gate(seg, noise_power, cfg)
            rec["segment_quality"] = {k: round(v, 3) if isinstance(v, float) else v for k, v in g.items()}
            if not g["passed"]:
                rec["status"] = "skipped_low_quality"; rec["reason"] = "segment_quality_gate"
            else:
                try:
                    scores = backend.predict(seg)
                    status, raw, mapped, score = decide(scores, cfg)
                    rec.update(status=status, raw_label=raw, mapped_label=mapped, score=round(score, 4),
                               all_scores={k: round(v, 4) for k, v in scores.items()})
                except Exception as e:  # noqa: BLE001  isolate model failures per segment
                    rec["status"] = "model_error"; rec["reason"] = f"{type(e).__name__}: {str(e)[:120]}"
        out.append(rec)
    return out
