/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function WelfareAlerts() {
  const toast = useToast()
  const list = useAsync(() => api.get('/welfare-alerts'), [])
  const [title, setTitle] = useState('')
  const [type, setType] = useState('unusual_vocalization')
  const [nodeId, setNodeId] = useState('')
  const [baseline, setBaseline] = useState('')
  const [busy, setBusy] = useState(false)

  const create = async () => {
    if (!title.trim()) return toast('err', 'Enter a concern description')
    setBusy(true)
    try {
      await api.post('/welfare-alerts', { title, concern_type: type, node_id: nodeId || undefined, baseline_change: baseline || undefined, is_simulated: true })
      setTitle(''); setBaseline(''); toast('ok', 'Possible welfare concern logged for expert review')
      list.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  const review = async (id: number, status: string) => {
    try {
      await api.patch(`/welfare-alerts/${id}`, { review_status: status, reviewed_by: 'Forest Officer' })
      toast('ok', `Alert #${id} marked ${status}`); list.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  return (
    <>
      <PageHeader title="Welfare Review Alerts" sub="Possible animal welfare concerns flagged for authorised forest officers and wildlife veterinarians. Never diagnoses injury, pain, disease, fear, or pregnancy, and never autonomously intervenes." />
      <div className="mb-4 flex items-start gap-2 rounded-lg border border-warn/40 bg-warn/10 p-3 text-xs text-warn">
        <AlertTriangle size={15} className="mt-0.5 shrink-0" />
        <span>A loud call, barking episode, or unusual sound does NOT prove fear, pain, injury, or disease. Predator playback deterrence and autonomous feeding/medication are prohibited by design.</span>
      </div>

      <Card className="mb-4" title="Log possible welfare concern (evidence-backed review)">
        <div className="grid gap-2 md:grid-cols-4 text-xs">
          <input className="md:col-span-2" placeholder="Observed anomaly (e.g. prolonged immobility near node)" value={title} onChange={(e) => setTitle(e.target.value)} />
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="unusual_vocalization">unusual_vocalization</option>
            <option value="activity_change">activity_change</option>
            <option value="prolonged_immobility">prolonged_immobility</option>
            <option value="possible_injury">possible_injury</option>
          </select>
          <input placeholder="Node ID (optional)" value={nodeId} onChange={(e) => setNodeId(e.target.value)} />
          <input className="md:col-span-3" placeholder="Observed change from baseline" value={baseline} onChange={(e) => setBaseline(e.target.value)} />
          <Btn kind="primary" disabled={busy} onClick={create}>Log for Expert Review</Btn>
        </div>
      </Card>

      <Card title="Welfare review queue">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.data.items.length === 0 ? <Empty title="No welfare alerts" /> : (
          <div className="space-y-3 text-xs">
            {list.data.items.map((w: any) => (
              <div key={w.id} className="rounded border border-line p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><b>#{w.id} {w.title}</b> <Badge>{w.concern_type}</Badge> <Badge tone={w.review_status === 'escalated_vet' ? 'ambiguous' : 'known'}>{w.review_status}</Badge> {w.is_simulated && <DemoBadge />}</div>
                  <span className="font-mono text-mute">{w.created_at.slice(0, 19)}</span>
                </div>
                <div className="mt-1 text-mute">Node: {w.node_id || '—'} · Location quality: {w.location_quality} · Model: {w.model_version}</div>
                <div className="mt-1"><b>Baseline change:</b> {w.baseline_change}</div>
                <div className="mt-1 text-warn"><b>Uncertainty:</b> {w.uncertainty}</div>
                <div className="mt-1 text-emerald"><b>Recommended:</b> {w.recommended_action}</div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {['under_review', 'escalated_vet', 'dismissed'].map((s) => <Btn key={s} onClick={() => review(w.id, s)}>{s}</Btn>)}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </>
  )
}
