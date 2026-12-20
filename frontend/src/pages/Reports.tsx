/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Download, FilePlus } from 'lucide-react'
import { Btn, Card, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function Reports() {
  const list = useAsync(() => api.get('/reports'), [])
  const audit = useAsync(() => api.get('/audit-logs?limit=100'), [])
  const [title, setTitle] = useState('Biodiversity discovery report')
  const [busy, setBusy] = useState(false)
  const toast = useToast()

  const gen = async () => {
    setBusy(true)
    try {
      await api.post('/reports/generate', { title })
      toast('ok', 'Report generated (PDF + JSON)')
      list.reload(); audit.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Reports & Audit Log" sub="Generate reproducible PDF and JSON investigation reports and inspect the traceable operational audit log." />
      <Card className="mb-4" title="Generate new report">
        <div className="flex flex-wrap gap-2 text-xs">
          <input className="flex-1" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Report title" />
          <Btn kind="primary" disabled={busy} onClick={gen}><FilePlus size={12} /> {busy ? 'Generating...' : 'Generate report'}</Btn>
        </div>
      </Card>
      <Card title="Generated reports">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.data.length === 0 ? <Empty title="No reports generated yet" /> : (
          <table className="w-full text-left text-xs">
            <thead className="text-mute"><tr><th className="p-2">#</th><th>Title</th><th>Kind</th><th>Created</th><th>Summary</th><th>Export</th></tr></thead>
            <tbody>{list.data.map((r: any) => (
              <tr key={r.id} className="border-t border-line">
                <td className="p-2 font-mono">{r.id}</td>
                <td className="p-2">{r.title}</td>
                <td className="p-2">{r.kind}</td>
                <td className="p-2 font-mono text-mute">{r.created_at.slice(0, 19)}</td>
                <td className="p-2 font-mono text-mute">{r.summary ? `${r.summary.observations} obs · ${r.summary.active_clusters} clusters` : '—'}</td>
                <td className="p-2 flex gap-2"><a href={`/api/reports/${r.id}/download?format=pdf`}><Btn><Download size={12} /> PDF</Btn></a><a href={`/api/reports/${r.id}/download?format=json`}><Btn><Download size={12} /> JSON</Btn></a></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
      <Card className="mt-4" title={`Audit Log (${audit.data?.total ?? 0})`} right={<Btn onClick={audit.reload}>Refresh</Btn>}>
        {audit.loading ? <Loading /> : audit.error ? <ErrorBox error={audit.error} /> : audit.data.items.length === 0 ? <Empty title="No audit events recorded yet" /> : (
          <div className="max-h-80 overflow-y-auto"><table className="w-full text-left text-xs">
            <thead className="text-mute"><tr><th className="p-1.5">Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Details</th></tr></thead>
            <tbody>{audit.data.items.map((a: any) => (
              <tr key={a.id} className="border-t border-line">
                <td className="p-1.5 font-mono text-mute">{a.created_at.slice(0, 19)}</td>
                <td className="p-1.5">{a.actor}</td>
                <td className="p-1.5 font-mono text-emerald">{a.action}</td>
                <td className="p-1.5 font-mono">{a.target_type || ''}{a.target_id ? `:${a.target_id}` : ''}</td>
                <td className="p-1.5 font-mono text-[11px] text-mute">{JSON.stringify(a.details)}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  )
}
