/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Trash2, X } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, Pagination, useAsync, useToast } from '../components/ui'
import ObsDetail from '../components/ObsDetail'
import { api, fmt } from '../services/api'

export default function Observations() {
  const [q, setQ] = useState(''); const [cat, setCat] = useState(''); const [modality, setModality] = useState('')
  const [sort, setSort] = useState('created_at'); const [order, setOrder] = useState('desc'); const [page, setPage] = useState(1)
  const [sel, setSel] = useState<any>(null)
  const toast = useToast()
  const qs = `?page=${page}&page_size=15&sort=${sort}&order=${order}${q ? `&q=${encodeURIComponent(q)}` : ''}${cat ? `&category=${cat}` : ''}${modality ? `&modality=${modality}` : ''}`
  const { data, error, loading, reload } = useAsync(() => api.get('/observations' + qs), [qs])
  const open = async (id: number) => setSel(await api.get('/observations/' + id).catch((e) => { toast('err', e.message); return null }))
  const del = async (id: number) => { if (!confirm(`Delete observation #${id} and its files?`)) return; try { await api.del('/observations/' + id); toast('ok', 'Deleted'); setSel(null); reload() } catch (e: any) { toast('err', e.message) } }
  return (
    <>
      <PageHeader title="Live Observations" sub="All stored observations with open-set category, novelty and provenance." />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <input placeholder="Search species / habitat" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
          <select value={cat} onChange={(e) => { setCat(e.target.value); setPage(1) }}><option value="">All categories</option>{['known', 'unfamiliar', 'ambiguous', 'noise', 'unclassified'].map((c) => <option key={c}>{c}</option>)}</select>
          <select value={modality} onChange={(e) => { setModality(e.target.value); setPage(1) }}><option value="">All modalities</option><option value="audio">audio</option><option value="image">image</option></select>
          <select value={sort} onChange={(e) => setSort(e.target.value)}>{['created_at', 'observed_at', 'novelty_score', 'confidence', 'id'].map((c) => <option key={c}>{c}</option>)}</select>
          <Btn onClick={() => setOrder(order === 'desc' ? 'asc' : 'desc')}>{order === 'desc' ? 'Descending' : 'Ascending'}</Btn>
          <Btn onClick={reload}>Refresh</Btn>
        </div>
        {loading && !data ? <Loading /> : error ? <ErrorBox error={error} retry={reload} /> : data.items.length === 0 ? <Empty title="No observations match" hint="Upload data in the laboratories or Dataset Studio." /> : (
          <div className="overflow-x-auto"><table className="w-full text-left text-xs">
            <thead className="text-mute"><tr>{['#', 'Category', 'Label / nearest', 'Novelty', 'Conf.', 'Modalities', 'Source', 'Date'].map((h) => <th key={h} className="p-2 font-medium">{h}</th>)}<th /></tr></thead>
            <tbody>{data.items.map((o: any) => (
              <tr key={o.id} className="cursor-pointer border-t border-line hover:bg-panel2" onClick={() => open(o.id)}>
                <td className="p-2 font-mono">{o.id}</td><td className="p-2"><Badge tone={o.category}>{o.category || o.status}</Badge></td>
                <td className="p-2"><i>{o.label || o.predicted_species || '—'}</i> {o.is_demo && <DemoBadge />}</td>
                <td className="p-2 font-mono">{fmt(o.novelty_score)}</td><td className="p-2 font-mono">{fmt(o.confidence)}</td>
                <td className="p-2">{o.modalities.join('+') || '—'}</td><td className="p-2">{o.source}</td><td className="p-2">{o.observed_at?.slice(0, 10) || '—'}</td>
                <td className="p-2"><button title="Delete" onClick={(e) => { e.stopPropagation(); del(o.id) }}><Trash2 size={13} className="text-mute hover:text-bad" /></button></td>
              </tr>))}</tbody></table></div>
        )}
        {data && <Pagination page={page} pageSize={15} total={data.total} onPage={setPage} />}
      </Card>
      {sel && (
        <div className="fixed inset-y-0 right-0 z-[1500] w-full max-w-xl overflow-y-auto border-l border-line bg-panel p-5 shadow-2xl">
          <div className="mb-3 flex justify-between"><h2 className="font-semibold">Observation detail</h2><button onClick={() => setSel(null)}><X size={16} /></button></div>
          <ObsDetail o={sel} />
          <div className="mt-4"><Btn kind="danger" onClick={() => del(sel.id)}><Trash2 size={12} /> Delete observation</Btn></div>
        </div>
      )}
    </>
  )
}
