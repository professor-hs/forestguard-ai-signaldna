/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Badge, Btn, Card, Empty, ErrorBox, Kv, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api, fmt } from '../services/api'

export default function Incremental() {
  const status = useAsync(() => api.get('/learning/status'), [])
  const obs = useAsync(() => api.get('/observations?page_size=50&sort=id&order=desc'), [])
  const [edits, setEdits] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<any>(null)
  const toast = useToast()

  const apply = async () => {
    const labels: Record<string, string> = {}
    Object.entries(edits).forEach(([k, v]) => { if (v.trim()) labels[k] = v.trim() })
    if (!Object.keys(labels).length) return toast('err', 'Enter at least one verified species label')
    setBusy(true)
    try {
      const r = await api.post('/learning/update', { labels })
      setRes(r)
      setEdits({})
      toast('ok', `Updated prototype library to v${r.version} and re-clustered (${r.clusters_after ?? 0} cluster(s))`)
      status.reload(); obs.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Incremental Learning" sub="Add newly verified species labels to update class prototypes using a full replay buffer (all previous labelled embeddings retained), preserve prior versions, and compare leave-one-out accuracy before and after." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Current prototype library (LOO evaluation)">
          {status.loading ? <Loading /> : status.error ? <ErrorBox error={status.error} retry={status.reload} /> : (
            <div className="space-y-3 text-xs">
              {Object.entries(status.data.current_library_evaluation).map(([m, v]: any) => (
                <div key={m} className="rounded border border-line p-3">
                  <div className="mb-1 flex items-center justify-between"><b>{m}</b><Badge>{v.calibration}</Badge></div>
                  <Kv data={{ classes: v.classes.join(', ') || 'none', n_eval: v.n_eval, loo_accuracy: fmt(v.loo_accuracy), tau: fmt(v.tau) }} />
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card title="Version history (before / after updates)">
          {status.loading ? <Loading /> : status.data?.versions?.length === 0 ? <Empty title="No incremental updates yet" hint="Assign verified labels below to record a versioned update." /> : (
            <div className="max-h-72 space-y-2 overflow-y-auto text-xs">
              {status.data?.versions?.map((v: any) => (
                <div key={v.id} className="rounded border border-line p-2">
                  <div className="flex justify-between"><b>v{v.version}</b><span className="text-mute">{v.created_at.slice(0, 19)}</span></div>
                  <div className="text-mute">classes: {v.classes.join(', ') || '—'} · added: {(v.config?.added_observation_ids || []).join(', ')}</div>
                  {v.config?.before && v.config?.after && (
                    <div className="mt-1 font-mono text-[11px]">
                      audio LOO: {fmt(v.config.before.audio?.loo_accuracy)} → {fmt(v.config.after.audio?.loo_accuracy)} ·
                      image LOO: {fmt(v.config.before.image?.loo_accuracy)} → {fmt(v.config.after.image?.loo_accuracy)}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
      {res && (
        <Card className="mt-4" title={`Last update · v${res.version}`}>
          <div className="grid gap-3 md:grid-cols-2 text-xs">
            <div><b>Before</b><Kv data={{ audio_loo: fmt(res.before?.audio?.loo_accuracy), image_loo: fmt(res.before?.image?.loo_accuracy) }} /></div>
            <div><b>After</b><Kv data={{ audio_loo: fmt(res.after?.audio?.loo_accuracy), image_loo: fmt(res.after?.image?.loo_accuracy), clusters_after: res.clusters_after }} /></div>
          </div>
        </Card>
      )}
      <Card className="mt-4" title="Assign verified species labels to observations" right={<Btn kind="primary" disabled={busy} onClick={apply}>{busy ? 'Updating...' : 'Apply verified labels & update library'}</Btn>}>
        {obs.loading ? <Loading /> : obs.error ? <ErrorBox error={obs.error} /> : obs.data.items.length === 0 ? <Empty title="No observations" /> : (
          <div className="overflow-x-auto"><table className="w-full text-left text-xs">
            <thead className="text-mute"><tr><th className="p-1.5">#</th><th>Category</th><th>Current label / nearest</th><th>Modalities</th><th>New verified label (Genus species)</th></tr></thead>
            <tbody>{obs.data.items.map((o: any) => (
              <tr key={o.id} className="border-t border-line">
                <td className="p-1.5 font-mono">{o.id}</td>
                <td className="p-1.5"><Badge tone={o.category}>{o.category || o.status}</Badge></td>
                <td className="p-1.5"><i>{o.label || o.predicted_species || '—'}</i></td>
                <td className="p-1.5">{o.modalities.join('+') || '—'}</td>
                <td className="p-1.5"><input className="w-60" placeholder={o.label || 'e.g. Parus major'} value={edits[o.id] ?? ''} onChange={(e) => setEdits({ ...edits, [o.id]: e.target.value })} /></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  )
}
