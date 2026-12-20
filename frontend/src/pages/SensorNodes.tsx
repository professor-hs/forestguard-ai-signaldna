/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Power, Radio, RefreshCw, ShieldAlert } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function SensorNodes() {
  const toast = useToast()
  const nodes = useAsync(() => api.get('/nodes'), [])
  const events = useAsync(() => api.get('/nodes/events/list?limit=40'), [])
  const lim = useAsync(() => api.get('/nodes/limitations'), [])

  const [spacing, setSpacing] = useState(100)
  const [serviceSpacing, setServiceSpacing] = useState(300)
  const [rings, setRings] = useState(1)
  const [busy, setBusy] = useState(false)

  const seedGrid = async () => {
    setBusy(true)
    try {
      const r = await api.post('/nodes/hex-grid', { spacing_m: spacing, service_spacing_m: serviceSpacing, rings, is_simulated: true })
      toast('ok', `Created ${r.created_nodes.length} simulated planning node(s) and ${r.links_created} hex neighbour link(s).`)
      nodes.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  const triggerEvent = async (nodeId: string, triggerType: string, corroborate: boolean, offline = false) => {
    try {
      const r = await api.post(`/nodes/${nodeId}/events`, {
        trigger_type: triggerType,
        sensor_readings: triggerType === 'ultrasonic_proximity' ? { distance_cm: 180 } : triggerType === 'acoustic_level' ? { sound_db: 72 } : { pir: 1 },
        request_corroboration: corroborate,
        offline,
        is_simulated: true,
      })
      toast(r.event.camera_woken ? 'ok' : 'info', `${nodeId}: ${r.event.wake_policy_reason} (${r.corroborations.length} neighbour request(s))`)
      nodes.reload(); events.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  const toggleShutdown = async (n: any) => {
    try {
      await api.patch(`/nodes/${n.node_id}`, { manual_override: !n.manual_override, power_mode: !n.manual_override ? 'shutdown' : 'low_power' })
      toast('ok', `${n.node_id} ${!n.manual_override ? 'shutdown enabled' : 'returned to low-power mode'}`)
      nodes.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  const retryQueue = async () => {
    try {
      const r = await api.post('/nodes/events/retry-queued', {})
      toast('ok', `Offline queue retry: ${r.synced} synced, ${r.still_offline} still offline`)
      events.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  return (
    <>
      <PageHeader title="Sensor Nodes & Hex Network" sub="Configurable logical hexagonal sensor network (default 100 m camera / 300 m service planning assumptions), event-triggered capture policy, neighbour corroboration, and offline queue retry."
        right={<><Btn onClick={retryQueue}><RefreshCw size={12} /> Retry Offline Queue</Btn><Btn kind="primary" disabled={busy} onClick={seedGrid}><Radio size={12} /> Create Simulated Hex Grid</Btn></>} />

      <Card className="mb-4" title="Configurable Planning Grid (Simulation / Prototype Setup)">
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <label>Camera spacing (m) <input type="number" className="w-20" value={spacing} onChange={(e) => setSpacing(+e.target.value)} /></label>
          <label>Service/lighting spacing (m) <input type="number" className="w-20" value={serviceSpacing} onChange={(e) => setServiceSpacing(+e.target.value)} /></label>
          <label>Hex rings <select value={rings} onChange={(e) => setRings(+e.target.value)}><option value={1}>1 ring (7 nodes)</option><option value={2}>2 rings (19 nodes)</option></select></label>
          <span className="text-mute">{lim.data?.spacing_note}</span>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={`Registered Nodes (${nodes.data?.total ?? 0})`}>
          {nodes.loading ? <Loading /> : nodes.error ? <ErrorBox error={nodes.error} retry={nodes.reload} /> : nodes.data.items.length === 0 ? <Empty title="No sensor nodes registered" hint="Create a simulated hex grid above or register hardware nodes via POST /api/nodes." /> : (
            <div className="max-h-[460px] space-y-2 overflow-y-auto text-xs">
              {nodes.data.items.map((n: any) => (
                <div key={n.node_id} className="rounded border border-line p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <b className="font-mono text-lime">{n.node_id}</b> <Badge>{n.node_type}</Badge> <Badge tone={n.power_mode === 'shutdown' ? 'failed' : 'known'}>{n.power_mode}</Badge> {n.is_simulated && <DemoBadge />}
                    </div>
                    <div className="font-mono text-[11px] text-mute">bat {n.battery_pct}% · wakes {n.wake_count_hr}/{n.wake_rate_limit_per_hr}/hr · {n.neighbours.length} neighbours</div>
                  </div>
                  <div className="mt-1 text-[11px] text-mute">hw: {n.hardware_class} · sensors: {n.sensors.join(', ')} · coords: {n.lat ?? '—'}, {n.lon ?? '—'} (±{n.gps_accuracy_m ?? '?'}m node GPS)</div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Btn onClick={() => triggerEvent(n.node_id, 'pir_motion', true)}>Simulate PIR + Corroborate</Btn>
                    <Btn onClick={() => triggerEvent(n.node_id, 'acoustic_level', false)}>Simulate Acoustic</Btn>
                    <Btn onClick={() => triggerEvent(n.node_id, 'pir_motion', false, true)}>Queue Offline</Btn>
                    <Btn kind={n.manual_override ? 'primary' : 'danger'} onClick={() => toggleShutdown(n)}><Power size={11} /> {n.manual_override ? 'Resume' : 'Shutdown'}</Btn>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Recent Sensor Events & Neighbour Corroborations">
          {events.loading ? <Loading /> : events.error ? <ErrorBox error={events.error} /> : events.data.items.length === 0 ? <Empty title="No sensor events recorded" /> : (
            <div className="max-h-[460px] overflow-y-auto"><table className="w-full text-left text-xs">
              <thead className="text-mute"><tr><th className="p-1.5">Node</th><th>Trigger</th><th>Camera</th><th>Upload</th><th>Policy reason</th></tr></thead>
              <tbody>{events.data.items.map((e: any) => (
                <tr key={e.event_id} className="border-t border-line align-top">
                  <td className="p-1.5 font-mono">{e.node_id}{e.is_simulated && <div className="mt-0.5"><DemoBadge /></div>}</td>
                  <td className="p-1.5">{e.trigger_type}</td>
                  <td className="p-1.5"><Badge tone={e.camera_woken ? 'known' : 'noise'}>{e.camera_woken ? 'woken' : 'skipped'}</Badge></td>
                  <td className="p-1.5"><Badge tone={e.upload_status === 'synced' ? 'known' : 'ambiguous'}>{e.upload_status}</Badge></td>
                  <td className="p-1.5 text-mute">{e.wake_policy_reason}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
      </div>

      {lim.data && (
        <Card className="mt-4" title={<span className="flex items-center gap-1.5"><ShieldAlert size={13} className="text-warn" /> Sensor Capabilities & Explicit Limitations</span>}>
          <p className="mb-3 text-xs text-warn">{lim.data.corroboration_note}</p>
          <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3 text-xs">
            {lim.data.limitations.map((l: any) => (
              <div key={l.sensor} className="rounded border border-line p-2.5">
                <b>{l.sensor}</b>
                <div className="mt-1 text-emerald">{l.capability}</div>
                <div className="mt-1 text-mute">{l.limitation}</div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </>
  )
}
