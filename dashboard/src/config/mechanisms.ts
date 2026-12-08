// REGISTRY (architecture metadata), not results. To plug in a new AI model/mechanism, add an entry here
// and return its status from GET /api/mechanisms/status — cards, pipeline and status chips pick it up.
import type { MechanismId } from '@/types'

export interface MechanismDef { id: MechanismId; name: string; purpose: string; route: string; candidates: string[] }
export const MECHANISMS: MechanismDef[] = [
  { id: 'nlp', name: 'NLP Intelligence', purpose: 'Combined RoBERTa + DeBERTa contextual classification with rules and LLM support.', route: '/nlp', candidates: ['RoBERTa', 'DeBERTa', 'XLM-RoBERTa', 'IndicBERT'] },
  { id: 'asr', name: 'Speech Recognition (ASR)', purpose: 'Converts recorded speech into timestamped text.', route: '/audio', candidates: ['Faster-Whisper', 'Whisper', 'IndicConformer'] },
  { id: 'diarization', name: 'Speaker Diarization', purpose: 'Identifies who spoke and when.', route: '/audio', candidates: ['pyannote.audio', 'WhisperX', 'SpeechBrain'] },
  { id: 'audio', name: 'Audio Emotion & Voice', purpose: 'Acoustic patterns and possible emotional cues (probabilistic, not facts).', route: '/audio', candidates: ['emotion2vec', 'Wav2Vec2', 'HuBERT', 'WavLM', 'openSMILE', 'librosa'] },
  { id: 'rag', name: 'Policy & Script RAG', purpose: 'Retrieves company policies and scripts to support auditing.', route: '/policy', candidates: ['BGE-M3', 'multilingual-e5', 'FAISS', 'ChromaDB', 'Qdrant'] },
  { id: 'quality', name: 'Quality Scoring', purpose: 'Weighted, evidence-backed evaluation of conversation quality.', route: '/quality', candidates: ['LLM judge', 'rule engine'] },
  { id: 'risk', name: 'Risk & Anomaly Detection', purpose: 'Compliance, operational and conversational risk signals.', route: '/risk', candidates: ['Isolation Forest', 'LOF', 'One-Class SVM', 'XGBoost'] },
  { id: 'summary', name: 'Call Summarization', purpose: 'Structured business insights from long conversations.', route: '/summaries', candidates: ['Gemini', 'GPT', 'Llama', 'Qwen', 'Mistral'] },
  { id: 'performance', name: 'Performance & Coaching', purpose: 'Multi-call trends and improvement recommendations.', route: '/performance', candidates: ['aggregation', 'LLM coaching'] },
]

export const PIPELINE = ['Recording Upload', 'Audio Preprocessing', 'ASR', 'Speaker Diarization', 'NLP Intelligence', 'Policy RAG', 'Quality Scoring', 'Risk Detection', 'Call Summary', 'Performance Analytics']
export const RAG_PIPELINE = ['Document Upload', 'Text Extraction', 'Chunking', 'Embeddings', 'Vector Database', 'Retrieval', 'Policy Context', 'AI Analysis']

export interface ModelGroup { layer: string; task: string; models: string[] }
export const MODEL_GROUPS: ModelGroup[] = [
  { layer: 'ASR', task: 'Speech to text', models: ['Faster-Whisper', 'Whisper', 'IndicConformer'] },
  { layer: 'Diarization', task: 'Who spoke when', models: ['pyannote.audio', 'WhisperX', 'SpeechBrain'] },
  { layer: 'Audio Analysis', task: 'Voice and emotion cues', models: ['Wav2Vec2', 'HuBERT', 'WavLM', 'openSMILE'] },
  { layer: 'NLP', task: 'Contextual classification', models: ['RoBERTa', 'DeBERTa'] },
  { layer: 'Language Support', task: 'Multilingual / Indic encoders', models: ['XLM-RoBERTa', 'IndicBERT'] },
  { layer: 'RAG Embeddings', task: 'Policy retrieval embeddings', models: ['BGE-M3', 'multilingual-e5', 'Gemini Embeddings'] },
  { layer: 'Vector Database', task: 'Similarity search', models: ['FAISS', 'ChromaDB', 'Qdrant'] },
  { layer: 'LLM Analysis', task: 'Reasoning, summaries, judging', models: ['Gemini', 'GPT', 'Llama', 'Qwen', 'Mistral'] },
  { layer: 'Anomaly Detection', task: 'Outlier / risk scoring', models: ['Isolation Forest', 'LOF', 'One-Class SVM', 'XGBoost'] },
]
