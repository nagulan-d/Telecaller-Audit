import type { MouseEvent as ReactMouseEvent } from 'react'
import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { Pause, Play, Volume2, VolumeX } from 'lucide-react'
import { fmtTime } from '@/utils/format'
import { EmptyState } from '@/components/common/EmptyState'
import { API_BASE } from '@/services/api'

export interface AudioPlayerHandle { seek: (t: number) => void; play: () => void }
interface Props { src: string | null; onTime?: (t: number) => void }

/** Real <audio> player. The waveform is computed from the actual decoded audio (not decoration);
 *  if decoding is impossible (e.g. cross-origin without CORS) it falls back to a plain progress bar. */
export const AudioPlayer = forwardRef<AudioPlayerHandle, Props>(function AudioPlayer({ src, onTime }, ref) {
  const resolvedSrc = src?.startsWith('/') && API_BASE ? `${API_BASE}${src}` : src
  const el = useRef<HTMLAudioElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [playing, setPlaying] = useState(false)
  const [t, setT] = useState(0)
  const [dur, setDur] = useState(0)
  const [rate, setRate] = useState(1)
  const [vol, setVol] = useState(1)
  const [peaks, setPeaks] = useState<number[] | null>(null)

  useImperativeHandle(ref, () => ({
    seek: (x: number) => { if (el.current) { el.current.currentTime = x; setT(x) } },
    play: () => { void el.current?.play() },
  }))

  useEffect(() => {
    setPeaks(null); setT(0); setPlaying(false)
    if (!resolvedSrc) return
    let alive = true
    ;(async () => {
      try {
        const buf = await (await fetch(resolvedSrc)).arrayBuffer()
        const ctx = new AudioContext()
        const audio = await ctx.decodeAudioData(buf)
        void ctx.close()
        const ch = audio.getChannelData(0), n = 160, step = Math.floor(ch.length / n) || 1
        const p: number[] = []
        for (let i = 0; i < n; i++) { let m = 0; for (let j = i * step; j < Math.min(ch.length, (i + 1) * step); j += 8) m = Math.max(m, Math.abs(ch[j])); p.push(m) }
        const mx = Math.max(...p, 1e-6)
        if (alive) setPeaks(p.map(v => v / mx))
      } catch { if (alive) setPeaks(null) }
    })()
    return () => { alive = false }
  }, [resolvedSrc])

  const draw = useCallback(() => {
    const c = canvas.current
    if (!c || !peaks) return
    const dpr = window.devicePixelRatio || 1
    const w = c.clientWidth, h = c.clientHeight
    c.width = w * dpr; c.height = h * dpr
    const g = c.getContext('2d')!
    g.scale(dpr, dpr); g.clearRect(0, 0, w, h)
    const bw = w / peaks.length, prog = dur ? t / dur : 0
    peaks.forEach((p, i) => {
      g.fillStyle = i / peaks.length < prog ? '#10B981' : '#2f4a40'
      const bh = Math.max(2, p * (h - 6))
      g.fillRect(i * bw + 1, (h - bh) / 2, Math.max(1, bw - 2), bh)
    })
  }, [peaks, t, dur])
  useEffect(draw, [draw])

  if (!resolvedSrc) return <EmptyState compact title="No audio source" description="The recording URL is provided by the backend (audio.url). Nothing is playable until then." />

  const seekFromClick = (e: ReactMouseEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const x = ((e.clientX - r.left) / r.width) * dur
    if (el.current && isFinite(x)) { el.current.currentTime = x; setT(x) }
  }
  return (
    <div className="space-y-3">
      <audio ref={el} src={resolvedSrc} preload="metadata"
        onLoadedMetadata={e => setDur(e.currentTarget.duration)}
        onTimeUpdate={e => { setT(e.currentTarget.currentTime); onTime?.(e.currentTarget.currentTime) }}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
      {peaks
        ? <canvas ref={canvas} className="h-16 w-full cursor-pointer rounded-lg bg-surface" onClick={seekFromClick} aria-label="Waveform" />
        : <div className="h-2 w-full cursor-pointer overflow-hidden rounded-full bg-surface" onClick={seekFromClick}><div className="h-full bg-brand" style={{ width: `${dur ? (t / dur) * 100 : 0}%` }} /></div>}
      <div className="flex flex-wrap items-center gap-3">
        <button className="flex h-9 w-9 items-center justify-center rounded-full bg-brand text-bg hover:bg-brand-2" aria-label={playing ? 'Pause' : 'Play'}
          onClick={() => (playing ? el.current?.pause() : void el.current?.play())}>{playing ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />}</button>
        <span className="text-xs tabular-nums text-ink-2">{fmtTime(t)} / {fmtTime(dur)}</span>
        <select aria-label="Playback speed" value={rate} onChange={e => { const r = Number(e.target.value); setRate(r); if (el.current) el.current.playbackRate = r }}
          className="h-8 rounded-lg border border-line bg-surface px-2 text-xs text-ink">
          {[0.5, 0.75, 1, 1.25, 1.5, 2].map(r => <option key={r} value={r}>{r}×</option>)}
        </select>
        <div className="ml-auto flex items-center gap-2">
          <button aria-label="Mute" onClick={() => { const v = vol ? 0 : 1; setVol(v); if (el.current) el.current.volume = v }} className="text-ink-3 hover:text-ink">{vol ? <Volume2 size={16} /> : <VolumeX size={16} />}</button>
          <input aria-label="Volume" type="range" min={0} max={1} step={0.05} value={vol} className="w-24 accent-emerald-500"
            onChange={e => { const v = Number(e.target.value); setVol(v); if (el.current) el.current.volume = v }} />
        </div>
      </div>
    </div>
  )
})
