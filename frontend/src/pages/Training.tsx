/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Badge, Btn, Card, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api, pollJob, fmt } from '../services/api'

export default function Training() {
  const jobs = useAsync(() => api.get('/training/jobs'), [])
  const [kind, setKind] = useState('audio'); const [algo, setAlgo] = useState('mlp'); const [epochs, setEpochs] = useState(200); const [aug, setAug] = useState(true)
  const [busy, setBusy] = useState(false); const [cur, setCur] = useState<any>(null)
  const toast = useToast()
  const start = async () => {
    setBusy(true)
    try {
      const { job_id } = await api.post(`/training/${kind}`, { algorithm: algo, epochs, augment: aug })
      const j = await pollJob(job_id, setCur)
      if (j.status === 'completed') toast('ok', `Training completed. Model #${j.model_id}`); else toast('err', j.message)
      jobs.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }
  return (
    <>
      <PageHeader title="Model Training" sub="Supervised classifiers trained on stored embeddings of labelled observations with a group-aware split. A model is only registered after training actually completes." />
      <div className="mb-4 rounded-lg border border-warn/40 bg-warn/10 p-3 text-xs text-warn">Honest status: the trainable baselines are an MLP / logistic-regression head over acoustic or visual embeddings. A spectrogram CNN and full image-backbone fine-tuning are pending. Models trained on fewer than 60 labelled samples are flagged as insufficiently trained.</div>
      <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
        <Card title="Training workflow">
          <ol className="mb-3 list-decimal space-y-0.5 pl-4 text-[11px] text-mute"><li>Dataset selection (all labelled observations)</li><li>Label validation (≥2 species)</li><li>Group-aware split</li><li>Feature-space augmentation (train only)</li><li>Model config</li><li>Training</li><li>Held-out evaluation</li><li>Version saved to registry</li><li>Download from Model Evaluation</li></ol>
          <div className="space-y-2 text-xs">
            <select className="w-full" value={kind} onChange={(e) => setKind(e.target.value)}><option value="audio">Audio classifier</option><option value="image">Image classifier</option></select>
            <select className="w-full" value={algo} onChange={(e) => setAlgo(e.target.value)}><option value="mlp">MLP (128-64)</option><option value="logreg">Logistic regression</option></select>
            <label>Epochs <input type="number" className="w-24" value={epochs} onChange={(e) => setEpochs(+e.target.value)} /></label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={aug} onChange={(e) => setAug(e.target.checked)} /> Augmentation (Gaussian feature jitter)</label>
            <Btn kind="primary" disabled={busy} onClick={start}>{busy ? 'Training...' : 'Start training'}</Btn>
            {cur && busy && <div><div className="h-1.5 overflow-hidden rounded bg-panel2"><div className="h-full bg-emerald" style={{ width: `${cur.progress * 100}%` }} /></div><div className="mt-1 text-mute">{cur.message}</div></div>}
          </div>
        </Card>
        <Card title="Jobs">
          {jobs.loading ? <Loading /> : jobs.error ? <ErrorBox error={jobs.error} retry={jobs.reload} /> : jobs.data.length === 0 ? <Empty title="No jobs yet" /> : (
            <table className="w-full text-xs"><thead className="text-left text-mute"><tr><th className="p-1">#</th><th>Kind</th><th>Status</th><th>Detail</th></tr></thead>
              <tbody>{jobs.data.map((j: any) => <tr key={j.id} className="border-t border-line align-top"><td className="p-1.5 font-mono">{j.id}</td><td>{j.kind}</td><td><Badge tone={j.status}>{j.status}</Badge></td>
                <td className="p-1.5">{j.status === 'failed' ? <span className="text-bad">{j.message}</span> : j.result?.test ? <>test acc {fmt(j.result.test.accuracy)} · F1 {fmt(j.result.test.f1_macro)} (n={j.result.test.n}){j.result.warnings?.map((w: string) => <div key={w} className="text-warn">{w}</div>)}</> : <span className="text-mute">{j.message}</span>}</td></tr>)}</tbody></table>)}
        </Card>
      </div>
    </>
  )
}
