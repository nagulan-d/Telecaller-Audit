import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Tabs } from '@/components/common/Tabs'
import { ResourceGate } from '@/components/common/ResourceGate'
import { OriginBanner } from '@/components/common/Misc'
import { AudioPlayer, type AudioPlayerHandle } from '@/components/audio-player/AudioPlayer'
import { Transcript } from '@/components/call-analysis/Transcript'
import { CallList } from '@/components/call-analysis/CallList'
import * as T from '@/components/call-analysis/WorkspaceTabs'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import type { CallAnalysis } from '@/types'

/** /analysis — pick a call to open its workspace. */
export function CallAnalysisIndex() {
  return (
    <>
      <PageHeader title="AI Call Analysis" subtitle="Select a completed call to open its unified workspace: transcript, NLP, audio, policy, quality, risk, summary and coaching in one place." />
      <CallList title="Select a call" />
    </>
  )
}

const TABS = [
  { id: 'overview', label: 'Overview' }, { id: 'transcript', label: 'Transcript' }, { id: 'nlp', label: 'NLP Intelligence' }, { id: 'audio', label: 'Audio Intelligence' },
  { id: 'policy', label: 'Policy & Script' }, { id: 'quality', label: 'Quality' }, { id: 'risk', label: 'Risk & Anomaly' }, { id: 'summary', label: 'Summary' }, { id: 'coaching', label: 'Coaching' },
]

const isCallProcessing = (call: CallAnalysis) =>
  Object.values(call.processing_status).some(status => status === 'queued' || status === 'processing')

/** /calls/:callId — unified analysis workspace. */
export function CallWorkspace() {
  const { callId = '' } = useParams()
  const state = useResource(() => api.getCall(callId), [callId], isCallProcessing)
  return (
    <>
      <Link to="/calls" className="mb-3 inline-flex items-center gap-1 text-xs text-ink-3 hover:text-ink-2"><ArrowLeft size={13} /> Back to calls</Link>
      <PageHeader title={`Call ${callId}`} subtitle="Unified analysis workspace" />
      <ResourceGate state={state} what="call analysis" emptyTitle="Call not found">{c => <Workspace c={c} />}</ResourceGate>
    </>
  )
}

function Workspace({ c }: { c: CallAnalysis }) {
  const [tab, setTab] = useState('overview')
  const [time, setTime] = useState(0)
  const player = useRef<AudioPlayerHandle>(null)
  const seek = (t: number) => { player.current?.seek(t); player.current?.play() }
  const counts: Record<string, number> = { nlp: c.nlp_intelligence.findings.length, policy: c.policy_analysis.matches.length, risk: c.risk_analysis.findings.length }
  return (
    <div className="space-y-4">
      <OriginBanner origin={c.data_origin} />
      <Card><CardHeader title="Recording" /><CardBody><AudioPlayer ref={player} src={c.audio.url} onTime={setTime} /></CardBody></Card>
      <Tabs tabs={TABS.map(t => ({ ...t, count: counts[t.id] || undefined }))} value={tab} onChange={setTab} />
      <div className="pt-1">
        {tab === 'overview' && <T.OverviewTab c={c} />}
        {tab === 'transcript' && <Transcript segments={c.transcription.segments} speakers={c.diarization.speakers} findings={c.nlp_intelligence.findings} currentTime={time} onSeek={seek} status={c.transcription.status} detail={c.transcription.detail} />}
        {tab === 'nlp' && <T.NlpTab c={c} onSeek={seek} />}
        {tab === 'audio' && <T.AudioTab c={c} />}
        {tab === 'policy' && <T.PolicyTab c={c} onSeek={seek} />}
        {tab === 'quality' && <T.QualityTab c={c} />}
        {tab === 'risk' && <T.RiskTab c={c} onSeek={seek} />}
        {tab === 'summary' && <T.SummaryTab c={c} onSeek={seek} />}
        {tab === 'coaching' && <T.CoachingTab c={c} />}
      </div>
    </div>
  )
}
