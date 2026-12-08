import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileAudio, Sparkles, UploadCloud, X } from 'lucide-react'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import { Field, Input, Select } from '@/components/common/Fields'
import { Notice } from '@/components/common/Misc'
import { AudioPlayer } from '@/components/audio-player/AudioPlayer'
import { api, NotConnectedError } from '@/services/api'
import { LANGUAGES } from '@/config/ui'
import { AUDIO_RULE, validateFile } from '@/utils/files'
import { fmtBytes } from '@/utils/format'
import { cn } from '@/utils/cn'

export function UploadPanel({ onUploaded }: { onUploaded?: () => void }) {
  const navigate = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [url, setUrl] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const [msg, setMsg] = useState<{ kind: 'ok' | 'warn'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [f, setF] = useState({ call_id: '', telecaller: '', customer: '', campaign: '', language: '' })

  useEffect(() => { if (!file) { setUrl(null); return } const u = URL.createObjectURL(file); setUrl(u); return () => URL.revokeObjectURL(u) }, [file])

  const pick = (x: File | undefined) => {
    setMsg(null)
    if (!x) return
    const e = validateFile(x, AUDIO_RULE)
    setErr(e); setFile(e ? null : x)
  }
  const ready = !!file && f.call_id.trim() && f.telecaller.trim() && f.customer.trim()

  const uploadAndAnalyze = async (openAnalysis: boolean) => {
    if (!file) return
    setBusy(true); setMsg(null)
    const fd = new FormData()
    const callId = f.call_id.trim() || `CALL_${Date.now()}`
    const telecaller = f.telecaller.trim() || 'Telecaller_1'
    const customer = f.customer.trim() || 'Customer_1'
    fd.append('file', file)
    fd.append('call_id', callId)
    fd.append('telecaller', telecaller)
    fd.append('customer', customer)
    if (f.campaign.trim()) fd.append('campaign', f.campaign.trim())
    if (f.language) fd.append('language', f.language)
    try {
      const r = await api.uploadCall(fd)
      setMsg({ kind: 'ok', text: `Uploaded. Job ${r.job_id} created for call ${r.call_id}.` })
      setFile(null); setF({ call_id: '', telecaller: '', customer: '', campaign: '', language: '' }); onUploaded?.()
      if (openAnalysis) navigate(`/calls/${encodeURIComponent(r.call_id)}`)
    } catch (e) {
      setMsg({ kind: 'warn', text: e instanceof NotConnectedError ? 'File passed validation, but the backend is not connected, so nothing was uploaded or processed.' : `Upload failed: ${(e as Error).message}` })
    } finally { setBusy(false) }
  }

  const submit = () => uploadAndAnalyze(false)

  return (
    <Card>
      <CardHeader title="Upload call recording" subtitle="All file types · validated in the browser before sending" icon={<UploadCloud size={16} />} />
      <CardBody className="grid gap-5 lg:grid-cols-2">
        <div>
          <div role="button" tabIndex={0} onClick={() => input.current?.click()} onKeyDown={e => e.key === 'Enter' && input.current?.click()}
            onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={e => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]) }}
            className={cn('flex min-h-[150px] cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 text-center transition-colors', drag ? 'border-brand bg-brand/5' : 'border-line hover:border-brand/50')}>
            <UploadCloud className="text-brand-2" size={26} />
            <p className="text-sm text-ink-2">Drag & drop a recording, or <span className="text-brand-2">browse</span></p>
            <p className="text-xs text-ink-3">All file types — up to {AUDIO_RULE.maxMB} MB</p>
            <input ref={input} type="file" accept="audio/*,*/*" className="hidden" onChange={e => { pick(e.target.files?.[0]); e.target.value = '' }} />
          </div>
          {err && <p className="mt-2 text-xs text-risk-critical">{err}</p>}
          {file && (
            <div className="mt-3 space-y-3 rounded-lg border border-line bg-surface p-3">
              <div className="flex items-center gap-2 text-sm"><FileAudio size={16} className="text-brand-2" /><span className="truncate">{file.name}</span><span className="text-xs text-ink-3">{fmtBytes(file.size)}</span>
                <button className="ml-auto text-ink-3 hover:text-ink" onClick={() => setFile(null)} aria-label="Remove file"><X size={15} /></button></div>
              <AudioPlayer src={url} />
            </div>
          )}
        </div>
        <div className="grid content-start gap-3 sm:grid-cols-2">
          <Field label="Call ID *"><Input value={f.call_id} onChange={e => setF({ ...f, call_id: e.target.value })} placeholder="e.g. CALL_001" /></Field>
          <Field label="Telecaller name / ID *"><Input value={f.telecaller} onChange={e => setF({ ...f, telecaller: e.target.value })} /></Field>
          <Field label="Customer reference *"><Input value={f.customer} onChange={e => setF({ ...f, customer: e.target.value })} /></Field>
          <Field label="Campaign / call type"><Input value={f.campaign} onChange={e => setF({ ...f, campaign: e.target.value })} /></Field>
          <Select label="Language (optional)" value={f.language} onChange={e => setF({ ...f, language: e.target.value })}>
            <option value="">Auto-detect</option>{LANGUAGES.map(l => <option key={l}>{l}</option>)}
          </Select>
          <div className="flex items-end gap-2 sm:col-span-2">
            <Button variant="secondary" className="flex-1" disabled={!ready || busy} onClick={submit}>{busy ? 'Uploading…' : 'Upload recording'}</Button>
            <Button variant="primary" className="flex-1" disabled={!file || busy} onClick={() => uploadAndAnalyze(true)}>
              <Sparkles size={15} />{busy ? 'Analyzing…' : 'Run Analysis'}
            </Button>
          </div>
          {msg && <div className="sm:col-span-2"><Notice tone={msg.kind === 'ok' ? 'info' : 'warn'}>{msg.text}</Notice></div>}
        </div>
      </CardBody>
    </Card>
  )
}
