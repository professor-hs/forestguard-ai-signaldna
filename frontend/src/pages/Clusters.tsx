/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import { Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, chartTip, useAsync, useToast } from '../components/ui'
import { api, fmt, pollJob } from '../services/api'

const palette = ['#a5d86a', '#34c38f', '#e0b04a', '#6fb7e0', '#c98be0', '#e0675a', '#8fd1c4']

export default function Clusters({ mode }: { mode: 'unknown' | 'explorer' }) {
  const [sort, setSort] = useState('priority'); const [order, setOrder] = useState('desc'); const [q, setQ] = useState('')
  const [eps, setEps] = useState(0.35); const [ms, setMs] = useState(2); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState('')
  const toast = useToast(); const nav = useNavigate()
  const list = useAsync(() => api.get(`/discoveries?sort=${sort}&order=${order}&q=${encodeURIComponent(q)}`), [sort, order, q])
  const emb = useAsync(() => api.get('/discoveries/embedding'), [])
  const pool = useAsync(() => api.get('/observations?category=unfamiliar&page_size=1'), [])

  const run = async () => {
    setBusy(true)
    try {
      await api.post('/ai/detect-unknown', {})
      const { job_id } = await api.post('/ai/cluster', { eps, min_samples: ms })
      const j = await pollJob(job_id, (x) => setMsg(x.message || ''))
      if (j.status === 'completed') { toast('ok', `Clustering finished: ${j.result.clusters ?? 0} cluster(s) from ${j.result.pool_size} candidate observation(s), ${j.result.noise_points ?? 0} unclustered.`); list.reload(); emb.reload(); pool.reload() }
      else toast('err', j.message)
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false); setMsg('') }
  }

  const codes: string[] = Array.from(new Set((emb.data?.points || []).map((p: any) => p.code)))
  return (
    <>
      <PageHeader title={mode === 'unknown' ? 'Unknown Discoveries' : 'Discovery Clusters'}
        sub="Recurring patterns that do not adequately match any known-species prototype. Each is an unconfirmed candidate for scientific investigation - never a verified new species."
        right={<Btn kind="primary" disabled={busy} onClick={run}>{busy ? 'Clustering...' : 'Re-score and cluster'}</Btn>} />
      <Card className="mb-4" title="Clustering parameters (cosine distance, DBSCAN)">
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <label>eps <input type="number" step="0.05" min="0.05" max="1" className="w-20" value={eps} onChange={(e) => setEps(+e.target.value)} /></label>
          <label>min samples <input type="number" min="2" className="w-20" value={ms} onChange={(e) => setMs(+e.target.value)} /></label>
          <span className="text-mute">Candidate pool: {pool.data?.total ?? '…'} unfamiliar observation(s). {msg}</span>
        </div>
      </Card>
      {mode === 'explorer' && (
        <Card className="mb-4" title="Embedding explorer (2D projection of fused fingerprints) - click a point to open its dossier">
          {emb.loading ? <Loading /> : emb.error ? <ErrorBox error={emb.error} /> : emb.data.points.length === 0 ? <Empty title="No clusters yet" hint="Run clustering once unfamiliar observations exist." /> : (
            <ResponsiveContainer height={340}><ScatterChart><CartesianGrid stroke="#263630" /><XAxis type="number" dataKey="x" stroke="#6b7f75" fontSize={11} /><YAxis type="number" dataKey="y" stroke="#6b7f75" fontSize={11} /><ZAxis range={[70, 70]} /><Tooltip {...chartTip} cursor={{ strokeDasharray: '3 3' }} formatter={(v: any) => (typeof v === 'number' ? v.toFixed(3) : v)} />
              {codes.map((c, i) => <Scatter key={c} name={c} fill={palette[i % palette.length]} data={emb.data.points.filter((p: any) => p.code === c)} onClick={(p: any) => nav(`/discoveries/${p.cluster_id ?? p.payload?.cluster_id}`)} cursor="pointer" />)}</ScatterChart></ResponsiveContainer>)}
          <div className="mt-2 flex flex-wrap gap-3 text-xs">{codes.map((c, i) => <span key={c} className="flex items-center gap-1"><i className="inline-block h-2 w-2 rounded-full" style={{ background: palette[i % palette.length] }} />{c}</span>)}</div>
        </Card>)}
      <Card title="Clusters ranked for investigation" right={<div className="flex gap-2 text-xs"><input placeholder="Search UNKNOWN-…" value={q} onChange={(e) => setQ(e.target.value)} /><select value={sort} onChange={(e) => setSort(e.target.value)}>{['priority', 'novelty', 'recurrence', 'reliability', 'size', 'distinct_recordings'].map((s) => <option key={s}>{s}</option>)}</select><Btn onClick={() => setOrder(order === 'desc' ? 'asc' : 'desc')}>{order}</Btn></div>}>
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.data.items.length === 0 ? <Empty title="No active clusters" hint="Clusters form when at least min-samples unfamiliar observations are mutually similar. See Overview to run the demo expedition." /> : (
          <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="text-mute"><tr>{['ID', 'Obs', 'Recordings', 'Locations', 'Novelty', 'Recurrence', 'Reliability', 'Priority', 'Status'].map((h) => <th key={h} className="p-2 font-medium">{h}</th>)}</tr></thead>
            <tbody>{list.data.items.map((c: any) => <tr key={c.id} className="border-t border-line hover:bg-panel2"><td className="p-2 font-mono text-lime"><Link to={`/discoveries/${c.id}`}>{c.code}</Link> {c.demo_data_members > 0 && <DemoBadge />}</td><td className="p-2">{c.size}</td><td className="p-2">{c.distinct_recordings}</td><td className="p-2">{c.n_locations}</td><td className="p-2 font-mono">{fmt(c.novelty)}</td><td className="p-2 font-mono">{fmt(c.recurrence)}</td><td className="p-2 font-mono">{fmt(c.reliability)}</td><td className="p-2 font-mono font-bold">{fmt(c.priority)}</td><td className="p-2">{c.investigation_status}</td></tr>)}</tbody></table></div>)}
      </Card>
    </>
  )
}
