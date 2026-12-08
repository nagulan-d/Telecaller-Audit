// Contracts the FastAPI backend should return. The UI contains NO built-in results:
// everything below arrives from services/api.ts (or from a locally imported JSON file).

export type MechanismId =
  | 'nlp' | 'asr' | 'diarization' | 'audio' | 'rag' | 'quality' | 'risk' | 'summary' | 'performance'

export type ProcessingStatus = 'not_connected' | 'idle' | 'queued' | 'processing' | 'completed' | 'partial' | 'failed'
export type ReviewStatus = 'pending' | 'in_review' | 'confirmed' | 'dismissed'
export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type MatchStatus = 'followed' | 'partially_followed' | 'not_followed' | 'not_applicable' | 'insufficient_evidence'
/** 'live' = produced by a running model; 'demo' = fixture. The UI labels anything that is not 'live'. */
export type DataOrigin = 'live' | 'demo'

export interface Finding {
  finding_id: string
  category: string                 // e.g. an NLP capability id
  result: string
  confidence: number | null        // 0..1, uncalibrated unless the backend says otherwise
  evidence: string | null
  timestamp: number | null         // seconds from call start
  speaker_id: string | null
  explanation: string | null
  review_status: ReviewStatus
  source?: { module: MechanismId; model?: string; version?: string }
}

export interface CallMetadata {
  call_id: string
  recording_name: string
  telecaller_id: string
  telecaller_name?: string
  customer_ref: string
  campaign?: string
  started_at: string | null        // ISO
  duration_s: number | null
  language: string | null
}

export interface TranscriptSegment {
  segment_id: string
  speaker_id: string
  start: number
  end: number
  text: string
  language?: string
  confidence?: number | null
  finding_ids?: string[]
}

export interface Speaker { speaker_id: string; role: 'telecaller' | 'customer' | 'unknown'; speaking_seconds: number; turns: number }

export interface PolicyMatch {
  finding_id: string
  document_id: string
  document_name: string
  page?: number
  section?: string
  requirement: string
  script_requirement?: string
  evidence?: string
  status: MatchStatus
  timestamp?: number | null
  review_status: ReviewStatus
}

export interface QualityCriterion { id: string; label: string; weight: number; score: number | null; evidence: string[]; explanation: string }
export interface RiskFinding extends Finding { severity: Severity; policy_ref?: string; recommended_action?: string }
export interface CallSummary {
  short: string; detailed: string; customer_needs: string[]; concerns: string[]; objections: string[]
  commitments: string[]; follow_ups: string[]; outcome: string | null; unresolved: string[]
  timeline: { time: number; label: string }[]
}
export interface Coaching { strengths: string[]; improvements: string[]; recommendations: string[]; practice: string[]; supervisor_notes: string; review_status: ReviewStatus }

export interface CallAnalysis {
  call_id: string
  data_origin: DataOrigin
  telecaller: { id: string; name?: string }
  customer: { ref: string }
  call_metadata: CallMetadata
  audio: { url: string | null; duration_s: number | null }
  transcription: { status: ProcessingStatus; model?: string; language?: string; detail?: string; segments: TranscriptSegment[] }
  diarization: {
    status: ProcessingStatus
    model?: string
    detail?: string
    speakers: Speaker[]
    segments?: { start: number; end: number; duration?: number; speaker: string }[]
  }
  nlp_intelligence: { status: ProcessingStatus; findings: Finding[] }
  audio_intelligence: AudioAnalysisResult | null
  policy_analysis: { status: ProcessingStatus; matches: PolicyMatch[] }
  quality_evaluation: { status: ProcessingStatus; overall: number | null; rating?: string; criteria: QualityCriterion[]; review_status: ReviewStatus }
  risk_analysis: { status: ProcessingStatus; findings: RiskFinding[] }
  call_summary: CallSummary | null
  performance_insights: Coaching | null
  processing_status: Record<MechanismId, ProcessingStatus>
}

/** Output of the Audio Emotion & Voice Analysis module (result.json). Loosely typed on purpose. */
export interface AudioAnalysisResult {
  schema_version: string
  call_id: string
  status: string
  sources?: Record<string, string | null>
  audio_quality: { per_channel_or_mix: { channel: string; snr_db: number; clipping_ratio: number; noise_level: string; bandwidth_95pct_hz?: number; original_sample_rate_hz?: number }[]; recording_quality: string; quality_gate_passed: boolean; notes: string[] }
  speakers: AudioSpeaker[]
  important_voice_events: { event_id: string; type: string; speaker_id: string | null; start_time: number; end_time: number; measured_change: Record<string, unknown>; context_note: string }[]
  uncertain_segments: { start_time: number; end_time: number; speaker_id: string | null; reason: string }[]
  stage_status?: Record<string, { status: string; detail?: string }>
  notes?: string[]
  analysis_metadata: { models_used: { submodule: string; name: string | null; version: string | null }[]; analysis_version: string; generated_at: string; limitations_notice: string; audio_duration_s?: number }
}
export interface AudioSpeaker {
  speaker_id: string; role: string | null; role_confidence: number | null; total_speech_seconds: number | null
  voice_metrics: Record<string, any>
  emotion_segments: { segment_id: string; start_time: number; end_time: number; status: string; raw_label: string | null; mapped_label: string | null; score: number | null; score_is_calibrated: boolean; reason?: string }[]
  emotion_distribution: { basis: string; mapped_pct: Record<string, number>; coverage: { analysed_seconds: number; total_speech_seconds: number } }
}

// ---- list / overview payloads ----
export interface CallRow {
  call_id: string; recording_name: string; telecaller: string; customer: string; duration_s: number | null
  date: string | null; language: string | null; quality: number | null; risk: Severity | null; status: ProcessingStatus
}
export interface SeriesPoint { label: string; value: number }
export interface OverviewData {
  kpis: { id: string; label: string; value: string | null; delta_pct: number | null; trend: number[] }[]
  calls_over_time: SeriesPoint[]; outcomes: SeriesPoint[]; languages: SeriesPoint[]; quality_distribution: SeriesPoint[]
  recent_calls: CallRow[]; alerts: AlertRow[]
}
export interface AlertRow { alert_id: string; call_id: string; kind: string; severity: Severity; message: string; time: string }
export interface MechanismStatus { id: MechanismId; status: ProcessingStatus; last_run: string | null; indicator: string | null; models?: string[] }
export interface KnowledgeDoc { document_id: string; name: string; type: string; category: string; status: ProcessingStatus; pages: number | null; uploaded_at: string }
export interface TelecallerRow { id: string; name: string; calls: number; avg_quality: number | null; avg_duration_s: number | null; trend: number[]; strengths: string[]; weaknesses: string[] }
export interface SummaryRow { call_id: string; short: string; outcome: string | null; follow_ups: number; date: string | null }
export interface ReportPayload { columns: string[]; rows: (string | number | null)[][] }
