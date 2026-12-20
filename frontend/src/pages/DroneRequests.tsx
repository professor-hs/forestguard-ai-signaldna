/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Plane } from 'lucide-react'
import { Badge, Btn, Card, DemoBadge, Empty, ErrorBox, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function DroneRequests() {
  const toast = useToast()
  const list = useAsync(() => api.get('/drone-requests'), [])
  const [purpose, setPurpose] = useState('')
  const [nodeId, setNodeId] = useState('')
  const [operator, setOperator] = useState('Licensed Operator A')
  const [perm, setPerm] = useState('FOREST-UAV-2026-01')
  const [approver, setApprover] = useState('Range Forest Officer')
  const [busy, setBusy] = useState(false)

  const propose = async () => {
    if (!purpose.trim()) return toast('err', 'Enter inspection purpose')
    setBusy(true)
    try {
      await api.post('/drone-requests', { purpose, node_id: nodeId || undefined, operator_name: operator, permission_ref: perm, is_simulated: true })
      setPurpose(''); toast('ok', 'Simulated drone request proposed (awaiting human authorisation)'); list.reload()
    } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }

  const transition = async (id: number, body: any) => {
    try {
      const r = await api.patch(`/drone-requests/${id}`, body)
      toast('ok', `Drone request #${id} -> ${r.status}`); list.reload()
    } catch (e: any) { toast('err', e.message) }
  }

  return (
    <>
      <PageHeader title="Drone Requests (Approval-Only)" sub="Human-in-the-loop drone task workflow. Drones are NEVER launched automatically, must never pursue or approach wildlife, and require authorised operators, permissions, geofencing, weather checks, and explicit human approval." />
      <Card className="mb-4" title="Propose drone inspection request (SIMULATED workflow)">
        <div className="grid gap-2 md:grid-cols-4 text-xs">
          <input className="md:col-span-2" placeholder="Inspection purpose (e.g. high-altitude smoke verification)" value={purpose} onChange={(e) => setPurpose(e.target.value)} />
          <input placeholder="Target Node ID" value={nodeId} onChange={(e) => setNodeId(e.target.value)} />
          <Btn kind="primary" disabled={busy} onClick={propose}><Plane size={12} /> Propose Request</Btn>
          <input placeholder="Authorised operator" value={operator} onChange={(e) => setOperator(e.target.value)} />
          <input placeholder="Permission reference" value={perm} onChange={(e) => setPerm(e.target.value)} />
          <input placeholder="Human approver name" value={approver} onChange={(e) => setApprover(e.target.value)} />
        </div>
      </Card>
      <Card title="Drone request queue">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.data.items.length === 0 ? <Empty title="No drone requests" /> : (
          <div className="space-y-3 text-xs">
            {list.data.items.map((d: any) => (
              <div key={d.id} className="rounded border border-line p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><b>#{d.id} {d.purpose}</b> <Badge tone={d.status === 'approved' || d.status === 'completed' ? 'known' : d.status === 'rejected' ? 'failed' : 'ambiguous'}>{d.status}</Badge> {d.is_simulated && <DemoBadge />}</div>
                  <span className="font-mono text-mute">{d.created_at.slice(0, 19)}</span>
                </div>
                <div className="mt-1 text-mute">Node: {d.node_id || '—'} · Operator: {d.operator_name || '—'} · Permission: {d.permission_ref || '—'} · Geofence: {String(d.geofence_ok)} · Weather: {String(d.weather_ok)} · Approved by: {d.human_approved_by || 'pending'}</div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {d.status === 'proposed' && <Btn onClick={() => transition(d.id, { status: 'awaiting_authorisation' })}>Submit for Authorisation</Btn>}
                  {d.status === 'awaiting_authorisation' && <Btn kind="primary" onClick={() => transition(d.id, { status: 'approved', human_approved_by: approver, operator_name: operator, permission_ref: perm, geofence_ok: true, weather_ok: true })}>Verify Checks & Human Approve</Btn>}
                  {d.status === 'approved' && <Btn kind="primary" onClick={() => transition(d.id, { status: 'in_progress' })}>Start Simulated Task</Btn>}
                  {d.status === 'in_progress' && <Btn kind="primary" onClick={() => transition(d.id, { status: 'completed' })}>Mark Completed</Btn>}
                  {['proposed', 'awaiting_authorisation', 'approved'].includes(d.status) && <Btn kind="danger" onClick={() => transition(d.id, { status: 'rejected', rejection_reason: 'Rejected by officer' })}>Reject</Btn>}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </>
  )
}
