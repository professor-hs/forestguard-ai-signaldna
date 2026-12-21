/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Badge, Btn, DemoBadge, Kv, useAsync, useToast } from './ui'
import { api, fmt } from '../services/api'

/** Full evidence view of one observation: media, fingerprint, per-modality open-set scores, ecological plausibility, and separate human review. */
export default function ObsDetail({ o }: { o: any }) {
  const toast = useToast()
  const a = o.analysis || {}
  const dec = a.decision || {}
  const pm = dec.per_modality || {}
  const plaus = a.ecological_plausibility
  const imgQ = o.quality?.image
  const revs = useAsync(() => api.get(`/reviews?observation_id=${o.id}`), [o.id])
  const [reviewer, setReviewer] = useState('Field Scientist')
  const [note, setNote] = useState('')
  const submitReview = async (decision: string) => {
    try {
      await api.post('/reviews', { observation_id: o.id, reviewer, decision, notes: note })
      setNote(''); toast('ok', `Review saved (${decision}); original model prediction preserved.`); revs.reload()
    } catch (e: any) { toast('err', e.message) }
  }
  return (
    <div className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm">#{o.id}</span><Badge tone={o.category}>{o.category || 'pending'}</Badge>
        {o.is_demo && <DemoBadge />}{o.label && <span>label: <i>{o.label}</i></span>}
        {o.predicted_species && <span>nearest: <i>{o.predicted_species}</i></span>}
      </div>
      {imgQ?.insufficient_visual_evidence && <div className="rounded border border-warn/60 bg-warn/10 p-2.5 text-warn">{imgQ.insufficient_reason}</div>}
      {dec.reason && <div className="rounded border border-line bg-panel2 p-3"><b>Why:</b> {dec.reason}</div>}
      {plaus && (
        <div className="rounded border border-line p-3">
          <div className="mb-1 flex items-center justify-between"><h4 className="font-semibold uppercase tracking-wider text-mute">Ecological plausibility</h4><Badge tone={plaus.status === 'unusual_context_review' ? 'ambiguous' : 'known'}>{plaus.status}</Badge></div>
          <div className="text-mute">{plaus.uncertainty}</div>
          {plaus.supporting?.length > 0 && <div className="mt-1 text-emerald">Supporting: {plaus.supporting.join(' ')}</div>}
          {plaus.contradictory?.length > 0 && <div className="mt-1 text-warn">Review flag: {plaus.contradictory.join(' ')}</div>}
          {plaus.missing_context?.length > 0 && <div className="mt-1 text-mute">Missing context: {plaus.missing_context.join('; ')}</div>}
        </div>
      )}
      <div className="grid gap-3 md:grid-cols-2">
        {o.image_url && <img src={o.image_url} alt="observation" className="max-h-56 rounded border border-line object-contain" />}
        {o.spectrogram_url && <div><img src={o.spectrogram_url} alt="spectrogram" className="w-full rounded border border-line" /><div className="mt-1 text-mute">log-Mel spectrogram (derived; original preserved)</div></div>}
      </div>
      {o.audio_url && <audio controls src={o.audio_url} className="w-full" />}
      <div className="grid gap-4 md:grid-cols-2">
        <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Modalities</h4>
          <Kv data={{ used: (dec.modalities_used || []).join(', ') || 'none', available: (o.modalities || []).join(', ') || 'none', missing: (dec.modalities_missing || []).join(', ') || 'none', 'note': 'missing modality is not negative evidence' }} /></div>
        <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Scores</h4>
          <Kv data={{ novelty: fmt(o.novelty_score), confidence: fmt(o.confidence), noise_type: o.noise_type || 'n/a', quality: fmt(o.quality_score) }} /></div>
      </div>
      {Object.keys(pm).length > 0 && (
        <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Open-set evidence per modality</h4>
          {Object.entries(pm).map(([m, r]: any) => (
            <div key={m} className="mb-2 rounded border border-line p-2"><b>{m}</b>: {r.available ? <>best <i>{r.species}</i> · sim {fmt(r.similarity)} · tau {fmt(r.tau)} ({r.calibration}) · novelty {fmt(r.novelty)}</> : <span className="text-mute">{r.reason}</span>}</div>
          ))}</div>
      )}
      {a.audio_descriptors && <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Acoustic fingerprint</h4><Kv data={Object.fromEntries(Object.entries(a.audio_descriptors).map(([k, v]) => [k, fmt(v, 3)]))} /></div>}
      {a.noise && <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Environmental noise analysis</h4>
        <div className="mb-1">verdict: <Badge tone="noise">{a.noise.verdict}</Badge> <span className="text-mute">{a.noise.method}</span></div>
        <Kv data={Object.fromEntries(Object.entries(a.noise.scores).map(([k, v]) => [k, fmt(v)]))} /></div>}
      {a.overlap && <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Overlapping-call analysis</h4>
        <div>overlap fraction {fmt(a.overlap.overlap_fraction)} · {a.overlap.overlap_regions.length} region(s) · <span className="text-warn">{a.overlap.method}</span></div></div>}
      {o.quality && <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Quality</h4><Kv data={Object.fromEntries(Object.entries(o.quality).map(([k, v]: any) => [k, `score ${fmt(v.quality_score)} ${v.issues?.length ? '· ' + v.issues.join(', ') : ''}`]))} /></div>}
      {o.weather?.data && <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Weather context (Open-Meteo)</h4><Kv data={o.weather.data} /><div className="text-mute">Context only - weather does not indicate identity.</div></div>}
      <div><h4 className="mb-1 font-semibold uppercase tracking-wider text-mute">Provenance</h4>
        <Kv data={{ source: o.source, licence: o.license, attribution: o.attribution, url: o.source_url, lat: o.lat, lon: o.lon, observed_at: o.observed_at, group: o.group_id, error: o.error }} /></div>
      <div className="rounded border border-line p-3">
        <h4 className="mb-2 font-semibold uppercase tracking-wider text-mute">Field Scientist Review (original model output preserved)</h4>
        <div className="mb-2 flex flex-wrap gap-2">
          <input className="w-36" value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Reviewer name" />
          <input className="flex-1" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Review note / evidence comment" />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {['accepted', 'rejected', 'unresolved', 'confirmed_unknown_candidate'].map((d) => <Btn key={d} onClick={() => submitReview(d)}>{d}</Btn>)}
        </div>
        {revs.data?.items?.length > 0 && (
          <div className="mt-2 space-y-1">{revs.data.items.map((r: any) => (
            <div key={r.id} className="rounded bg-panel2 px-2 py-1 text-[11px]"><b>{r.reviewer}</b>: <Badge>{r.decision}</Badge> {r.notes} <span className="text-mute">(model was {r.original_model_category}/{r.original_model_species || '—'})</span></div>
          ))}</div>
        )}
      </div>
    </div>
  )
}
