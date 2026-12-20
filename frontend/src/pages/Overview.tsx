/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Play } from 'lucide-react'
import { Btn, Card, ErrorBox, Loading, PageHeader, Stat, catColors, chartTip, useAsync, useToast } from '../components/ui'
import { api, pollJob } from '../services/api'
import GeoMini from '../maps/GeoMini'

const axis = { stroke: '#6b7f75', fontSize: 11 }

export default function Overview() {
  const { data: d, error, loading, reload } = useAsync(() => api.get('/dashboard'), [])
  const toast = useToast()
  const [job, setJob] = useState<any>(null)
  const [running, setRunning] = useState(false)

  const expedition = async () => {
    setRunning(true)
    try {
      const { job_id } = await api.post('/demo/expedition', {})
      const j = await pollJob(job_id, setJob)
      if (j.status === 'completed') { toast('ok', 'Expedition complete (DEMO DATA).'); reload() } else toast('err', j.message || 'Expedition failed')
    } catch (e: any) { toast('err', e.message) } finally { setRunning(false) }
  }

  if (loading && !d) return <Loading />
  if (error) return <ErrorBox error={error} retry={reload} />
  const c = d.cards
  const cats = Object.entries(d.categories).map(([name, value]) => ({ name, value }))
  const empty = c.total_observations === 0
  return (
    <>
      <PageHeader title="Overview" sub="Biological signature fingerprinting and open-set discovery. Every figure below is computed from stored observations."
        right={<Btn kind="primary" onClick={expedition} disabled={running}><Play size={13} /> {running ? 'EXPEDITION RUNNING' : 'RUN DISCOVERY EXPEDITION'}</Btn>} />
      {job && running && (
        <Card className="mb-4" title="Expedition progress (DEMO DATA - public iNaturalist sample)">
          <div className="h-1.5 overflow-hidden rounded bg-panel2"><div className="h-full bg-emerald transition-all" style={{ width: `${(job.progress || 0) * 100}%` }} /></div>
          <div className="mt-2 text-xs text-mute">{job.message}</div>
        </Card>
      )}
      {job?.status === 'failed' && <div className="mb-4"><ErrorBox error={{ message: job.message }} /></div>}
      {job?.status === 'completed' && job.result?.heldout_evaluation && (
        <Card className="mb-4" title="Last expedition - held-out validation (withheld iNaturalist IDs, unseen by the model)">
          <div className="flex flex-wrap gap-4 text-xs">
            {job.result.heldout_evaluation.map((e: any) => <Link key={e.cluster} to="/clusters" className="rounded border border-line px-3 py-2 hover:border-emerald"><b>{e.cluster}</b> · {e.size} obs · dominant {e.dominant_withheld_taxon} · purity {(e.purity * 100).toFixed(0)}%</Link>)}
            {job.result.heldout_evaluation.length === 0 && <span className="text-mute">No clusters formed from this sample.</span>}
          </div>
        </Card>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Total observations" value={c.total_observations} hint={c.demo_observations ? `${c.demo_observations} DEMO DATA` : undefined} />
        <Stat label="Known species obs." value={c.known} />
        <Stat label="Unknown signatures" value={c.unknown_signatures} tone="lime" />
        <Stat label="Active clusters" value={c.active_clusters} tone="lime" />
        <Stat label="Audio analysed" value={c.audio_analysed} />
        <Stat label="Images analysed" value={c.images_analysed} />
        <Stat label="Pending investigations" value={c.pending_investigations} tone="warn" />
        <Stat label="Model status" value={Object.keys(c.model_status).length ? `${Object.keys(c.model_status).length} registered` : 'none trained'} hint={Object.entries(c.model_status).map(([k, v]: any) => `${k} v${v.version}`).join(', ') || 'Train or import a model'} />
      </div>
      {empty && <div className="mt-4 rounded-lg border border-dashed border-line p-4 text-sm text-mute">No observations yet. Upload data in <Link className="text-emerald underline" to="/datasets">Dataset Studio</Link> or the Audio/Image Laboratory, or run the demo expedition above (public iNaturalist photos, clearly labelled DEMO DATA).</div>}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Observation trends"><ResponsiveContainer height={200}><BarChart data={d.observation_trend}><CartesianGrid stroke="#263630" vertical={false} /><XAxis dataKey="period" {...axis} /><YAxis {...axis} allowDecimals={false} /><Tooltip {...chartTip} /><Bar dataKey="count" fill="#34c38f" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></Card>
        <Card title="Known vs unknown distribution">{cats.length ? <ResponsiveContainer height={200}><PieChart><Pie data={cats} dataKey="value" nameKey="name" innerRadius={45} outerRadius={75} label={(e: any) => e.name}>{cats.map((e: any) => <Cell key={e.name} fill={catColors[e.name] || '#4b5d54'} />)}</Pie><Tooltip {...chartTip} /></PieChart></ResponsiveContainer> : <div className="p-6 text-xs text-mute">No analysed observations.</div>}</Card>
        <Card title="Acoustic event categories">{d.acoustic_categories.length ? <ResponsiveContainer height={200}><BarChart data={d.acoustic_categories} layout="vertical"><CartesianGrid stroke="#263630" horizontal={false} /><XAxis type="number" {...axis} allowDecimals={false} /><YAxis type="category" dataKey="name" width={110} {...axis} /><Tooltip {...chartTip} /><Bar dataKey="count" fill="#a5d86a" /></BarChart></ResponsiveContainer> : <div className="p-6 text-xs text-mute">No audio analysed.</div>}</Card>
        <Card title="Cluster size distribution">{d.cluster_size_distribution.length ? <ResponsiveContainer height={200}><BarChart data={d.cluster_size_distribution}><CartesianGrid stroke="#263630" vertical={false} /><XAxis dataKey="size" {...axis} /><YAxis {...axis} allowDecimals={false} /><Tooltip {...chartTip} /><Bar dataKey="clusters" fill="#a5d86a" /></BarChart></ResponsiveContainer> : <div className="p-6 text-xs text-mute">No clusters yet.</div>}</Card>
        <Card title="Confidence distribution"><ResponsiveContainer height={200}><BarChart data={d.confidence_distribution}><CartesianGrid stroke="#263630" vertical={false} /><XAxis dataKey="bin" {...axis} /><YAxis {...axis} allowDecimals={false} /><Tooltip {...chartTip} /><Bar dataKey="count" fill="#34c38f" /></BarChart></ResponsiveContainer></Card>
        <Card title="Species diversity (cumulative labelled species)">{d.diversity_trend.length ? <ResponsiveContainer height={200}><LineChart data={d.diversity_trend}><CartesianGrid stroke="#263630" vertical={false} /><XAxis dataKey="period" {...axis} /><YAxis {...axis} allowDecimals={false} /><Tooltip {...chartTip} /><Line dataKey="species" stroke="#a5d86a" dot={false} strokeWidth={2} /></LineChart></ResponsiveContainer> : <div className="p-6 text-xs text-mute">No labelled species yet.</div>}</Card>
        <Card title="Geographic observation distribution" className="lg:col-span-2"><GeoMini points={d.geo} height={280} /></Card>
      </div>
    </>
  )
}
