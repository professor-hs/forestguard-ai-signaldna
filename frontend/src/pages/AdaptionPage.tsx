/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { CheckCircle2, Circle, Download, Play, RefreshCw, Sparkles, Upload } from 'lucide-react'
import { Badge, Btn, Card, Empty, ErrorBox, Kv, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

const STAGE_LABELS: [string, string][] = [
  ['dataset_prepared', '1. Prepare Biodiversity Dataset'],
  ['dataset_uploaded', '2. Import Dataset into Adaption'],
  ['adapt_launched', '3. Launch Adaptive Data'],
  ['evaluation', '4. Review Dataset Quality Evaluation'],
  ['training_started', '5. Start AutoScientist Training'],
  ['checkpoint_downloaded', '6. Download Trained Checkpoint'],
  ['model_registered', '7. Register Model in SignalDNA'],
]

export default function AdaptionPage() {
  const toast = useToast()
  const st = useAsync(() => api.get('/adaption/status'), [])
  const ds = useAsync(() => api.get('/adaption/datasets'), [])
  const act = useAsync(() => api.get('/adaption/activity'), [])
  const [models, setModels] = useState<any>(null)
  const [modelsErr, setModelsErr] = useState<any>(null)

  const [prep, setPrep] = useState<any>(null)
  const [dsName, setDsName] = useState('signaldna-biodiversity')
  const [datasetId, setDatasetId] = useState('')
  const [dsStatus, setDsStatus] = useState<any>(null)
  const [dsEval, setDsEval] = useState<any>(null)
  const [maxRows, setMaxRows] = useState('')
  const [augment, setAugment] = useState(false)
  const [confirmCost, setConfirmCost] = useState(false)

  const [selectedModel, setSelectedModel] = useState('')
  const [method, setMethod] = useState<'instruction' | 'alignment'>('instruction')
  const [maxIter, setMaxIter] = useState('')
  const [expId, setExpId] = useState('')
  const [runInfo, setRunInfo] = useState<any>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [lastErr, setLastErr] = useState<string | null>(null)

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key); setLastErr(null)
    try { await fn(); act.reload() } catch (e: any) { setLastErr(e.message); toast('err', e.message) } finally { setBusy(null) }
  }

  const loadModels = () => run('models', async () => {
    setModelsErr(null)
    try {
      const m = await api.get('/adaption/models')
      setModels(m)
      const list = m.training_models?.models || []
      if (list.length && !selectedModel) setSelectedModel(list[0].id)
    } catch (e: any) { setModelsErr(e.message); throw e }
  })

  const connected = Boolean(st.data?.connected)
  const ev = act.data?.workflow_evidence || {}

  return (
    <>
      <PageHeader title="Adaption AI Workspace" sub="Real integration via the official `adaption` Python SDK (Adaptive Data + AutoScientist). No calls are simulated; every job status, quality score and error comes directly from the Adaption API."
        right={<Btn onClick={() => { st.reload(); ds.reload(); act.reload() }}><RefreshCw size={12} /> Refresh</Btn>} />

      {/* Connection status banner */}
      <Card className="mb-4" title="Adaption Account Status">
        {st.loading ? <Loading /> : st.error ? <ErrorBox error={st.error} /> : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Badge tone={connected ? 'known' : 'failed'}>{st.data.state}</Badge>
                {st.data.sdk && <span className="font-mono text-xs text-mute">adaption SDK v{st.data.sdk}</span>}
              </div>
              <p className="mt-1 text-xs text-mute">{st.data.message}</p>
              {st.data.credits_note && <p className="mt-1 text-[11px] text-mute">{st.data.credits_note}</p>}
            </div>
            {!connected && (
              <div className="rounded border border-warn/50 bg-warn/10 px-3 py-2 text-xs text-warn">
                <b>CONNECT ADAPTION ACCOUNT:</b> Set <code className="font-mono">ADAPTION_API_KEY</code> in <code className="font-mono">forestguard-ai/.env</code> and restart the backend.
              </div>
            )}
          </div>
        )}
      </Card>

      {lastErr && <div className="mb-4"><ErrorBox error={{ message: lastErr }} /></div>}

      {/* Judges' 7-stage evidence checklist */}
      <Card className="mb-4" title="Workflow Evidence Tracker (recorded from real API responses)">
        <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-4 text-xs">
          {STAGE_LABELS.map(([k, label]) => (
            <div key={k} className={`flex items-center gap-2 rounded border px-2.5 py-2 ${ev[k] ? 'border-emerald/50 bg-emerald/10 text-emerald' : 'border-line text-mute'}`}>
              {ev[k] ? <CheckCircle2 size={14} /> : <Circle size={14} />}
              <span>{label}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Step 1 & 2: Prepare + Import Dataset */}
        <Card title="1-2. Prepare & Import Biodiversity Dataset">
          <p className="mb-3 text-xs text-mute">Converts analysed observations (acoustic/visual descriptors, species references, ecological context, noise, ambiguous and unknown pattern investigations) into an instruction/response CSV with explicit provenance separating real observations from policy templates.</p>
          <div className="flex flex-wrap gap-2 text-xs">
            <Btn disabled={busy !== null} onClick={() => run('prep', async () => { const r = await api.post('/adaption/datasets/prepare'); setPrep(r); toast('ok', `Prepared ${r.rows} rows`) })}>Prepare local CSV</Btn>
            <input placeholder="Adaption dataset name" value={dsName} onChange={(e) => setDsName(e.target.value)} />
            <Btn kind="primary" disabled={busy !== null} onClick={() => run('upload', async () => {
              const r = await api.post('/adaption/datasets/create', { name: dsName, path: prep?.path })
              setPrep(r.prepared); const id = r.upload?.dataset_id || r.upload?.id || ''
              if (id) setDatasetId(id)
              toast('ok', `Uploaded dataset ${id}`); ds.reload()
            })}><Upload size={12} /> Prepare & Upload to Adaption</Btn>
          </div>
          {prep && <div className="mt-3"><Kv data={{ rows: prep.rows, real_observations: prep.real_observation_rows, generated_templates: prep.generated_rows, by_type: prep.by_type, file: prep.path }} /></div>}
        </Card>

        {/* Step 3: Adaptive Data */}
        <Card title="3. Adaptive Data (Optimisation, Augmentation & Evaluation)">
          <div className="space-y-2 text-xs">
            <input className="w-full" placeholder="Adaption dataset_id" value={datasetId} onChange={(e) => setDatasetId(e.target.value)} />
            <div className="flex flex-wrap items-center gap-3">
              <label>max_rows (optional) <input className="w-24" type="number" value={maxRows} onChange={(e) => setMaxRows(e.target.value)} /></label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={augment} onChange={(e) => setAugment(e.target.checked)} /> Also launch augmentation</label>
              <label className="flex items-center gap-1.5 text-warn"><input type="checkbox" checked={confirmCost} onChange={(e) => setConfirmCost(e.target.checked)} /> Confirm credit/time cost before launching paid jobs</label>
            </div>
            <div className="flex flex-wrap gap-2">
              <Btn disabled={!datasetId || busy !== null} onClick={() => run('est', async () => { const r = await api.post(`/adaption/datasets/${datasetId}/adapt`, { max_rows: maxRows ? +maxRows : undefined, estimate: true }); toast('info', `Estimate: ~${r.adapt?.estimated_minutes ?? '?'} min, ${r.adapt?.estimated_credits_consumed ?? '?'} credits`) })}>Estimate</Btn>
              <Btn kind="primary" disabled={!datasetId || !confirmCost || busy !== null} onClick={() => run('adapt', async () => { const r = await api.post(`/adaption/datasets/${datasetId}/adapt`, { max_rows: maxRows ? +maxRows : undefined, augment, confirm_cost: confirmCost }); toast('ok', `Adaptive Data launched (run ${r.adapt?.run_id || 'started'})`) })}><Sparkles size={12} /> Run Adaptive Data</Btn>
              <Btn disabled={!datasetId || busy !== null} onClick={() => run('dstat', async () => { setDsStatus(await api.get(`/adaption/datasets/${datasetId}/status`)) })}>Poll Status</Btn>
              <Btn disabled={!datasetId || busy !== null} onClick={() => run('deval', async () => { setDsEval(await api.get(`/adaption/datasets/${datasetId}/evaluation`)) })}>Get Evaluation</Btn>
              <Btn disabled={!datasetId || busy !== null} onClick={() => run('ddown', async () => { const r = await api.get(`/adaption/datasets/${datasetId}/download?format=csv`); toast('ok', `Downloaded ${r.bytes} bytes to ${r.path}`) })}><Download size={12} /> Download CSV</Btn>
            </div>
            {dsStatus && <div className="mt-2 rounded border border-line p-2"><Kv data={{ status: dsStatus.status?.status, rows: dsStatus.status?.row_count, progress: dsStatus.status?.progress, error: dsStatus.status?.error_data }} /></div>}
            {dsEval && (
              <div className="mt-2 rounded border border-line p-2">
                <div className="mb-1 font-semibold">Quality Before vs After</div>
                <Kv data={{ dataset_status: dsEval.dataset_status, eval_status: dsEval.evaluation?.status, grade_before: dsEval.evaluation?.quality?.grade_before ?? dsEval.evaluation_summary?.grade_before, grade_after: dsEval.evaluation?.quality?.grade_after ?? dsEval.evaluation_summary?.grade_after, score_before: dsEval.evaluation?.quality?.score_before ?? dsEval.evaluation_summary?.score_before, score_after: dsEval.evaluation?.quality?.score_after ?? dsEval.evaluation_summary?.score_after, improvement_pct: dsEval.evaluation?.quality?.improvement_percent ?? dsEval.evaluation_summary?.improvement_percent }} />
              </div>
            )}
          </div>
        </Card>

        {/* Step 4 & 5: AutoScientist Training */}
        <Card title="4-5. AutoScientist Training & SignalDNA Registration">
          <div className="space-y-2 text-xs">
            <div className="flex flex-wrap gap-2">
              <Btn disabled={busy !== null} onClick={loadModels}>Fetch Supported Models</Btn>
              {models?.training_models?.models?.length > 0 && (
                <select value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)}>
                  {models.training_models.models.map((m: any) => <option key={m.id} value={m.id}>{m.display_name || m.id} ({m.api_model_size || ''})</option>)}
                </select>
              )}
              <select value={method} onChange={(e) => setMethod(e.target.value as any)}>
                <option value="instruction">instruction</option>
                <option value="alignment">alignment</option>
              </select>
              <input className="w-28" type="number" placeholder="max_iterations" value={maxIter} onChange={(e) => setMaxIter(e.target.value)} />
            </div>
            {modelsErr && <div className="text-bad">{modelsErr}</div>}
            <div className="flex flex-wrap gap-2">
              <Btn kind="primary" disabled={!datasetId || !confirmCost || busy !== null} onClick={() => run('train', async () => {
                const r = await api.post('/adaption/training/start', { dataset_id: datasetId, model: selectedModel || undefined, training_method: method, max_iterations: maxIter ? +maxIter : undefined, confirm_cost: confirmCost })
                setExpId(r.id); setRunInfo(r); toast('ok', `AutoScientist run ${r.id} started (${r.status})`)
              })}><Play size={12} /> Start AutoScientist</Btn>
              <input className="flex-1" placeholder="experiment_id" value={expId} onChange={(e) => setExpId(e.target.value)} />
              <Btn disabled={!expId || busy !== null} onClick={() => run('poll', async () => { const r = await api.get(`/adaption/training/${expId}`); setRunInfo(r); toast('info', `Status: ${r.status}`) })}>Poll Run</Btn>
              <Btn disabled={!expId || busy !== null} onClick={() => run('ckpt', async () => { const r = await api.post(`/adaption/training/${expId}/download`); toast('ok', `Checkpoint downloaded (${r.bytes} bytes) & registered as Model #${r.model_registry_id}`); loadModels() })}><Download size={12} /> Download & Register</Btn>
            </div>
            {runInfo && (
              <div className="mt-2 rounded border border-line p-2">
                <Kv data={{ experiment_id: runInfo.id, status: runInfo.status, model: runInfo.model, iterations: `${runInfo.iterations_completed}/${runInfo.max_iterations}`, best_win_rate: runInfo.best_win_rate, target_win_rate: runInfo.target_win_rate, download_available: runInfo.download_available, best_hyperparams: runInfo.best_hyperparams, error: runInfo.error }} />
              </div>
            )}
            <p className="text-[11px] text-mute">Note: An AutoScientist language model is registered for biodiversity evidence interpretation, summarisation and report reasoning. It does not replace the audio/image classifiers or numerical novelty detection.</p>
          </div>
        </Card>

        {/* Dataset History & Imported Models */}
        <Card title="Dataset Upload History & Imported Models">
          {ds.loading ? <Loading /> : (
            <div className="space-y-3 text-xs">
              <div>
                <div className="mb-1 font-semibold text-mute">Local upload history</div>
                {ds.data?.local_uploads?.length ? (
                  <ul className="space-y-1">{ds.data.local_uploads.map((u: any, i: number) => (
                    <li key={i} className="flex items-center justify-between rounded border border-line px-2 py-1">
                      <button className="font-mono text-emerald underline" onClick={() => setDatasetId(u.dataset_id)}>{u.dataset_id}</button>
                      <span className="text-mute">{u.local_row_count} rows · {u.status_at_upload}</span>
                    </li>
                  ))}</ul>
                ) : <div className="text-mute">No Adaption uploads yet.</div>}
              </div>
              {ds.data?.remote?.length > 0 && (
                <div>
                  <div className="mb-1 font-semibold text-mute">Remote Adaption datasets</div>
                  <ul className="max-h-36 space-y-1 overflow-y-auto">{ds.data.remote.map((r: any) => (
                    <li key={r.dataset_id} className="flex justify-between rounded border border-line px-2 py-1">
                      <button className="font-mono text-emerald underline" onClick={() => setDatasetId(r.dataset_id)}>{r.dataset_id}</button>
                      <span className="text-mute">{r.name || '—'} · {r.status} · {r.row_count ?? '?'} rows</span>
                    </li>
                  ))}</ul>
                </div>
              )}
              {models?.imported?.length > 0 && (
                <div>
                  <div className="mb-1 font-semibold text-mute">Imported into SignalDNA registry</div>
                  <ul className="space-y-1">{models.imported.map((m: any) => <li key={m.id} className="rounded border border-line p-2"><b>#{m.id} {m.name}</b> v{m.version} · exp {m.config?.experiment_id} · win_rate {m.config?.best_win_rate ?? 'n/a'}</li>)}</ul>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      {/* Activity log */}
      <Card className="mt-4" title="Adaption Activity Log">
        {act.loading ? <Loading /> : act.data?.events?.length === 0 ? <Empty title="No Adaption activity recorded yet" /> : (
          <div className="max-h-72 overflow-y-auto"><table className="w-full text-left text-xs">
            <thead className="text-mute"><tr><th className="p-1.5">Time</th><th>Stage</th><th>Status</th><th>Dataset / Exp</th><th>Error</th></tr></thead>
            <tbody>{act.data?.events?.map((e: any) => (
              <tr key={e.id} className="border-t border-line">
                <td className="p-1.5 font-mono text-mute">{e.at.slice(0, 19)}</td>
                <td className="p-1.5">{e.stage}</td>
                <td className="p-1.5"><Badge tone={e.error ? 'failed' : 'completed'}>{e.status}</Badge></td>
                <td className="p-1.5 font-mono">{e.dataset_id || ''}{e.experiment_id ? ` / ${e.experiment_id}` : ''}</td>
                <td className="p-1.5 text-bad">{e.error || '—'}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  )
}
