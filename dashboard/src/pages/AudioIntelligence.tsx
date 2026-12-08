import { useRef, useState } from 'react'
import { FileJson, UploadCloud } from 'lucide-react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Tabs } from '@/components/common/Tabs'
import { Button } from '@/components/common/Button'
import { Input, Field } from '@/components/common/Fields'
import { EmptyState } from '@/components/common/EmptyState'
import { Notice } from '@/components/common/Misc'
import { AudioResultView } from '@/components/ai-intelligence/AudioResultView'
import { api, NotConnectedError } from '@/services/api'
import type { AudioAnalysisResult } from '@/types'

const TABS = [{ id: 'emotion', label: 'Audio Emotion & Voice' }, { id: 'asr', label: 'ASR' }, { id: 'diar', label: 'Speaker Diarization' }]

function isAudioResult(x: any): x is AudioAnalysisResult {
  return x && Array.isArray(x.speakers) && x.audio_quality && x.analysis_metadata
}

export default function AudioIntelligence() {
  const [tab, setTab] = useState('emotion')
  const [result, setResult] = useState<AudioAnalysisResult | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [callId, setCallId] = useState('')
  const file = useRef<HTMLInputElement>(null)

  const load = async (f: File | undefined) => {
    if (!f) return
    try {
      const j = JSON.parse(await f.text())
      if (!isAudioResult(j)) throw new Error('This is not an Audio Emotion & Voice Analysis result.json (missing speakers / audio_quality / analysis_metadata).')
      setResult(j); setMsg(null)
    } catch (e) { setResult(null); setMsg((e as Error).message) }
  }
  const fetchRemote = async () => {
    try { setResult(await api.audioResult(callId.trim())); setMsg(null) }
    catch (e) { setMsg(e instanceof NotConnectedError ? 'Backend not connected. Import a result.json file instead.' : (e as Error).message) }
  }
  return (
    <>
      <PageHeader title="Audio Intelligence" subtitle="ASR, speaker diarization, audio emotion and voice quality. Emotion output describes acoustic patterns, not a person’s actual emotional state." />
      <Tabs tabs={TABS} value={tab} onChange={setTab} />
      <div className="pt-5">
        {tab === 'emotion' && (
          <div className="space-y-5">
            <Card><CardHeader title="Load an analysis" subtitle="Import a result.json produced by the Audio Emotion & Voice Analysis module, or fetch one by call ID" icon={<FileJson size={16} />} />
              <CardBody className="flex flex-wrap items-end gap-3">
                <Button onClick={() => file.current?.click()}><UploadCloud size={15} /> Import result.json</Button>
                <input ref={file} type="file" accept=".json,application/json" className="hidden" onChange={e => { void load(e.target.files?.[0]); e.target.value = '' }} />
                <Field label="Call ID"><Input value={callId} onChange={e => setCallId(e.target.value)} placeholder="CALL_001" /></Field>
                <Button disabled={!callId.trim()} onClick={fetchRemote}>Fetch from backend</Button>
              </CardBody></Card>
            {msg && <Notice tone="warn">{msg}</Notice>}
            {result ? <AudioResultView result={result} /> : <Card><EmptyState title="No audio analysis loaded" description="Everything shown here is rendered from the file or backend response — nothing is built in." /></Card>}
          </div>
        )}
        {tab === 'asr' && <Card><EmptyState kind="not_connected" title="ASR results are per call" description="Open a call from AI Call Analysis → Transcript for timestamped, speaker-labelled text, language and confidence once ASR has run." /></Card>}
        {tab === 'diar' && <Card><EmptyState kind="not_connected" title="Diarization results are per call" description="Open a call from AI Call Analysis → Audio Intelligence for the speaker timeline, speaking duration and turn counts." /></Card>}
      </div>
    </>
  )
}
