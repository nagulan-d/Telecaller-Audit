import type { ProcessingStatus, Severity, ReviewStatus, MatchStatus } from '@/types'
export type Tone = 'neutral' | 'brand' | 'critical' | 'high' | 'medium' | 'low' | 'info'

export const STATUS_TONE: Record<ProcessingStatus, Tone> = { not_connected: 'neutral', idle: 'neutral', queued: 'info', processing: 'info', completed: 'brand', partial: 'medium', failed: 'critical' }
export const STATUS_LABEL: Record<ProcessingStatus, string> = { not_connected: 'Not connected', idle: 'Idle', queued: 'Queued', processing: 'Processing', completed: 'Completed', partial: 'Partial', failed: 'Failed' }
export const SEVERITY_TONE: Record<Severity, Tone> = { critical: 'critical', high: 'high', medium: 'medium', low: 'low', info: 'info' }
export const REVIEW_LABEL: Record<ReviewStatus, string> = { pending: 'Review pending', in_review: 'In review', confirmed: 'Confirmed', dismissed: 'Dismissed' }
export const MATCH_LABEL: Record<MatchStatus, string> = { followed: 'Followed', partially_followed: 'Partially followed', not_followed: 'Not followed', not_applicable: 'Not applicable', insufficient_evidence: 'Insufficient evidence' }
export const MATCH_TONE: Record<MatchStatus, Tone> = { followed: 'low', partially_followed: 'medium', not_followed: 'critical', not_applicable: 'neutral', insufficient_evidence: 'info' }
export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']
export const LANGUAGES = ['Tamil', 'English', 'Tanglish', 'Hindi', 'Telugu', 'Malayalam', 'Kannada']
export const CHART_COLORS = ['#10B981', '#34D399', '#6EE7B7', '#0EA5E9', '#EAB308', '#F97316', '#A78BFA']
