import { useMemo, useState } from 'react'
import { SearchInput, Select } from '@/components/common/Fields'
import { Badge } from '@/components/common/Badge'
import { EmptyState } from '@/components/common/EmptyState'
import { fmtTime } from '@/utils/format'
import { cn } from '@/utils/cn'
import type { Finding, ProcessingStatus, Speaker, TranscriptSegment } from '@/types'

const PALETTE = ['#10B981', '#38BDF8', '#F59E0B', '#A78BFA']

function Highlight({ text, q }: { text: string; q: string }) {
  if (!q) return <>{text}</>
  const i = text.toLowerCase().indexOf(q.toLowerCase())
  if (i < 0) return <>{text}</>
  return <>{text.slice(0, i)}<mark className="rounded bg-brand/30 px-0.5 text-ink">{text.slice(i, i + q.length)}</mark>{text.slice(i + q.length)}</>
}

export function Transcript({ segments, speakers, findings, currentTime, onSeek, status, detail }:
  { segments: TranscriptSegment[]; speakers: Speaker[]; findings: Finding[]; currentTime: number; onSeek: (t: number) => void; status?: ProcessingStatus; detail?: string }) {
  const [spk, setSpk] = useState('')
  const [q, setQ] = useState('')
  const ids = useMemo(() => Array.from(new Set([...speakers.map(s => s.speaker_id), ...segments.map(s => s.speaker_id)])), [speakers, segments])
  const byId = useMemo(() => new Map(findings.map(f => [f.finding_id, f])), [findings])
  const shown = segments.filter(s => (!spk || s.speaker_id === spk) && (!q || s.text.toLowerCase().includes(q.toLowerCase())))
  const label = (id: string) => { const r = speakers.find(s => s.speaker_id === id)?.role; return r && r !== 'unknown' ? r.toUpperCase() : id }

  if (!segments.length) {
    const title = status === 'not_connected' ? 'ASR is not connected' : status === 'failed' ? 'Transcription failed' : 'No transcript'
    const description = detail ?? (status === 'processing' || status === 'queued'
      ? 'Transcription is still processing.'
      : 'Transcription has not produced segments for this call yet.')
    return <EmptyState kind={status === 'not_connected' ? 'not_connected' : status === 'failed' ? 'error' : 'empty'} title={title} description={description} />
  }
  return (
    <div>
      <div className="mb-3 grid gap-3 sm:grid-cols-[1fr_200px]">
        <SearchInput placeholder="Search within transcript…" value={q} onChange={e => setQ(e.target.value)} />
        <Select aria-label="Speaker" value={spk} onChange={e => setSpk(e.target.value)}><option value="">All speakers</option>{ids.map(id => <option key={id} value={id}>{label(id)}</option>)}</Select>
      </div>
      <ul className="space-y-2">
        {shown.map(s => {
          const color = PALETTE[ids.indexOf(s.speaker_id) % PALETTE.length]
          const active = currentTime >= s.start && currentTime < s.end
          return (
            <li key={s.segment_id}>
              <button onClick={() => onSeek(s.start)} className={cn('w-full rounded-lg border px-3.5 py-2.5 text-left transition-colors', active ? 'border-brand/60 bg-brand/10' : 'border-line bg-surface/40 hover:border-brand/30')}>
                <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="h-2 w-2 rounded-full" style={{ background: color }} />
                  <span className="font-semibold tracking-wide" style={{ color }}>{label(s.speaker_id)}</span>
                  <span className="tabular-nums text-ink-3">{fmtTime(s.start)}</span>
                  {s.language && <Badge>{s.language}</Badge>}
                  {s.confidence != null && <span className="text-ink-3">asr {(s.confidence * 100).toFixed(0)}%</span>}
                  {s.finding_ids?.map(id => byId.get(id)).filter(Boolean).map(f => <Badge key={f!.finding_id} tone="info">{f!.result}</Badge>)}
                </div>
                <p className="text-sm leading-relaxed text-ink"><Highlight text={s.text} q={q} /></p>
              </button>
            </li>
          )
        })}
        {!shown.length && <EmptyState compact title="No segments match" />}
      </ul>
    </div>
  )
}
