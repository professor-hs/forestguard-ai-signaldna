/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Card, Btn, Empty, ErrorBox, Kv, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function Species() {
  const { data, error, loading, reload } = useAsync(() => api.get('/species'), [])
  const [q, setQ] = useState(''); const [res, setRes] = useState<any>(null); const [detail, setDetail] = useState<any>(null); const [busy, setBusy] = useState(false)
  const toast = useToast()
  const search = async () => { if (!q.trim()) return; setBusy(true); try { setRes(await api.get('/species/search?q=' + encodeURIComponent(q))) } catch (e: any) { toast('err', e.message) } finally { setBusy(false) } }
  const open = async (name: string) => { try { setDetail(await api.get('/species/' + encodeURIComponent(name))); reload() } catch (e: any) { toast('err', e.message) } }
  return (
    <>
      <PageHeader title="Species Intelligence" sub="Species present in this platform (labelled or predicted) with GBIF backbone taxonomy on demand, plus live GBIF species search." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Species in platform">
          {loading ? <Loading /> : error ? <ErrorBox error={error} retry={reload} /> : data.length === 0 ? <Empty title="No species yet" hint="Species appear when observations carry labels or are matched to a reference prototype." /> : (
            <table className="w-full text-xs"><thead className="text-left text-mute"><tr><th className="p-1">Species</th><th>Labelled</th><th>Predicted</th><th>Family</th></tr></thead>
              <tbody>{data.map((s: any) => <tr key={s.scientific_name} className="cursor-pointer border-t border-line hover:bg-panel2" onClick={() => open(s.scientific_name)}><td className="p-1.5"><i>{s.scientific_name}</i></td><td className="font-mono">{s.labelled_observations}</td><td className="font-mono">{s.predicted_observations}</td><td>{s.taxonomy?.family || '—'}</td></tr>)}</tbody></table>)}
        </Card>
        <div className="space-y-4">
          <Card title="GBIF species search" right={<span className="text-[10px] text-mute">source: gbif.org</span>}>
            <div className="flex gap-2"><input className="flex-1" placeholder="e.g. Rhopalocera, Parus major" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} /><Btn kind="primary" disabled={busy} onClick={search}>Search</Btn></div>
            {res && (!res.available ? <div className="mt-3"><ErrorBox error={{ message: 'GBIF unavailable: ' + res.error }} /></div> : (
              <ul className="mt-3 max-h-64 space-y-1 overflow-y-auto text-xs">{(res.data.results || []).map((r: any) => <li key={r.key} className="rounded border border-line p-2"><i>{r.scientificName}</i> <span className="text-mute">{r.rank} · {r.family || r.order || ''}</span> <a className="text-emerald underline" target="_blank" href={`https://www.gbif.org/species/${r.key}`}>GBIF</a></li>)}</ul>))}
          </Card>
          {detail && <Card title={`Detail: ${detail.scientific_name}`}>
            {detail.taxonomy ? <Kv data={detail.taxonomy} /> : <div className="text-xs text-warn">GBIF taxonomy unavailable: {detail.gbif.error}</div>}
            <div className="mt-2 text-[10px] text-mute">{detail.gbif.attribution}</div><div className="mt-2 text-xs">{detail.observations.length} observation(s) in platform</div></Card>}
        </div>
      </div>
    </>
  )
}
