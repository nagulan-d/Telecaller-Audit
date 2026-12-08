import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Badge } from '@/components/common/Badge'
import { Notice } from '@/components/common/Misc'
import { EmptyState } from '@/components/common/EmptyState'
import { DataTable } from '@/components/tables/DataTable'
import { fmtTime } from '@/utils/format'
import type { AudioAnalysisResult, AudioSpeaker } from '@/types'

const EMO_COLOR: Record<string, string> = { neutral: '#6B7871', positive_engaged: '#34D399', negative_agitated: '#F97316', negative_low: '#38BDF8', uncertain: '#3a4a43' }
const num = (v: unknown, d = 1, unit = '') => (typeof v === 'number' ? `${v.toFixed(d)}${unit}` : '—')

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return <div className="rounded-lg border border-line bg-surface/50 px-3 py-2"><p className="text-[10px] uppercase tracking-wide text-ink-3">{label}</p><p className="text-sm font-semibold tabular-nums">{value}</p>{hint && <p className="text-[10px] text-ink-3">{hint}</p>}</div>
}

function Timeline({ speakers, duration }: { speakers: AudioSpeaker[]; duration: number }) {
  return (
    <div className="space-y-3">
      {speakers.map(s => (
        <div key={s.speaker_id}>
          <p className="mb-1 text-xs text-ink-2">{s.speaker_id}{s.role ? ` · ${s.role}` : ''}</p>
          <div className="relative h-6 overflow-hidden rounded bg-surface">
            {s.emotion_segments.map(e => {
              const lab = e.status === 'predicted' ? e.mapped_label ?? 'uncertain' : 'uncertain'
              return <div key={e.segment_id} title={`${fmtTime(e.start_time)}–${fmtTime(e.end_time)} · ${e.status}${e.raw_label ? ` · ${e.raw_label}` : ''}${e.score != null ? ` (${(e.score * 100).toFixed(0)}%, uncalibrated)` : ''}`}
                className="absolute top-0 h-full opacity-90" style={{ left: `${(e.start_time / duration) * 100}%`, width: `${Math.max(0.4, ((e.end_time - e.start_time) / duration) * 100)}%`, background: EMO_COLOR[lab] ?? EMO_COLOR.uncertain }} />
            })}
          </div>
        </div>
      ))}
      <div className="flex flex-wrap gap-3 text-[11px] text-ink-3">{Object.entries(EMO_COLOR).map(([k, c]) => <span key={k} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: c }} />{k.replace('_', ' ')}</span>)}</div>
      <p className="text-[11px] text-ink-3">Blocks show model output for acoustic patterns, not a person’s actual feelings. Grey = uncertain / insufficient evidence / skipped.</p>
    </div>
  )
}

