import type { ReactNode } from 'react'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Badge, ReviewBadge, SeverityBadge, StatusBadge } from '@/components/common/Badge'
import { EmptyState } from '@/components/common/EmptyState'
import { ProgressBar, Notice } from '@/components/common/Misc'
import { FindingCard, ReviewActions } from '@/components/ai-intelligence/FindingCard'
import { AudioResultView } from '@/components/ai-intelligence/AudioResultView'
import { NLP_CAPABILITIES } from '@/config/nlp'
import { MECHANISMS } from '@/config/mechanisms'
import { MATCH_LABEL, MATCH_TONE } from '@/config/ui'
import { fmtDate, fmtDuration, fmtTime } from '@/utils/format'
import type { CallAnalysis } from '@/types'

const Stat = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="rounded-lg border border-line bg-surface/50 px-3 py-2.5"><p className="text-[10px] uppercase tracking-wide text-ink-3">{label}</p><div className="mt-0.5 text-sm font-semibold">{value}</div></div>
)
const List = ({ title, items }: { title: string; items: string[] }) => (
  <div><h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-ink-3">{title}</h4>
    {items.length ? <ul className="space-y-1 text-sm text-ink-2">{items.map((x, i) => <li key={i} className="flex gap-2"><span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-brand" />{x}</li>)}</ul> : <p className="text-xs text-ink-3">None recorded.</p>}</div>
)

export function OverviewTab({ c }: { c: CallAnalysis }) {
  const m = c.call_metadata, risks = c.risk_analysis.findings
  const top = risks.length ? risks.reduce((a, b) => (['critical', 'high', 'medium', 'low', 'info'].indexOf(a.severity) <= ['critical', 'high', 'medium', 'low', 'info'].indexOf(b.severity) ? a : b)).severity : null
  const sat = c.nlp_intelligence.findings.find(f => f.category === 'customer_satisfaction')
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Call ID" value={c.call_id} /><Stat label="Telecaller" value={c.telecaller.name ?? c.telecaller.id} />
        <Stat label="Customer" value={c.customer.ref} /><Stat label="Date & time" value={fmtDate(m.started_at)} />
        <Stat label="Duration" value={fmtDuration(m.duration_s)} /><Stat label="Language" value={m.language ?? '—'} />
        <Stat label="Quality score" value={c.quality_evaluation.overall != null ? c.quality_evaluation.overall.toFixed(0) : '—'} />
        <Stat label="Risk level" value={<SeverityBadge severity={top} />} />
        <Stat label="Customer satisfaction" value={sat?.result ?? '—'} /><Stat label="Final outcome" value={c.call_summary?.outcome ?? '—'} />
      </div>
      <Card><CardHeader title="Processing status by mechanism" />
        <CardBody className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {MECHANISMS.map(d => <div key={d.id} className="flex items-center justify-between rounded-lg border border-line bg-surface/40 px-3 py-2 text-sm"><span className="text-ink-2">{d.name}</span><StatusBadge status={c.processing_status?.[d.id] ?? 'not_connected'} /></div>)}
        </CardBody></Card>
    </div>
  )
}

export function NlpTab({ c, onSeek }: { c: CallAnalysis; onSeek: (t: number) => void }) {
  const f = c.nlp_intelligence.findings
  return (
    <div className="space-y-4">
      <Notice>All 14 capabilities come from one combined NLP layer (RoBERTa + DeBERTa classifiers, rules, LLM support). Sentiment, emotion, satisfaction and frustration are reported separately; so are objection detection vs handling and script adherence vs compliance.</Notice>
      <div className="grid gap-4 lg:grid-cols-2">
        {NLP_CAPABILITIES.map(cap => {
          const items = f.filter(x => x.category === cap.id)
          return (
            <Card key={cap.id}><CardHeader title={cap.label} subtitle={cap.description} />
              <CardBody className="space-y-2">
                {items.length === 0 ? <p className="text-xs text-ink-3">{c.nlp_intelligence.status === 'completed' ? 'Nothing detected for this capability.' : 'No result yet for this capability.'}</p>
                  : items.map(x => <FindingCard key={x.finding_id} finding={x} onSeek={onSeek} />)}
              </CardBody></Card>
          )
        })}
      </div>
    </div>
  )
}

export function AudioTab({ c }: { c: CallAnalysis }) {
  const sp = c.diarization.speakers
  const total = sp.reduce((a, s) => a + s.speaking_seconds, 0)
  return (
    <div className="space-y-5">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Speech recognition (ASR)" action={<StatusBadge status={c.transcription.status} />} />
          <CardBody className="grid grid-cols-2 gap-3"><Stat label="Model" value={c.transcription.model ?? '—'} /><Stat label="Detected language" value={c.transcription.language ?? '—'} /><Stat label="Segments" value={c.transcription.segments.length} /></CardBody></Card>
        <Card><CardHeader title="Speaker diarization" action={<StatusBadge status={c.diarization.status} />} />
          <CardBody className="space-y-2">
            {sp.length === 0 ? <p className="text-xs text-ink-3">No speakers identified yet.</p> : sp.map(s => (
              <div key={s.speaker_id}><div className="mb-1 flex justify-between text-xs"><span className="text-ink-2">{s.speaker_id} · {s.role}</span><span className="text-ink-3">{fmtDuration(s.speaking_seconds)} · {s.turns} turns</span></div><ProgressBar value={s.speaking_seconds} max={total || 1} /></div>
            ))}
          </CardBody></Card>
      </div>
      {c.audio_intelligence ? <AudioResultView result={c.audio_intelligence} /> : <EmptyState title="No audio emotion / voice analysis" description="The Audio Emotion & Voice Analysis module has not returned a result for this call." />}
    </div>
  )
}

export function PolicyTab({ c, onSeek }: { c: CallAnalysis; onSeek: (t: number) => void }) {
  const m = c.policy_analysis.matches
  if (!m.length) return <EmptyState title="No policy matches" description="Retrieved policy and script requirements, with page and section citations, will be listed here." />
  return (
    <div className="space-y-3">
      {m.map(x => (
        <Card key={x.finding_id}><CardBody className="space-y-3">
          <div className="flex flex-wrap items-center gap-2"><Badge tone={MATCH_TONE[x.status]}>{MATCH_LABEL[x.status]}</Badge><ReviewBadge status={x.review_status} />
            <span className="text-xs text-ink-3">{x.document_name}{x.page != null ? ` · p.${x.page}` : ''}{x.section ? ` · ${x.section}` : ''}</span></div>
          <p className="text-sm text-ink"><span className="text-ink-3">Policy requirement: </span>{x.requirement}</p>
          {x.script_requirement && <p className="text-sm text-ink"><span className="text-ink-3">Script requirement: </span>{x.script_requirement}</p>}
          {x.evidence && <blockquote className="rounded-md border-l-2 border-brand/60 bg-surface px-3 py-2 text-xs text-ink-2">“{x.evidence}”{x.timestamp != null && <button className="ml-2 text-brand-2 hover:underline" onClick={() => onSeek(x.timestamp!)}>{fmtTime(x.timestamp)}</button>}</blockquote>}
          <ReviewActions findingId={x.finding_id} />
        </CardBody></Card>
      ))}
    </div>
  )
}

export function QualityTab({ c }: { c: CallAnalysis }) {
  const q = c.quality_evaluation
  if (!q.criteria.length) return <EmptyState title="Not scored yet" description="Criterion scores, weights and evidence appear once Conversation Quality has run." />
  const weighted = (x: { weight: number; score: number | null }) => (x.score == null ? null : (x.score * x.weight) / 100)
  return (
    <div className="space-y-4">
      <Card><CardBody className="flex flex-wrap items-center gap-6">
        <div><p className="text-[11px] uppercase tracking-wide text-ink-3">Overall score</p><p className="text-4xl font-semibold tabular-nums text-brand-2">{q.overall != null ? q.overall.toFixed(0) : '—'}</p></div>
        <div className="space-y-1.5"><Badge tone="brand">{q.rating ?? 'No rating'}</Badge><div><ReviewBadge status={q.review_status} /></div></div>
        <p className="max-w-md text-xs text-ink-3">Weights are configurable in Settings. This score covers one call and says nothing about long-term performance.</p>
      </CardBody></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        {q.criteria.map(k => (
          <Card key={k.id}><CardHeader title={k.label} subtitle={`Weight ${k.weight}%`} action={<span className="text-lg font-semibold tabular-nums">{k.score ?? '—'}</span>} />
            <CardBody className="space-y-3"><ProgressBar value={k.score ?? 0} />
              <p className="text-xs text-ink-3">Weighted contribution: {weighted(k) != null ? weighted(k)!.toFixed(1) : '—'} pts</p>
              <p className="text-sm text-ink-2">{k.explanation}</p>
              {k.evidence.map((e, i) => <blockquote key={i} className="rounded-md border-l-2 border-brand/60 bg-surface px-3 py-1.5 text-xs text-ink-2">“{e}”</blockquote>)}
            </CardBody></Card>
        ))}
      </div>
    </div>
  )
}

export function RiskTab({ c, onSeek }: { c: CallAnalysis; onSeek: (t: number) => void }) {
  const r = c.risk_analysis.findings
  if (!r.length) return <EmptyState title="No risk findings" description="Risks are distinct from ordinary quality issues. A low-quality call is not automatically a risk." />
  return (
    <div className="space-y-3">
      {r.map(x => (
        <Card key={x.finding_id}><CardBody className="space-y-3">
          <div className="flex flex-wrap items-center gap-2"><SeverityBadge severity={x.severity} /><Badge>{x.category}</Badge><ReviewBadge status={x.review_status} />
            {x.timestamp != null && <button className="text-xs text-brand-2 hover:underline" onClick={() => onSeek(x.timestamp!)}>{fmtTime(x.timestamp)}</button>}</div>
          <p className="text-sm font-medium">{x.result}</p>
          {x.evidence && <blockquote className="rounded-md border-l-2 border-risk-high/60 bg-surface px-3 py-2 text-xs text-ink-2">“{x.evidence}”</blockquote>}
          {x.explanation && <p className="text-xs text-ink-2">{x.explanation}</p>}
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-ink-3">{x.policy_ref && <span>Policy: {x.policy_ref}</span>}{x.confidence != null && <span>Detection confidence {(x.confidence * 100).toFixed(0)}% (uncalibrated)</span>}{x.recommended_action && <span>Recommended: {x.recommended_action}</span>}</div>
          <ReviewActions findingId={x.finding_id} />
        </CardBody></Card>
      ))}
    </div>
  )
}

export function SummaryTab({ c, onSeek }: { c: CallAnalysis; onSeek: (t: number) => void }) {
  const s = c.call_summary
  if (!s) return <EmptyState title="No summary yet" description="Executive summary, customer needs, commitments and follow-ups appear once summarisation has run." />
  return (
    <div className="space-y-4">
      <Card><CardHeader title="Executive summary" /><CardBody className="space-y-3"><p className="text-sm text-ink">{s.short}</p><p className="text-sm leading-relaxed text-ink-2">{s.detailed}</p></CardBody></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardBody className="space-y-4"><List title="Customer needs" items={s.customer_needs} /><List title="Concerns" items={s.concerns} /><List title="Objections raised" items={s.objections} /></CardBody></Card>
        <Card><CardBody className="space-y-4"><List title="Commitments made" items={s.commitments} /><List title="Follow-up actions" items={s.follow_ups} /><List title="Unresolved issues" items={s.unresolved} /><p className="text-sm"><span className="text-ink-3">Outcome: </span>{s.outcome ?? '—'}</p></CardBody></Card>
      </div>
      {s.timeline.length > 0 && <Card><CardHeader title="Conversation timeline" /><CardBody><ol className="space-y-2 border-l border-line pl-4">{s.timeline.map((t, i) => <li key={i} className="text-sm text-ink-2"><button className="mr-2 text-xs tabular-nums text-brand-2 hover:underline" onClick={() => onSeek(t.time)}>{fmtTime(t.time)}</button>{t.label}</li>)}</ol></CardBody></Card>}
    </div>
  )
}

export function CoachingTab({ c }: { c: CallAnalysis }) {
  const p = c.performance_insights
  if (!p) return <EmptyState title="No coaching insights yet" description="Strengths, improvement areas and practice activities appear here. Long-term conclusions need many calls, not one." />
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card><CardBody className="space-y-4"><List title="Strengths" items={p.strengths} /><List title="Areas to improve" items={p.improvements} /></CardBody></Card>
      <Card><CardBody className="space-y-4"><List title="Recommendations" items={p.recommendations} /><List title="Suggested practice" items={p.practice} />
        <div><h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-ink-3">Supervisor notes</h4><p className="text-sm text-ink-2">{p.supervisor_notes || '—'}</p></div><ReviewBadge status={p.review_status} /></CardBody></Card>
    </div>
  )
}
