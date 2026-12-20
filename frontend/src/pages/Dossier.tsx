/* eslint-disable @typescript-eslint/no-explicit-any */
import { useParams, Link } from 'react-router-dom'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowLeft, Download } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, ErrorBox, Kv, Loading, PageHeader, Stat, chartTip, useAsync, useToast } from '../components/ui'
import { api, fmt } from '../services/api'

export default function Dossier() {
  const { id } = useParams()
  const toast = useToast()
  const dos = useAsync(() => api.get(`/discoveries/${id}/dossier`), [id])
  const det = useAsync(() => api.get(`/discoveries/${id}`), [id])
  if (dos.loading || det.loading) return <Loading />
  if (dos.error || det.error) return <ErrorBox error={dos.error || det.error} />
  const d = dos.data, c = det.data, p = d.priority
  const setStatus = async (s: string) => { try { await api.patch(`/discoveries/${id}`, { investigation_status: s }); toast('ok', 'Status updated'); det.reload() } catch (e: any) { toast('err', e.message) } }
  return (
    <>
      <Link to="/clusters" className="mb-3 inline-flex items-center gap-1 text-xs text-mute hover:text-emerald"><ArrowLeft size={12} /> Clusters</Link>
      <PageHeader title={`Discovery Dossier · ${d['1_identifier']}`} sub={d.disclaimer}
        right={<><a href={`/api/discoveries/${id}/export?format=pdf`}><Btn><Download size={12} /> PDF</Btn></a><a href={`/api/discoveries/${id}/export?format=json`}><Btn><Download size={12} /> JSON</Btn></a></>} />
      {c.demo_data_members > 0 && <div className="mb-3"><DemoBadge /> <span className="text-xs text-warn">Contains demonstration/public sample data - not a field discovery.</span></div>}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Priority" value={fmt(p.score)} tone="lime" /><Stat label="Novelty" value={fmt(p.components.novelty)} /><Stat label="Recurrence" value={fmt(p.components.recurrence)} /><Stat label="Reliability" value={fmt(p.components.reliability)} /><Stat label="Observations" value={d['2_observation_count']} hint={`${d.cluster_stats.distinct_recordings} recordings · ${d.cluster_stats.n_locations} locations`} />
      </div>
      <Card className="mb-4" title="Priority formula"><div className="font-mono text-xs">{p.formula}</div><div className="mt-1 text-xs text-mute">weights: {Object.entries(p.weights).map(([k, v]: any) => `${k}=${v}`).join(', ')} (configurable via backend env)</div></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Cluster visualisation (member embedding)"><ResponsiveContainer height={240}><ScatterChart><CartesianGrid stroke="#263630" /><XAxis type="number" dataKey="x" stroke="#6b7f75" fontSize={11} /><YAxis type="number" dataKey="y" stroke="#6b7f75" fontSize={11} /><Tooltip {...chartTip} /><Scatter data={c.members} fill="#a5d86a" /></ScatterChart></ResponsiveContainer></Card>
        <Card title="Similarity to known species">{Object.keys(d['8_similarity_to_known_species']).length === 0 ? <div className="text-xs text-warn">Unavailable: no reference library (need ≥2 labelled samples per species).</div> : Object.entries(d['8_similarity_to_known_species']).map(([m, v]: any) => <div key={m} className="mb-2 text-xs"><b>{m}</b> (tau {fmt(v.tau)}, {v.calibration}) {v.nearest.map(([n, s]: any) => <div key={n} className="flex justify-between"><i>{n}</i><span className="font-mono">{fmt(s)}</span></div>)}</div>)}</Card>
        <Card title="Acoustic fingerprint">{Object.keys(d['5_acoustic_fingerprint']).length ? <Kv data={Object.fromEntries(Object.entries(d['5_acoustic_fingerprint']).map(([k, v]: any) => [k, `${fmt(v.mean, 2)} ± ${fmt(v.std, 2)} (n=${v.n})`]))} /> : <div className="text-xs text-mute">No audio evidence.</div>}</Card>
        <Card title="Visual fingerprint">{Object.keys(d['6_visual_fingerprint']).length ? <Kv data={Object.fromEntries(Object.entries(d['6_visual_fingerprint']).map(([k, v]: any) => [k, `${fmt(v.mean, 2)} ± ${fmt(v.std, 2)} (n=${v.n})`]))} /> : <div className="text-xs text-mute">No image evidence.</div>}</Card>
        <Card title="Environmental context"><div className="text-xs">habitats: {d['7_environmental_context'].habitats.join(', ') || 'not recorded'}</div><div className="mt-1 text-xs text-mute">{d['7_environmental_context'].note}</div>{d['7_environmental_context'].weather_records.slice(0, 4).map((w: any) => <div key={w.observation_id} className="mt-1 font-mono text-[11px] text-mute">#{w.observation_id}: {w.weather.temperature_c}°C · {w.weather.relative_humidity_pct}% RH · {w.weather.precipitation_mm} mm</div>)}</Card>
        <Card title="Uncertainty"><ul className="list-disc space-y-1 pl-4 text-xs">{d['12_uncertainty'].map((u: string) => <li key={u}>{u}</li>)}</ul></Card>
        <Card title="Missing evidence"><ul className="list-disc space-y-1 pl-4 text-xs">{d['14_missing_evidence'].map((u: string) => <li key={u}>{u}</li>)}</ul></Card>
        <Card title="Recommended scientific investigation"><ul className="list-disc space-y-1 pl-4 text-xs">{d['15_recommended_investigation'].map((u: string) => <li key={u}>{u}</li>)}</ul>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs"><span className="text-mute">Investigation:</span><Badge>{c.investigation_status}</Badge>{['in_review', 'verified_known', 'rejected'].map((s) => <Btn key={s} onClick={() => setStatus(s)}>{s}</Btn>)}</div></Card>
      </div>
      <Card className="mt-4" title="Evidence (audio / image)">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{d.evidence.map((e: any) => (
          <div key={e.observation_id} className="rounded border border-line p-2 text-[11px]">
            <div className="mb-1 flex justify-between"><b>#{e.observation_id}</b>{e.is_demo && <DemoBadge />}</div>
            {e.image_url && <img src={e.image_url} className="mb-1 h-32 w-full rounded object-cover" />}
            {e.spectrogram_url && <img src={e.spectrogram_url} className="mb-1 w-full rounded" />}
            {e.audio_url && <audio controls src={e.audio_url} className="w-full" />}
            <div className="mt-1 text-mute">{e.source} · {e.license} · novelty {fmt(e.novelty)}</div>
            {e.source_url && <a className="text-emerald underline" href={e.source_url} target="_blank">source</a>}
          </div>))}</div>
      </Card>
    </>
  )
}