export function AudioResultView({ result }: { result: AudioAnalysisResult }) {
  const q = result.audio_quality
  const main = q.per_channel_or_mix.find(c => c.channel === 'mix') ?? q.per_channel_or_mix[0]
  const dur = result.analysis_metadata.audio_duration_s ?? Math.max(1, ...result.speakers.flatMap(s => s.emotion_segments.map(e => e.end_time)))
  return (
    <div className="space-y-5">
      <Notice tone="warn">{result.analysis_metadata.limitations_notice}</Notice>

      <Card>
        <CardHeader title="Recording quality" subtitle="A property of the line, kept separate from the speakers' voice" action={<Badge tone={q.quality_gate_passed ? 'brand' : 'high'}>{q.quality_gate_passed ? 'Quality gate passed' : 'Quality gate failed'}</Badge>} />
        <CardBody className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Metric label="Overall" value={q.recording_quality} />
            <Metric label="SNR (estimate)" value={num(main?.snr_db, 1, ' dB')} />
            <Metric label="Noise level" value={main?.noise_level ?? '—'} />
            <Metric label="Clipping" value={num((main?.clipping_ratio ?? 0) * 100, 2, ' %')} />
            <Metric label="Bandwidth" value={main?.bandwidth_95pct_hz ? `${main.bandwidth_95pct_hz} Hz` : '—'} hint={main?.original_sample_rate_hz ? `source ${main.original_sample_rate_hz} Hz` : undefined} />
          </div>
          {[...q.notes, ...(result.notes ?? [])].map((n, i) => <Notice key={i}>{n}</Notice>)}
        </CardBody>
      </Card>

      <Card><CardHeader title="Emotion timeline" subtitle="Per speaker · model outputs, uncalibrated" /><CardBody><Timeline speakers={result.speakers} duration={dur} /></CardBody></Card>

      {result.speakers.map(s => {
        const m = s.voice_metrics, p = m.pitch_hz ?? {}, e = m.energy ?? {}, r = m.speaking_rate ?? {}, pa = m.pauses ?? {}, st = m.stability ?? {}
        return (
          <Card key={s.speaker_id}>
            <CardHeader title={`${s.speaker_id}${s.role ? ` · ${s.role}` : ''}`} subtitle={`${num(s.total_speech_seconds, 1, ' s')} of clean single-speaker speech${s.role_confidence != null ? ` · role confidence ${(s.role_confidence * 100).toFixed(0)}%` : ''}`} />
            <CardBody className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Metric label="Pitch (mean)" value={num(p.mean, 0, ' Hz')} hint={p.reliable === false ? 'marked unreliable' : `variation ${p.variation_label ?? '—'}`} />
                <Metric label="Pitch range" value={p.min != null ? `${p.min}–${p.max} Hz` : '—'} hint={p.range_basis} />
                <Metric label="Speaking rate" value={num(r.wpm, 0, ' wpm')} hint={r.wpm == null ? r.reason : 'vs own baseline only'} />
                <Metric label="Loudness (rel.)" value={num(e.relative_to_call_median_db, 1, ' dB')} hint="includes mic gain" />
                <Metric label="Pauses ≥ short" value={String((pa.count_short ?? 0) + (pa.count_long ?? 0))} hint={`${pa.count_long ?? 0} long · ${num(pa.total_seconds, 1, ' s')} total`} />
                <Metric label="Response latency" value={num(m.response_latency_s?.median, 2, ' s')} hint="median" />
                <Metric label="Pitch variation (CV)" value={num(st.pitch_cv, 3)} hint="descriptive only" />
                <Metric label="Energy variation (CV)" value={num(st.energy_cv, 3)} hint="descriptive only" />
              </div>
              <div>
                <p className="mb-1.5 text-xs text-ink-3">Emotion distribution — share of analysed speech seconds ({num(s.emotion_distribution.coverage.analysed_seconds, 1, ' s')} of {num(s.emotion_distribution.coverage.total_speech_seconds, 1, ' s')} analysed)</p>
                {Object.keys(s.emotion_distribution.mapped_pct).length === 0 ? <p className="text-xs text-ink-3">No segment produced a prediction.</p> :
                  <div className="flex flex-wrap gap-2">{Object.entries(s.emotion_distribution.mapped_pct).map(([k, v]) => <Badge key={k}><span className="h-2 w-2 rounded-sm" style={{ background: EMO_COLOR[k] ?? '#3a4a43' }} />{k.replace('_', ' ')} {v}%</Badge>)}</div>}
              </div>
            </CardBody>
          </Card>
        )
      })}

      <Card>
        <CardHeader title="Voice events" subtitle="Timing co-occurrence only — no causal claims" />
        <DataTable rows={result.important_voice_events} rowKey={e => e.event_id} pageSize={6} emptyTitle="No voice events" columns={[
          { key: 't', header: 'Time', render: e => `${fmtTime(e.start_time)}–${fmtTime(e.end_time)}` },
          { key: 'type', header: 'Type', render: e => <Badge tone="info">{e.type.replace(/_/g, ' ')}</Badge> },
          { key: 'sp', header: 'Speaker', render: e => e.speaker_id ?? '—' },
          { key: 'chg', header: 'Measured change', render: e => <code className="text-[11px] text-ink-3">{JSON.stringify(e.measured_change)}</code> },
          { key: 'note', header: 'Note', render: e => <span className="text-ink-3">{e.context_note}</span> },
        ]} />
      </Card>

      <Card>
        <CardHeader title="Uncertain / excluded segments" subtitle="Never silently analysed" />
        {result.uncertain_segments.length === 0 ? <EmptyState compact title="Nothing excluded" /> :
          <DataTable rows={result.uncertain_segments.map((u, i) => ({ ...u, id: String(i) }))} rowKey={u => u.id} pageSize={6} columns={[
            { key: 't', header: 'Time', render: u => `${fmtTime(u.start_time)}–${fmtTime(u.end_time)}` },
            { key: 'sp', header: 'Speaker', render: u => u.speaker_id ?? '—' },
            { key: 'reason', header: 'Reason', render: u => <Badge>{u.reason.replace(/_/g, ' ')}</Badge> },
          ]} />}
      </Card>

      <p className="text-[11px] text-ink-3">Models: {result.analysis_metadata.models_used.map(m => `${m.submodule}: ${m.name ?? 'none'}${m.version ? ` (${m.version})` : ''}`).join(' · ')} · analysis v{result.analysis_metadata.analysis_version} · {result.analysis_metadata.generated_at}</p>
    </div>
  )
}
