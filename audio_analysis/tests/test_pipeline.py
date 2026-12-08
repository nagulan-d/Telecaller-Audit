"""Synthetic-audio tests (numpy/scipy only). They check the DSP and the gating logic;
they say NOTHING about emotion accuracy on real Tamil/Tanglish calls."""
import os, tempfile, unittest
import numpy as np
from scipy.io import wavfile

from audio_analysis.config import Config
from audio_analysis.inputs import CallInputs, SpeakerTurn, Word, TranscriptSegment
from audio_analysis.pipeline import analyze_call
from audio_analysis.quality import clipping_ratio
from audio_analysis.regions import intersect, subtract
from audio_analysis.vad import energy_vad

SR = 16000
A_SPEECH = [(0, 6), (8, 10), (11.8, 14), (19, 21)]      # speaker A, 150 Hz (gap 10-11.8 is a pause)
B_SPEECH = [(6.5, 7.8), (14.5, 20), (21.5, 22.1)]        # speaker B, 220 Hz (last is too short)
DUR = 24.0


def voice(f0, a, b, rng):
    t = np.arange(int(b * SR) - int(a * SR)) / SR
    y = sum(np.sin(2 * np.pi * k * f0 * t) / k for k in range(1, 9))
    env = 0.6 + 0.4 * np.sin(2 * np.pi * 4 * t) ** 2
    return (y * env * 0.15).astype(np.float64)


