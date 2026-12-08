# Integrated Telecaller Audit System

All five components have been integrated into `telecaller_audit/` without modifying the existing Streamlit app (`app.py`, `config/`, `models/`, `utils/`, `sample_data/`, `requirements.txt`).

## Directory Layout

- `app.py`, `config/`, `models/`, `utils/`, `sample_data/` — **Existing 14-point NLP Auditor (Streamlit, untouched)**
- `asr/` — **1_parakeet-kili** (Tamil / English / Tanglish ASR)
- `diarization/` — **2_pyannote-diarization** (Pyannote speaker diarization)
- `audio_analysis/` — **telecaller_audio_analysis** (Audio quality, voice metrics, emotion pipeline)
- `rag_ingest/` & `rag_docs/` — **rag_prototype** (Policy & script document ingestion + rule/chunk extraction)
- `dashboard/` — **callaudit-ai-dashboard** (React + TypeScript + Vite frontend)
- `backend/` — **Unified FastAPI Integration Layer** (`backend/main.py` + `backend/adapters/*`)
- `data/` — Runtime storage for uploaded audio, knowledge documents, and call audit JSONs

## Running the Integrated System

1. **Start Backend + Dashboard**:
   ```powershell
   .\start_integrated.ps1
   ```
   - Backend API: `http://localhost:8000` (Swagger docs at `http://localhost:8000/docs`)
   - Dashboard UI: `http://localhost:5173`

2. **Original Streamlit App (still works unchanged)**:
   ```powershell
   .\.venv\Scripts\streamlit.exe run app.py
   ```

## Optional Model Configuration

- **Diarization (`pyannote`)**: `pyannote.audio` is listed in `requirements_integrated.txt`. The adapter uses cached Community-1 weights locally without a token; set `$env:HF_TOKEN` only if the model must be downloaded. Completed ASR and diarization results are cached by exact audio-file hash and model identity. NLP audits are cached by transcript and policy context; reused results get new finding IDs and pending review states so one call's review actions do not carry over to another.
- **ASR**: The backend uses the bundled Parakeet Tamil Kili fp32 ONNX encoder and its native word timestamps. The ONNX assets are stored under `asr/kili/onnx`; set `$env:KILI_ONNX_DIR` to use a different model directory. The fp32 encoder requires about 2.4 GB of disk space. There is no Whisper fallback: missing model files or inference errors are reported as ASR failures.
- **RAG PDF support**: `.\.venv\Scripts\pip.exe install pymupdf` (TXT and DOCX work out of the box)
