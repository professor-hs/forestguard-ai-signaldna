/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Flame } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function Hazards() {
  const toast = useToast()
  const list = useAsync(() => api.get('/hazards'), [])
  const [type, setType] = useState('possible_fire')
  const [nodeId, setNodeId] = useState('')
  const [temp, setTemp] = useState('56.4')
  const [smoke, setSmoke] = useState('380')
  const [busy, setBusy] = useState(false)

  const create = async () => {
    setBusy(true)
    try {
      await api.post('/hazards', {
        hazard_type: type, node_id: nodeId || undefined,
        sensor_readings: { temperature_c: +temp, smoke_ppm: +smoke },
        evidence: { note: 'Reported from environmental sensor threshold' },
        is_simulated: true,
      })
      toast('ok', 'Hazard indicator logged for human verification'); list.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  const review = async (id: number, status: string) => {
    try {
      await api.patch(`/hazards/${id}`, { review_status: status, reviewed_by: 'Forest Officer' })
      toast('ok', `Hazard #${id} -> ${status}`); list.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  return (
    <>
      <PageHeader title="Environmental Hazards" sub="Possible fire, smoke, thermal or equipment hazard indicators backed by sensor evidence. Not a certified fire detection system; no autonomous water collection or fire suppression." />
      <Card className="mb-4" title="Create evidence-backed hazard indicator (simulated sensor test)">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="possible_fire">possible_fire</option><option value="smoke">smoke</option><option value="thermal_anomaly">thermal_anomaly</option><option value="temperature_spike">temperature_spike</option><option value="equipment_fault">equipment_fault</option>
          </select>
          <input placeholder="Node ID" value={nodeId} onChange={(e) => setNodeId(e.target.value)} />
          <label>Temp °C <input className="w-20" value={temp} onChange={(e) => setTemp(e.target.value)} /></label>
          <label>Smoke ppm <input className="w-20" value={smoke} onChange={(e) => setSmoke(e.target.value)} /></label>
          <Btn kind="primary" disabled={busy} onClick={create}><Flame size={12} /> Log Hazard Alert</Btn>
        </div>
      </Card>
      <Card title="Hazard events">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.data.items.length === 0 ? <Empty title="No hazard events" /> : (
          <div className="space-y-3 text-xs">
            {list.data.items.map((h: any) => (
              <div key={h.id} className="rounded border border-line p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><b>#{h.id} {h.hazard_type}</b> <Badge tone={h.review_status === 'pending' ? 'ambiguous' : 'known'}>{h.review_status}</Badge> {h.is_simulated && <DemoBadge />}</div>
                  <span className="font-mono text-mute">{h.created_at.slice(0, 19)}</span>
                </div>
                <div className="mt-1 font-mono text-mute">Node: {h.node_id || '—'} · Readings: {JSON.stringify(h.sensor_readings)}</div>
                <div className="mt-1 text-warn">{h.disclaimer} {h.uncertainty}</div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {['acknowledged', 'dispatched_human', 'resolved', 'false_alarm'].map((s) => <Btn key={s} onClick={() => review(h.id, s)}>{s}</Btn>)}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </>
  )
}