def make_call(noise_amp=0.002, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(0, noise_amp, int(DUR * SR))
    for f0, regs in ((150, A_SPEECH), (220, B_SPEECH)):
        for a, b in regs:
            x[int(a * SR):int(b * SR)] += voice(f0, a, b, rng)
    return x


def write(x):
    p = tempfile.NamedTemporaryFile(suffix=".wav", delete=False); p.close()
    wavfile.write(p.name, SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    return p.name


class FakeBackend:
    name, version = "fake-test-backend", "0"
    def predict(self, w): return {"neutral": 0.8, "angry": 0.1, "happy": 0.05, "sad": 0.05}

class WeakBackend(FakeBackend):
    def predict(self, w): return {"neutral": 0.34, "angry": 0.33, "happy": 0.33}

class BrokenBackend(FakeBackend):
    def predict(self, w): raise RuntimeError("boom")


def inputs(with_words=True):
    turns = [SpeakerTurn("SPK_A", a, b, "Telecaller", 0.9, segment_id=f"SEG_A{i}") for i, (a, b) in enumerate([(0, 6), (8, 14), (19, 21)])]
    turns += [SpeakerTurn("SPK_B", a, b, "Customer", 0.8, segment_id=f"SEG_B{i}") for i, (a, b) in enumerate(B_SPEECH)]
    words = [Word("w", 0.1 + i * 0.2, 0.25 + i * 0.2, "SPK_A") for i in range(30)] if with_words else None   # 30 words in 0-6s
    return CallInputs(turns=turns, speech_regions=sorted(A_SPEECH + B_SPEECH), words=words,
                      transcript_segments=[TranscriptSegment("ASR_1", 0, 6, "SPK_A"), TranscriptSegment("ASR_2", 14.5, 20, "SPK_B")])


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = write(make_call())
        cls.res = analyze_call("C1", cls.path, inputs(), FakeBackend())
        cls.spk = {s["speaker_id"]: s for s in cls.res["speakers"]}

    def test_structure_and_status(self):
        r = self.res
        self.assertEqual(r["status"], "COMPLETE")
        for k in ("audio_quality", "speakers", "important_voice_events", "uncertain_segments", "analysis_metadata"):
            self.assertIn(k, r)

    def test_pitch_within_5_percent(self):
        for s, f in (("SPK_A", 150), ("SPK_B", 220)):
            m = self.spk[s]["voice_metrics"]["pitch_hz"]["mean"]
            self.assertAlmostEqual(m / f, 1.0, delta=0.05, msg=f"{s}: {m}")

    def test_snr_close_to_truth(self):
        x = make_call()
        speech_p = np.mean(np.concatenate([x[int(a*SR):int(b*SR)] for a, b in A_SPEECH + B_SPEECH]) ** 2)
        true = 10 * np.log10((speech_p - 0.002 ** 2) / 0.002 ** 2)
        est = self.res["audio_quality"]["per_channel_or_mix"][-1]["snr_db"]
        self.assertAlmostEqual(est, true, delta=3.0)

    def test_overlap_excluded_and_recorded(self):
        ov = [u for u in self.res["uncertain_segments"] if u["reason"] == "overlap"]
        self.assertTrue(ov)
        for s in self.spk.values():
            for e in s["emotion_segments"]:
                self.assertFalse(19.0 < e["start_time"] < 20.0 and e["speaker_id"] == "SPK_A" and e["status"] == "predicted" and e["end_time"] > 20.0)
        a_dur = self.spk["SPK_A"]["total_speech_seconds"]
        self.assertAlmostEqual(a_dur, 6 + 2 + 2.2 + 1.0, delta=0.3)   # 19-20 overlap removed

    def test_short_segment_is_insufficient_evidence(self):
        short = [e for e in self.spk["SPK_B"]["emotion_segments"] if e["start_time"] > 21]
        self.assertEqual(short[0]["status"], "insufficient_evidence")
        self.assertIsNone(short[0]["raw_label"])

    def test_long_pause_found_and_not_confused_with_turn_exchange(self):
        p = self.spk["SPK_A"]["voice_metrics"]["pauses"]
        self.assertEqual(p["count_long"], 1)                      # 10.0-11.8
        self.assertAlmostEqual(p["total_seconds"], 1.8, delta=0.15)

    def test_speaking_rate(self):
        r = self.spk["SPK_A"]["voice_metrics"]["speaking_rate"]
        self.assertAlmostEqual(r["word_count"], 30, delta=0)
        self.assertAlmostEqual(r["wpm"], 30 / (self.spk["SPK_A"]["total_speech_seconds"] / 60), delta=3)

    def test_distribution_is_duration_based_with_coverage(self):
        d = self.spk["SPK_A"]["emotion_distribution"]
        self.assertEqual(d["basis"], "analysed_speech_seconds")
        self.assertAlmostEqual(sum(d["mapped_pct"].values()), 100, delta=0.5)
        self.assertFalse(any(e["score_is_calibrated"] for e in self.spk["SPK_A"]["emotion_segments"]))

    def test_weak_prediction_not_forced(self):
        r = analyze_call("C1", self.path, inputs(), WeakBackend())
        st = {e["status"] for s in r["speakers"] for e in s["emotion_segments"]}
        self.assertNotIn("predicted", st); self.assertIn("low_confidence", st)

    def test_model_failure_gives_partial_and_B_survives(self):
        r = analyze_call("C1", self.path, inputs(), BrokenBackend())
        self.assertEqual(r["status"], "PARTIAL")
        self.assertIsNotNone(r["speakers"][0]["voice_metrics"]["pitch_hz"]["mean"])

    def test_no_words_means_unavailable_not_invented(self):
        r = analyze_call("C1", self.path, inputs(with_words=False), None)
        spk = {s["speaker_id"]: s for s in r["speakers"]}
        self.assertIsNone(spk["SPK_A"]["voice_metrics"]["speaking_rate"]["wpm"])

    def test_no_diarization_degrades_gracefully(self):
        r = analyze_call("C1", self.path, CallInputs(), FakeBackend())
        self.assertEqual(r["status"], "PARTIAL")
        self.assertEqual([s["speaker_id"] for s in r["speakers"]], ["UNKNOWN"])
        self.assertTrue(r["notes"])

    def test_noisy_call_skips_emotion(self):
        p = write(make_call(noise_amp=0.12))
        r = analyze_call("C2", p, inputs(), FakeBackend())
        self.assertFalse(r["audio_quality"]["quality_gate_passed"])
        st = {e["status"] for s in r["speakers"] for e in s["emotion_segments"]}
        self.assertNotIn("predicted", st)

    def test_clipping_detected(self):
        x = np.clip(make_call() * 8, -1, 1)
        self.assertGreater(clipping_ratio(x, Config()), 0.02)

    def test_fallback_vad_roughly_matches(self):
        regs = energy_vad(make_call(), SR, Config())
        truth = sorted(A_SPEECH + B_SPEECH)
        inter = sum(b - a for a, b in intersect(regs, truth)); tot = sum(b - a for a, b in truth)
        self.assertGreater(inter / tot, 0.9)
        extra = sum(b - a for a, b in subtract(regs, truth)); self.assertLess(extra, 1.5)


if __name__ == "__main__":
    unittest.main()
