/* eslint-disable @typescript-eslint/no-explicit-any */
import { Card, ErrorBox, Kv, Loading, PageHeader, useAsync } from '../components/ui'
import { api } from '../services/api'

export default function SettingsPage() {
  const { data, error, loading, reload } = useAsync(() => api.get('/system/status'), [])
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox error={error} retry={reload} />
  return (
    <>
      <PageHeader title="Settings & System Status" sub="Runtime configuration, installed ML libraries, priority weights and environment-key presence (values are never exposed to the frontend)." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="System & database"><Kv data={{ app: data.app, database: data.database, image_backbone: data.image_backbone, ...data.counts }} /></Card>
        <Card title="API keys (backend environment)"><Kv data={data.keys_configured} /><p className="mt-2 text-xs text-mute">Configure keys in <code className="font-mono">forestguard-ai/.env</code> and restart uvicorn. Secrets are never placed in frontend code.</p></Card>
        <Card title="Discovery priority weights"><Kv data={data.priority_weights} /><p className="mt-2 text-xs text-mute">Override via <code className="font-mono">W_NOVELTY</code>, <code className="font-mono">W_RECURRENCE</code>, <code className="font-mono">W_RELIABILITY</code> in <code className="font-mono">.env</code>.</p></Card>
        <Card title="Installed ML / backend libraries"><Kv data={data.libraries} /></Card>
      </div>
    </>
  )
}
