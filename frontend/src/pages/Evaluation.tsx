/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Download } from 'lucide-react'
import { Badge, Btn, Card, Empty, ErrorBox, Kv, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api, fmt } from '../services/api'

export default function Evaluation() {
  const toast = useToast()
  const models = useAsync(() => api.get('/models'), [])
  const [id, setId] = useState<number | null>(null)
  const [approver, setApprover] = useState('Lead Reviewer')
  const m = useAsync(() => (id ? api.get(`/models/${id}/metrics`) : Promise.resolve(null)), [id])
  const approve = async () => {
    if (!id) return
    try { await api.post(`/models/${id}/approve`, { approved_by: approver }); toast('ok', `Model #${id} approved and activated`); models.reload(); m.reload() } catch (e: any) { toast('err', e.message) }
  }
  const rollback = async () => {
    if (!id) return
    try { const r = await api.post(`/models/${id}/rollback`, { actor: approver }); toast('ok', `Rolled back to Model #${r.id} (v${r.version})`); models.reload(); m.reload() } catch (e: any) { toast('err', e.message) }
  }
  return (
    <>
      <PageHeader title="Model Evaluation" sub="Registered model versions with held-out metrics and confusion matrices. Version history is preserved." />
      <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
        <Card title="Model registry">{models.loading ? <Loading /> : models.error ? <ErrorBox error={models.error} /> : models.data.length === 0 ? <Empty title="No models registered" hint="Train a classifier in Model Training or import an Adaption checkpoint." /> :
          <ul className="space-y-1 text-xs">{models.data.map((x: any) => <li key={x.id}><button onClick={() => setId(x.id)} className={`w-full rounded px-2 py-1.5 text-left ${id === x.id ? 'bg-emerald/10 text-emerald' : 'hover:bg-panel2'}`}>#{x.id} {x.kind} v{x.version} <Badge>{x.origin}</Badge></button></li>)}</ul>}</Card>
        <div className="space-y-4">
          {!id ? <Empty title="Select a model" /> : m.loading ? <Loading /> : m.error ? <ErrorBox error={m.error} /> : <>
            <Card title={`${m.data.model.kind} v${m.data.model.version}`} right={<div className="flex flex-wrap items-center gap-2">
              {m.data.model.is_active && <Badge tone="known">ACTIVE</Badge>}
              <input className="w-32 text-xs" value={approver} onChange={(e) => setApprover(e.target.value)} placeholder="Approver" />
              <Btn kind="primary" onClick={approve}>Approve & Activate</Btn>
              {m.data.model.parent_id && <Btn onClick={rollback}>Rollback</Btn>}
              {m.data.model.has_artifact && <a href={`/api/models/${id}/download`}><Btn><Download size={12} /> Download</Btn></a>}
            </div>}>
              <Kv data={{ origin: m.data.model.origin, status: m.data.model.status, active: m.data.model.is_active, approved_by: m.data.model.approved_by, parent: m.data.model.parent_id, classes: m.data.model.classes.join(', ') || 'n/a', created: m.data.model.created_at }} />
              {m.data.model.config?.warnings?.map((w: string) => <div key={w} className="mt-2 text-xs text-warn">{w}</div>)}
              {m.data.model.notes && <div className="mt-2 text-xs text-mute">{m.data.model.notes}</div>}
              <details className="mt-2 text-xs"><summary className="cursor-pointer text-mute">config</summary><pre className="overflow-x-auto text-[10px]">{JSON.stringify(m.data.model.config, null, 1)}</pre></details>
            </Card>
            {m.data.metrics.length === 0 && <Empty title="No metrics for this model type" hint="Prototype libraries and imported models record comparisons in config." />}
            {m.data.metrics.map((x: any) => (
              <Card key={x.split} title={`${x.split} split`}>
                <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-5 text-xs">{['accuracy', 'precision_macro', 'recall_macro', 'f1_macro', 'n'].map((k) => <div key={k} className="rounded border border-line p-2"><div className="text-mute">{k}</div><div className="font-mono text-lg">{k === 'n' ? x.metrics[k] : fmt(x.metrics[k])}</div></div>)}</div>
                <div className="overflow-x-auto"><table className="text-xs"><thead><tr><th className="p-1 text-mute">true \ pred</th>{x.confusion_matrix.labels.map((l: string) => <th key={l} className="p-1 font-normal text-mute"><i>{l}</i></th>)}</tr></thead>
                  <tbody>{x.confusion_matrix.matrix.map((row: number[], i: number) => <tr key={i}><td className="p-1 text-mute"><i>{x.confusion_matrix.labels[i]}</i></td>{row.map((v, j) => <td key={j} className="p-2 text-center font-mono" style={{ background: `rgba(52,195,143,${Math.min(v / Math.max(...row, 1), 1) * (i === j ? 0.6 : 0.3)})` }}>{v}</td>)}</tr>)}</tbody></table></div>
              </Card>))}
          </>}
        </div>
      </div>
    </>
  )
}
