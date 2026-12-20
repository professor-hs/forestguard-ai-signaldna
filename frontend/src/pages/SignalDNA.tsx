/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, Empty, ErrorBox, Loading, PageHeader, useAsync } from '../components/ui'
import ObsDetail from '../components/ObsDetail'
import { api } from '../services/api'

const parts = [
  ['Audio fingerprint', 'MFCC (+delta), log-Mel band energies, spectral centroid/bandwidth/rolloff/flatness, YIN pitch statistics, onset rate and rhythm period. Optional learned embeddings are pending.'],
  ['Visual fingerprint', 'Colour/texture/edge embedding (or ResNet-18 features when IMAGE_BACKBONE=resnet18), blur, brightness and obstruction scores.'],
  ['Ecological fingerprint', 'Coordinates, habitat, date, and Open-Meteo weather when available. Context only, never identity evidence.'],
  ['Recurrence fingerprint', 'Distinct independent recordings, locations and time span of observations that cluster together.'],
]

export default function SignalDNA() {
  const { data, error, loading } = useAsync(() => api.get('/observations?page_size=100&sort=id&order=desc'), [])
  const [id, setId] = useState<number | null>(null)
  const sel = useAsync(() => (id ? api.get('/observations/' + id) : Promise.resolve(null)), [id])
  return (
    <>
      <PageHeader title="Signal DNA" sub="Multidimensional biological signature of each observation: acoustic, visual, ecological and recurrence fingerprints." />
      <div className="mb-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">{parts.map(([t, d]) => <Card key={t} title={t}><p className="text-xs text-mute">{d}</p></Card>)}</div>
      {loading ? <Loading /> : error ? <ErrorBox error={error} /> : data.items.length === 0 ? <Empty title="No observations to fingerprint" hint="Upload in the Audio or Image Laboratory." /> : (
        <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
          <Card title="Observations"><ul className="max-h-[560px] space-y-1 overflow-y-auto text-xs">{data.items.map((o: any) => <li key={o.id}><button onClick={() => setId(o.id)} className={`w-full rounded px-2 py-1.5 text-left ${id === o.id ? 'bg-emerald/10 text-emerald' : 'hover:bg-panel2'}`}>#{o.id} · {o.category || o.status} · {o.modalities.join('+') || 'meta'}</button></li>)}</ul></Card>
          <Card title="Fingerprint">{!id ? <div className="text-xs text-mute">Select an observation. Clusters are explored in <Link className="text-emerald underline" to="/clusters">Discovery Clusters</Link>.</div> : sel.loading ? <Loading /> : sel.error ? <ErrorBox error={sel.error} /> : <ObsDetail o={sel.data} />}</Card>
        </div>)}
    </>
  )
}
