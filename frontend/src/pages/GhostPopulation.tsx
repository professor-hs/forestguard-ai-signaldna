/* eslint-disable @typescript-eslint/no-explicit-any */
import { useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Cpu, RefreshCw, Upload } from 'lucide-react'
import { Badge, Btn, Card, Empty, ErrorBox, Kv, Loading, PageHeader, Pagination, Stat, chartTip, useAsync, useToast } from '../components/ui'
import { api, fmt, pct } from '../services/api'

const TABS = [
  ['overview', 'A. Mission Overview'],
  ['map', 'B. Ghost Population Map'],
  ['species', 'C. Species Intelligence'],
  ['bias', 'D. Observation Bias'],
  ['regional', 'E. Regional Intelligence'],
  ['planner', 'F. Field Verification Planner'],
  ['blind', 'G. BLIND Analysis'],
] as const

const axis = { stroke: '#6b7f75', fontSize: 11 }

export default function GhostPopulation() {
  const toast = useToast()
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('overview')
  const [busy, setBusy] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const ov = useAsync(() => api.get('/ghost-population/overview'), [])
  const ingested = Boolean(ov.data?.ingested)
  const trained = Boolean(ov.data?.model_trained)

  const dq = useAsync(() => (ingested ? api.get('/ghost-population/data-quality') : Promise.resolve(null)), [ingested, ov.data?.run_id])
  const perf = useAsync(() => (trained ? api.get('/ghost-population/model-performance') : Promise.resolve(null)), [trained, ov.data?.run_id])
  const sites = useAsync(() => (trained ? api.get('/ghost-population/sites-summary') : Promise.resolve(null)), [trained, ov.data?.run_id])
  const spTrends = useAsync(() => (trained ? api.get('/ghost-population/species-trends') : Promise.resolve(null)), [trained, ov.data?.run_id])
  const regTrends = useAsync(() => (trained ? api.get('/ghost-population/regional-trends') : Promise.resolve(null)), [trained, ov.data?.run_id])
  const bias = useAsync(() => (trained ? api.get('/ghost-population/observation-bias') : Promise.resolve(null)), [trained, ov.data?.run_id])
  const plan = useAsync(() => (trained ? api.get('/ghost-population/field-verification') : Promise.resolve(null)), [trained, ov.data?.run_id])

  const [blindPage, setBlindPage] = useState(1)
  const [blindRegion, setBlindRegion] = useState('')
  const blind = useAsync(
    () => (trained ? api.get(`/ghost-population/blind-predictions?page=${blindPage}&page_size=25${blindRegion ? `&region=${blindRegion}` : ''}`) : Promise.resolve(null)),
    [trained, ov.data?.run_id, blindPage, blindRegion],
  )

  const [budget, setBudget] = useState(30)
  const [minPerReg, setMinPerReg] = useState(2)
  const [manualInc, setManualInc] = useState('')
  const [manualExc, setManualExc] = useState('')

  const upload = async () => {
    const fl = fileRef.current?.files
    if (!fl?.length) return toast('err', 'Choose the Mission 02 ZIP or 6 CSV files')
    const fd = new FormData()
    if (fl.length === 1 && fl[0].name.toLowerCase().endsWith('.zip')) fd.append('zip_file', fl[0])
    else Array.from(fl).forEach((f) => fd.append('files', f))
    setBusy('ingest')
    try {
      const r = await api.form('/ghost-population/ingest', fd)
      toast('ok', `Ingested ${r.counts.sites} sites, ${r.counts.surveys} surveys (${r.counts.cal_sites} CAL / ${r.counts.blind_sites} BLIND)`)
      ov.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(null) }
  }

  const runTrain = async () => {
    setBusy('train')
    try {
      const r = await api.post('/ghost-population/train', { budget_limit: budget, min_per_region: minPerReg })
      toast('ok', `Trained ${r.model_version} strictly on CAL sites. Brier=${r.metrics.occupancy_model.brier_score} (vs raw ${r.metrics.raw_detection_baseline.brier_score}).`)
      ov.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(null) }
  }

  const reopt = async () => {
    setBusy('opt')
    try {
      const inc = manualInc.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean)
      const exc = manualExc.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean)
      const r = await api.post('/ghost-population/field-verification/optimize', {
        budget_limit: budget, min_per_region: minPerReg, manual_include: inc, manual_exclude: exc,
      })
      toast(r.feasible ? 'ok' : 'err', r.message)
      plan.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(null) }
  }

  return (
    <>
      <PageHeader title="Mission 02 — The Ghost Population" sub="Sampling-bias correction, hierarchical occupancy-detection modelling, CAL/BLIND isolation, and constrained MILP field-verification planning. Core pipeline runs 100% offline."
        right={<>
          <input ref={fileRef} type="file" multiple accept=".zip,.csv" className="text-xs" />
          <Btn disabled={busy !== null} onClick={upload}><Upload size={12} /> {busy === 'ingest' ? 'Ingesting...' : 'Ingest ZIP / CSVs'}</Btn>
          <Btn kind="primary" disabled={!ingested || busy !== null} onClick={runTrain}><Cpu size={12} /> {busy === 'train' ? 'Training...' : 'Train CAL & Analyse'}</Btn>
        </>} />

      <div className="mb-4 flex flex-wrap gap-1.5 border-b border-line pb-2">
        {TABS.map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${tab === id ? 'bg-emerald/15 text-emerald border border-emerald/40' : 'text-mute hover:bg-panel2'}`}>
            {label}
          </button>
        ))}
      </div>

      {ov.loading ? <Loading /> : ov.error ? <ErrorBox error={ov.error} retry={ov.reload} /> : !ingested ? (
        <Empty title="No Mission 02 dataset ingested yet" hint="Upload the supplementary ZIP (or all 6 CSVs: sites.csv, species.csv, surveys.csv, detector_outputs.csv, habitat_by_wave.csv, reference_occupancy.csv) using the controls above. Raw files are preserved unchanged." />
      ) : (
        <>
          {tab === 'overview' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Stat label="Sites" value={ov.data.counts.sites} hint={`${ov.data.counts.cal_sites} CAL · ${ov.data.counts.blind_sites} BLIND`} />
                <Stat label="Species / Regions" value={`${ov.data.counts.species} / ${ov.data.counts.regions}`} hint={ov.data.counts.region_names?.join(', ')} />
                <Stat label="Surveys / Detections" value={`${ov.data.counts.surveys} / ${ov.data.counts.detector_outputs}`} hint={`Waves: ${ov.data.counts.waves?.join(', ')}`} />
                <Stat label="Model Status" value={trained ? 'TRAINED' : 'INGESTED'} tone={trained ? 'lime' : 'warn'} hint={ov.data.model_version} />
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                <Card title="Data Quality & Cleaning Report">
                  {dq.data && <>
                    <Kv data={{ dataset_version: dq.data.dataset_version, corrected_fields: dq.data.report.corrected_fields, missing_values: dq.data.report.missing_values, duplicate_records: dq.data.report.duplicate_records, invalid_records: dq.data.report.invalid_records, zero_active_surveys: dq.data.report.zero_active_minute_surveys }} />
                    <div className="mt-3 overflow-x-auto"><table className="w-full text-left text-xs">
                      <thead className="text-mute"><tr><th className="p-1">File</th><th>Orig</th><th>Clean</th><th>Miss</th><th>Dup</th><th>Inv</th></tr></thead>
                      <tbody>{Object.entries(dq.data.report.files || {}).map(([f, v]: any) => (
                        <tr key={f} className="border-t border-line font-mono"><td className="p-1">{f}</td><td>{v.original}</td><td>{v.cleaned}</td><td>{v.missing_values}</td><td>{v.duplicates}</td><td>{v.invalid}</td></tr>
                      ))}</tbody>
                    </table></div>
                  </>}
                </Card>
                <Card title="CAL / BLIND Isolation & Site-Grouped CV Performance">
                  {dq.data && <Kv data={{ split_method: dq.data.cal_blind_split.method, cal_sites: dq.data.cal_blind_split.cal_site_count, blind_sites: dq.data.cal_blind_split.blind_site_count, overlap: dq.data.cal_blind_split.cal_blind_overlap }} />}
                  {dq.data && <p className="mt-2 text-xs text-warn">{dq.data.cal_blind_split.note}</p>}
                  {perf.data?.trained && (
                    <div className="mt-3 rounded border border-line p-3 text-xs">
                      <div className="mb-1 font-semibold text-emerald">{perf.data.metrics.validation_strategy}</div>
                      <Kv data={{
                        'Occupancy Brier / LogLoss': `${perf.data.metrics.occupancy_model.brier_score} / ${perf.data.metrics.occupancy_model.log_loss}`,
                        'Raw Baseline Brier / LogLoss': `${perf.data.metrics.raw_detection_baseline.brier_score} / ${perf.data.metrics.raw_detection_baseline.log_loss}`,
                        'Brier Improvement vs Raw': perf.data.metrics.improvement_vs_raw.brier_delta,
                        'Occupancy ROC-AUC / Precision / Recall': `${perf.data.metrics.occupancy_model.roc_auc ?? 'n/a'} / ${perf.data.metrics.occupancy_model.precision} / ${perf.data.metrics.occupancy_model.recall}`,
                        'Calibrated FP Rate': perf.data.metrics.calibrated_false_positive_rate,
                      }} />
                    </div>
                  )}
                </Card>
              </div>
            </div>
          )}

          {tab === 'map' && (
            <Card title="Ghost Population Site Distribution (by Region)">
              {!trained ? <Empty title="Train the CAL model first" /> : sites.loading ? <Loading /> : (
                <>
                  <p className="mb-3 text-xs text-warn">{sites.data?.note}</p>
                  <div className="grid gap-4 lg:grid-cols-3">
                    {Array.from(new Set((sites.data?.items || []).map((x: any) => x.region))).sort().map((reg: any) => (
                      <div key={reg} className="rounded border border-line p-3">
                        <div className="mb-2 flex justify-between text-xs font-semibold"><span>{reg}</span><span className="text-mute">{(sites.data.items || []).filter((x: any) => x.region === reg).length} sites</span></div>
                        <div className="grid max-h-96 grid-cols-2 gap-1.5 overflow-y-auto text-[11px]">
                          {(sites.data.items || []).filter((x: any) => x.region === reg).map((s: any) => (
                            <div key={s.site_id} className="rounded border border-line bg-panel2 p-2">
                              <div className="flex justify-between font-mono"><b>{s.site_id}</b><Badge tone={s.split === 'BLIND' ? 'ambiguous' : 'known'}>{s.split}</Badge></div>
                              <div className="mt-1 text-mute">occ {pct(s.estimated_occupancy)} · cov {pct(s.observation_coverage)}</div>
                              <div className="text-lime">prio {fmt(s.priority, 3)} · cost {s.audit_cost}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </Card>
          )}

          {tab === 'species' && (
            <Card title="Species Occupancy Trends & Ghost Classification">
              {!trained ? <Empty title="Train the CAL model first" /> : spTrends.loading ? <Loading /> : (
                <div className="overflow-x-auto"><table className="w-full text-left text-xs">
                  <thead className="text-mute"><tr><th className="p-2">Species</th><th>Guild</th><th>Weight</th><th>Δ Occ</th><th>Δ Raw</th><th>Classification</th><th>Explanation</th></tr></thead>
                  <tbody>{(spTrends.data?.items || []).map((s: any) => (
                    <tr key={s.species_id} className="border-t border-line align-top">
                      <td className="p-2 font-mono">{s.species_id}<div className="text-mute">{s.name}</div></td>
                      <td className="p-2">{s.guild}</td>
                      <td className="p-2 font-mono">{s.conservation_weight}</td>
                      <td className="p-2 font-mono">{fmt(s.delta_occupancy, 3)}</td>
                      <td className="p-2 font-mono">{fmt(s.delta_raw_detection, 3)}</td>
                      <td className="p-2"><Badge tone={s.trend_category.includes('decline') ? 'failed' : s.trend_category.includes('Apparent') ? 'ambiguous' : 'known'}>{s.trend_category}</Badge></td>
                      <td className="p-2 text-mute">{s.explanation}</td>
                    </tr>
                  ))}</tbody>
                </table></div>
              )}
            </Card>
          )}

          {tab === 'bias' && (
            <div className="grid gap-4 lg:grid-cols-2">
              {!trained ? <Empty title="Train the CAL model first" /> : bias.loading ? <Loading /> : <>
                <Card title="Raw Detection vs Bias-Corrected Occupancy by Wave">
                  <ResponsiveContainer height={240}><LineChart data={bias.data.by_wave}><CartesianGrid stroke="#263630" /><XAxis dataKey="wave" {...axis} /><YAxis {...axis} domain={[0, 1]} /><Tooltip {...chartTip} /><Legend /><Line dataKey="raw_detection_rate" name="Raw detection" stroke="#e0b04a" strokeWidth={2} /><Line dataKey="estimated_occupancy" name="Est. occupancy" stroke="#34c38f" strokeWidth={2} /><Line dataKey="active_ratio" name="Active effort ratio" stroke="#6fb7e0" strokeDasharray="4 4" /></LineChart></ResponsiveContainer>
                </Card>
                <Card title="Environmental Interference (Noise, Rain, Obstruction)">
                  <ResponsiveContainer height={240}><BarChart data={bias.data.by_wave}><CartesianGrid stroke="#263630" /><XAxis dataKey="wave" {...axis} /><YAxis {...axis} domain={[0, 1]} /><Tooltip {...chartTip} /><Legend /><Bar dataKey="mean_noise" name="Noise" fill="#e0b04a" /><Bar dataKey="mean_rain" name="Rain" fill="#6fb7e0" /><Bar dataKey="mean_obstruction" name="Obstruction" fill="#e0675a" /></BarChart></ResponsiveContainer>
                </Card>
                <Card title="Firmware Distribution"><Kv data={Object.fromEntries((bias.data.firmware_distribution || []).map((x: any) => [x.firmware, x.count]))} /></Card>
                <Card title="Modality Distribution & Zero-Active Surveys"><Kv data={{ ...Object.fromEntries((bias.data.modality_distribution || []).map((x: any) => [x.modality, x.count])), zero_active_by_wave: bias.data.by_wave.map((w: any) => `${w.wave}:${w.zero_active_surveys}`).join(', ') }} /></Card>
              </>}
            </div>
          )}

          {tab === 'regional' && (
            <div className="space-y-4">
              {!trained ? <Empty title="Train the CAL model first" /> : regTrends.loading ? <Loading /> : (regTrends.data?.items || []).map((r: any) => (
                <Card key={r.region} title={`${r.region} (${r.n_sites} sites) — ${r.trend_category}`} right={r.high_bias_warning && <Badge tone="ambiguous">HIGH BIAS DIVERGENCE ({fmt(r.bias_divergence, 3)})</Badge>}>
                  <p className="mb-3 text-xs text-mute">{r.explanation} (Δ raw detection: {fmt(r.delta_raw_detection, 3)} vs Δ corrected occupancy: {fmt(r.delta_occupancy, 3)})</p>
                  <ResponsiveContainer height={200}><LineChart data={r.timeline}><CartesianGrid stroke="#263630" /><XAxis dataKey="wave" {...axis} /><YAxis {...axis} domain={[0, 1]} /><Tooltip {...chartTip} /><Legend /><Line dataKey="raw_detection_rate" name="Raw detection" stroke="#e0b04a" /><Line dataKey="estimated_occupancy" name="Estimated occupancy" stroke="#34c38f" strokeWidth={2} /><Line dataKey="observation_coverage" name="Observation coverage" stroke="#a5d86a" strokeDasharray="3 3" /></LineChart></ResponsiveContainer>
                </Card>
              ))}
            </div>
          )}

          {tab === 'planner' && (
            <div className="space-y-4">
              <Card title="Constrained MILP Field-Verification Optimiser">
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <label>Budget limit <input type="number" className="w-20" value={budget} onChange={(e) => setBudget(+e.target.value)} /></label>
                  <label>Min sites/region <input type="number" className="w-20" value={minPerReg} onChange={(e) => setMinPerReg(+e.target.value)} /></label>
                  <input className="w-48" placeholder="Manual include (SITE-001,...)" value={manualInc} onChange={(e) => setManualInc(e.target.value)} />
                  <input className="w-48" placeholder="Manual exclude (SITE-002,...)" value={manualExc} onChange={(e) => setManualExc(e.target.value)} />
                  <Btn kind="primary" disabled={!trained || busy !== null} onClick={reopt}><RefreshCw size={12} /> Re-optimise</Btn>
                </div>
              </Card>
              {!trained ? <Empty title="Train the CAL model first" /> : plan.loading ? <Loading /> : !plan.data?.feasible ? (
                <ErrorBox error={{ message: plan.data?.message || 'Infeasible constraints' }} />
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                    <Stat label="Selected Sites" value={plan.data.selected_sites.length} />
                    <Stat label="Budget Used" value={`${plan.data.total_cost} / ${plan.data.budget_limit}`} tone="lime" />
                    <Stat label="Remaining Budget" value={plan.data.remaining_budget} />
                    <Stat label="Regional Coverage" value={Object.entries(plan.data.regional_counts || {}).map(([k, v]) => `${k}:${v}`).join(' · ')} />
                  </div>
                  <Card title="Recommended Verification Sites">
                    <div className="overflow-x-auto"><table className="w-full text-left text-xs">
                      <thead className="text-mute"><tr><th className="p-2">Site</th><th>Region</th><th>Split</th><th>Audit Cost</th><th>Priority</th><th>Reason for selection</th></tr></thead>
                      <tbody>{plan.data.selected_sites.map((s: any) => (
                        <tr key={s.site_id} className="border-t border-line">
                          <td className="p-2 font-mono text-lime">{s.site_id} {s.manual_override && <Badge tone="ambiguous">MANUAL</Badge>}</td>
                          <td className="p-2">{s.region}</td><td className="p-2"><Badge>{s.split}</Badge></td>
                          <td className="p-2 font-mono">{s.audit_cost}</td><td className="p-2 font-mono font-bold">{fmt(s.priority, 4)}</td>
                          <td className="p-2 text-mute">{s.reason}</td>
                        </tr>
                      ))}</tbody>
                    </table></div>
                  </Card>
                </>
              )}
            </div>
          )}

          {tab === 'blind' && (
            <Card title="Independent BLIND Site Predictions (No Ground Truth Used)" right={<select className="text-xs" value={blindRegion} onChange={(e) => { setBlindRegion(e.target.value); setBlindPage(1) }}><option value="">All regions</option>{(ov.data.counts.region_names || []).map((r: string) => <option key={r}>{r}</option>)}</select>}>
              {!trained ? <Empty title="Train the CAL model first" /> : blind.loading ? <Loading /> : (
                <>
                  <p className="mb-3 text-xs text-warn">{blind.data?.isolation_note}</p>
                  <div className="overflow-x-auto"><table className="w-full text-left text-xs">
                    <thead className="text-mute"><tr><th className="p-2">Site</th><th>Region</th><th>Species</th><th>Wave</th><th>Est. Occ (90% CI)</th><th>Det. Prob</th><th>Coverage</th><th>Confidence</th><th>Priority</th></tr></thead>
                    <tbody>{(blind.data?.items || []).map((p: any, i: number) => (
                      <tr key={i} className="border-t border-line">
                        <td className="p-2 font-mono">{p.site_id}</td><td className="p-2">{p.region}</td><td className="p-2 font-mono">{p.species_id}</td><td className="p-2 font-mono">{p.wave}</td>
                        <td className="p-2 font-mono">{fmt(p.estimated_occupancy, 3)} [{fmt(p.ci_low, 2)}, {fmt(p.ci_high, 2)}]</td>
                        <td className="p-2 font-mono">{fmt(p.detection_prob, 3)}</td><td className="p-2 font-mono">{pct(p.observation_coverage)}</td>
                        <td className="p-2"><Badge>{p.confidence_category}</Badge></td><td className="p-2 font-mono">{fmt(p.priority_score, 3)}</td>
                      </tr>
                    ))}</tbody>
                  </table></div>
                  {blind.data && <Pagination page={blindPage} pageSize={25} total={blind.data.total} onPage={setBlindPage} />}
                </>
              )}
            </Card>
          )}
        </>
      )}
    </>
  )
}
