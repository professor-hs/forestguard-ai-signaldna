/* eslint-disable @typescript-eslint/no-explicit-any */
import { useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Btn, Card, Empty, ErrorBox, Kv, Loading, PageHeader, chartTip, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function DatasetStudio() {
  const list = useAsync(() => api.get('/datasets'), [])
  const [sel, setSel] = useState<number | null>(null)
  const det = useAsync(() => (sel ? api.get(`/datasets/${sel}`) : Promise.resolve(null)), [sel])
  const stats = useAsync(() => (sel ? api.get(`/datasets/${sel}/statistics`) : Promise.resolve(null)), [sel])
  const toast = useToast()
  const files = useRef<HTMLInputElement>(null); const meta = useRef<HTMLInputElement>(null)
  const [name, setName] = useState(''); const [source, setSource] = useState('user-upload'); const [license, setLicense] = useState('unspecified'); const [busy, setBusy] = useState(false)

  const upload = async () => {
    const fl = files.current?.files
    if (!fl?.length) return toast('err', 'Select audio/image files')
    const fd = new FormData(); Array.from(fl).forEach((f) => fd.append('files', f))
    if (meta.current?.files?.[0]) fd.append('metadata', meta.current.files[0])
    fd.append('name', name || 'Untitled dataset'); fd.append('source', source); fd.append('license', license)
    if (sel) fd.append('dataset_id', String(sel))
    setBusy(true)
    try {
      const r = await api.form('/datasets/upload', fd)
      toast('ok', `${r.observations_created} observation(s) created, ${r.dataset.n_duplicates} duplicate file(s), ${r.rejected.length} rejected, metadata matched ${r.metadata_matched}/${r.metadata_rows}`)
      list.reload(); setSel(r.dataset.id)
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }
  const preprocess = async () => {
    try { await api.post(`/datasets/${sel}/preprocess`); toast('info', 'Preprocessing started'); const t = setInterval(async () => { const d = await api.get(`/datasets/${sel}`); if (d.status === 'ready' || d.status === 'failed') { clearInterval(t); toast(d.status === 'ready' ? 'ok' : 'err', `Preprocessing ${d.status}`); det.reload(); stats.reload(); list.reload() } }, 1500) } catch (e: any) { toast('err', e.message) }
  }
  const s = stats.data, cd = s ? Object.entries(s.class_distribution).map(([name, count]) => ({ name, count })) : []
  return (
    <>
      <PageHeader title="Dataset Studio" sub="Upload audio/images/metadata, detect duplicates and missing metadata, preprocess with feature extraction, and export with licence tracking." />
      <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
        <div className="space-y-4">
          <Card title={sel ? `Add files to dataset #${sel}` : 'New dataset upload'}>
            <div className="space-y-2 text-xs">
              {!sel && <input className="w-full" placeholder="Dataset name" value={name} onChange={(e) => setName(e.target.value)} />}
              <label className="block">Audio / image files (batch)<input ref={files} type="file" multiple accept=".wav,.mp3,.flac,.jpg,.jpeg,.png" className="mt-1 w-full" /></label>
              <label className="block">Metadata CSV/JSON (columns: filename, species, lat, lon, observed_at, habitat, license, group_id)<input ref={meta} type="file" accept=".csv,.json" className="mt-1 w-full" /></label>
              <input className="w-full" placeholder="Source" value={source} onChange={(e) => setSource(e.target.value)} /><input className="w-full" placeholder="Licence" value={license} onChange={(e) => setLicense(e.target.value)} />
              <div className="flex gap-2"><Btn kind="primary" disabled={busy} onClick={upload}>{busy ? 'Uploading...' : 'Upload'}</Btn>{sel && <Btn onClick={() => setSel(null)}>New dataset</Btn>}</div>
            </div>
          </Card>
          <Card title="Datasets">{list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} /> : list.data.length === 0 ? <Empty title="No datasets" /> : <ul className="space-y-1 text-xs">{list.data.map((d: any) => <li key={d.id}><button onClick={() => setSel(d.id)} className={`w-full rounded px-2 py-1.5 text-left ${sel === d.id ? 'bg-emerald/10 text-emerald' : 'hover:bg-panel2'}`}>#{d.id} {d.name} <span className="text-mute">· {d.n_observations} obs · {d.status}</span></button></li>)}</ul>}</Card>
        </div>
        <div className="space-y-4">
          {!sel ? <Empty title="Select or create a dataset" /> : <>
            <Card title={`Dataset #${sel}`} right={<div className="flex gap-2"><Btn kind="primary" onClick={preprocess}>Preprocess</Btn><a href={`/api/datasets/${sel}/export?format=csv`}><Btn>Export CSV</Btn></a><a href={`/api/datasets/${sel}/export?format=json`}><Btn>Export JSON</Btn></a></div>}>
              {det.data && <Kv data={{ status: det.data.status, source: det.data.source, licence: det.data.license, files: det.data.n_files, duplicates: det.data.n_duplicates, observations: det.data.n_observations, demo: det.data.is_demo }} />}
              {det.data?.report?.error && <div className="mt-2"><ErrorBox error={{ message: det.data.report.error }} /></div>}
            </Card>
            {s && <>
              <div className="grid gap-4 md:grid-cols-2">
                <Card title="Class distribution">{cd.length ? <ResponsiveContainer height={200}><BarChart data={cd}><CartesianGrid stroke="#263630" vertical={false} /><XAxis dataKey="name" stroke="#6b7f75" fontSize={10} /><YAxis stroke="#6b7f75" fontSize={11} allowDecimals={false} /><Tooltip {...chartTip} /><Bar dataKey="count" fill="#34c38f" /></BarChart></ResponsiveContainer> : <div className="text-xs text-mute">No species labels in this dataset.</div>}</Card>
                <Card title="Validation & missing metadata"><Kv data={{ ...s.missing_metadata, duplicates: s.duplicates, modalities: s.modalities, status: s.status_counts, quality_issues: s.quality_issues }} /></Card>
                <Card title="Leakage-safe split preview"><Kv data={{ ...s.split_preview, 'groups shared across splits': s.split_group_leakage ?? 'n/a' }} /><p className="mt-2 text-[11px] text-mute">Split by recording/observation group - groups never straddle train/val/test.</p></Card>
                <Card title="Sources & licences"><Kv data={{ sources: s.sources, licences: s.licenses }} /></Card>
              </div>
              {det.data?.report?.pipeline && <Card title="Preprocessing report"><Kv data={det.data.report.pipeline} />{det.data.report.invalid_removed.length > 0 && <div className="mt-2 text-xs text-warn">Invalid/removed: {det.data.report.invalid_removed.map((x: any) => `#${x.observation_id} ${x.error}`).join('; ')}</div>}</Card>}
            </>}
          </>}
        </div>
      </div>
    </>
  )
}
