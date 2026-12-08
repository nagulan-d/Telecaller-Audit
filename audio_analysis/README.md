# Audio Emotion & Voice Analysis (Telecaller Head Role Auditing System)

Submodule B (voice quality, signal processing) and Submodule A (emotion, pluggable model) behind one pipeline.
It consumes diarization / VAD / ASR outputs; it never scores the telecaller or decides policy violations.

## Layout
audio_analysis/
  audio_io.py   stages 1-3  load, validate, 16 kHz working copy (original untouched)
  quality.py    stages 4,11 SNR estimate, clipping, bandwidth, per-segment gate (recording quality only)
  vad.py        fallback energy VAD (use your upstream Silero VAD when available)
  inputs.py     contracts for upstream data + JSON loader
  segments.py   stage 7   clean single-speaker units; overlap / too-short recorded, never analysed
  voice_metrics.py  B     pitch, energy, speaking rate, pauses, response latency, stability
  emotion.py    A         emotion2vec+ / SpeechBrain backends, never-force-a-label decision rule
  aggregate.py  stages 14-16 duration-based distribution, events (co-occurrence only), transcript links
  pipeline.py   orchestration, COMPLETE / PARTIAL status, graceful degradation
  db_models.py, repository.py, storage.py, tasks.py, api.py   service layer
  tests/test_pipeline.py   15 synthetic-audio tests

## Run (Windows, PowerShell, Python 3.12.6)
python -m venv .venv ; .\.venv\Scripts\activate
pip install numpy scipy soundfile
python -m unittest audio_analysis.tests.test_pipeline
python -m audio_analysis.cli --call-id CALL_001 --audio call.wav --inputs call_inputs.json --backend none --out result.json
# add emotion later:  pip install funasr modelscope torch torchaudio ; use --backend emotion2vec

## Service
Postgres: set DATABASE_URL, create tables with Base.metadata.create_all(engine)
Redis:    set REDIS_URL
Worker:   celery -A audio_analysis.tasks worker --pool=solo --loglevel=info     (solo pool is required on Windows)
API:      set JWT_SECRET ; uvicorn audio_analysis.api:app --reload

## Status (honest)
Tested here (synthetic audio, numpy/scipy only): validation, SNR estimate, clipping, fallback VAD, pitch (+-5% on
synthetic tones), overlap exclusion, short-segment rule, pause vs turn exchange, speaking rate, duration-based
distribution, never-force-a-label, model failure -> PARTIAL, no-diarization degradation, noisy-call gating.
NOT tested: emotion2vec / SpeechBrain backends (not installable offline here), FastAPI, Celery, SQLAlchemy/Postgres,
real Tamil/Tanglish telephone audio, pitch accuracy on real speech, emotion accuracy of any kind.
Synthetic tests prove the logic, not that the emotion output is right for your calls.
