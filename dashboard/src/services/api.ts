// Single integration point with the FastAPI backend. Nothing in the UI fetches anywhere else.
// With VITE_API_BASE_URL unset every call rejects with NotConnectedError and pages show an honest
// "backend not connected" state instead of data.
import type {
  AlertRow, AudioAnalysisResult, CallAnalysis, CallRow, KnowledgeDoc, MechanismStatus, OverviewData,
  ReportPayload, ReviewStatus, SummaryRow, TelecallerRow, Finding, RiskFinding, PolicyMatch,
} from '@/types'

export class NotConnectedError extends Error {
  constructor() { super('Backend not connected') }
}
export interface DateRange { preset: string; from?: string; to?: string }

const BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
export const API_BASE = BASE
export const isBackendConfigured = BASE.length > 0

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!isBackendConfigured) throw new NotConnectedError()
  let res: Response
  try {
    res = await fetch(BASE + path, init)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Cannot reach the API at ${BASE}. Start the backend with .\\start_integrated.ps1 and retry.`)
    }
    throw error
  }
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return (await res.json()) as T
}
const qs = (o: Record<string, string | number | undefined | null>) => {
  const p = new URLSearchParams()
  Object.entries(o).forEach(([k, v]) => v != null && v !== '' && p.set(k, String(v)))
  const s = p.toString()
  return s ? `?${s}` : ''
}
const rangeQs = (r: DateRange) => qs({ preset: r.preset, from: r.from, to: r.to })
const json = (method: string, body: unknown): RequestInit => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => request<{ status: string }>('/api/health'),
  overview: (r: DateRange) => request<OverviewData>(`/api/overview${rangeQs(r)}`),
  mechanismStatus: () => request<MechanismStatus[]>('/api/mechanisms/status'),

  listCalls: (r: DateRange) => request<CallRow[]>(`/api/calls${rangeQs(r)}`),
  getCall: (id: string) => request<CallAnalysis>(`/api/calls/${encodeURIComponent(id)}`),
  uploadCall: (form: FormData) => request<{ call_id: string; job_id: string }>('/api/calls', { method: 'POST', body: form }),
  deleteCall: (id: string) => request<{ ok: boolean; call_id: string }>(`/api/calls/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  // Audio Emotion & Voice Analysis module (already built): GET /api/audio-analysis/result/{call_id}
  audioResult: (id: string) => request<AudioAnalysisResult>(`/api/audio-analysis/result/${encodeURIComponent(id)}`),

  nlpFindings: (r: DateRange) => request<(Finding & { call_id: string; telecaller: string })[]>(`/api/nlp/findings${rangeQs(r)}`),
  policyMatches: (r: DateRange) => request<(PolicyMatch & { call_id: string })[]>(`/api/policy/matches${rangeQs(r)}`),
  searchPolicies: (q: string) => request<{ document_name: string; page?: number; section?: string; text: string; score: number | null }[]>(`/api/policy/search${qs({ q })}`),
  listDocuments: () => request<KnowledgeDoc[]>('/api/knowledge/documents'),
  uploadDocument: (form: FormData) => request<KnowledgeDoc>('/api/knowledge/documents', { method: 'POST', body: form }),
  qualityOverview: (r: DateRange) => request<{ average: number | null; by_criterion: { id: string; label: string; avg: number | null }[]; trend: { label: string; value: number }[]; low: CallRow[]; high: CallRow[] }>(`/api/quality/overview${rangeQs(r)}`),
  listRisks: (r: DateRange) => request<(RiskFinding & { call_id: string })[]>(`/api/risk/findings${rangeQs(r)}`),
  listAlerts: (r: DateRange) => request<AlertRow[]>(`/api/alerts${rangeQs(r)}`),
  listSummaries: (r: DateRange) => request<SummaryRow[]>(`/api/summaries${rangeQs(r)}`),
  listTelecallers: (r: DateRange) => request<TelecallerRow[]>(`/api/telecallers${rangeQs(r)}`),
  report: (type: string, r: DateRange) => request<ReportPayload>(`/api/reports/${type}${rangeQs(r)}`),
  updateReview: (findingId: string, status: ReviewStatus) => request<{ ok: boolean }>(`/api/findings/${encodeURIComponent(findingId)}/review`, json('PATCH', { review_status: status })),
}
