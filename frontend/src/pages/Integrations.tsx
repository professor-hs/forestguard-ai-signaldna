/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { Badge, Btn, Card, ErrorBox, Kv, Loading, PageHeader, useAsync, useToast } from '../components/ui'
import { api } from '../services/api'

export default function Integrations() {
  const st = useAsync(() => api.get('/integrations/status'), [])
  const guide = useAsync(() => api.get('/integrations/sourcing-guide'), [])
  const toast = useToast()

  const [inatQ, setInatQ] = useState('Aves'); const [inatRes, setInatRes] = useState<any>(null)
  const [gbifQ, setGbifQ] = useState('Panthera tigris'); const [gbifRes, setGbifRes] = useState<any>(null)
  const [xcQ, setXcQ] = useState('gen:parus sp:major'); const [xcRes, setXcRes] = useState<any>(null)
  const [lat, setLat] = useState('11.41'); const [lon, setLon] = useState('76.70'); const [wRes, setWRes] = useState<any>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const run = async (k: string, fn: () => Promise<void>) => {
    setBusy(k); try { await fn() } catch (e: any) { toast('err', e.message) } finally { setBusy(null) }
  }

  return (
    <>
      <PageHeader title="API Integrations" sub="Live server-side connections to iNaturalist, GBIF, Xeno-canto and Open-Meteo with caching, timeouts, retries and source attribution. Results are never fabricated when an upstream is unavailable."
        right={<Btn kind="primary" onClick={st.reload}><RefreshCw size={12} /> Run live connection tests</Btn>} />

      <Card className="mb-4" title="Live connection status">
        {st.loading ? <Loading label="Testing external APIs" /> : st.error ? <ErrorBox error={st.error} retry={st.reload} /> : (
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4 text-xs">
            {Object.entries(st.data.services).map(([name, info]: any) => (
              <div key={name} className="rounded border border-line p-3">
                <div className="flex items-center justify-between">
                  <b className="uppercase">{name}</b>
                  <Badge tone={info.available ? 'known' : 'failed'}>{info.available ? 'online' : 'unavailable'}</Badge>
                </div>
                {info.latency_ms !== undefined && <div className="mt-1 font-mono text-mute">{info.latency_ms} ms · HTTP {info.status_code ?? '—'}</div>}
                {info.requires_key && <div className="mt-1 text-mute">API key: {info.key_configured ? 'configured' : 'not set'}</div>}
                {info.error && <div className="mt-1 break-words text-bad">{info.error}</div>}
                {info.attribution && <div className="mt-1 text-[10px] text-mute">{info.attribution}</div>}
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="iNaturalist Observations">
          <div className="flex gap-2 text-xs">
            <input className="flex-1" value={inatQ} onChange={(e) => setInatQ(e.target.value)} placeholder="Taxon name" />
            <Btn disabled={busy !== null} onClick={() => run('inat', async () => setInatRes(await api.get(`/integrations/inaturalist?taxon=${encodeURIComponent(inatQ)}&per_page=8`)))}>Query</Btn>
          </div>
          {inatRes && (!inatRes.available ? <div className="mt-2 text-xs text-bad">{inatRes.error}</div> : (
            <div className="mt-2 space-y-1 text-xs">
              <div className="text-[10px] text-mute">{inatRes.total} total · {inatRes.cached ? 'cached' : 'live'} · {inatRes.attribution}</div>
              {(inatRes.results || []).slice(0, 6).map((r: any) => <div key={r.id} className="flex justify-between rounded border border-line px-2 py-1"><span><i>{r.species}</i> ({r.common_name || '—'})</span><a className="text-emerald underline" target="_blank" href={r.url}>#{r.id}</a></div>)}
            </div>
          ))}
        </Card>

        <Card title="GBIF Taxonomy & Occurrences">
          <div className="flex gap-2 text-xs">
            <input className="flex-1" value={gbifQ} onChange={(e) => setGbifQ(e.target.value)} placeholder="Scientific name" />
            <Btn disabled={busy !== null} onClick={() => run('gbif', async () => setGbifRes(await api.get(`/integrations/gbif?name=${encodeURIComponent(gbifQ)}&occurrences_for=${encodeURIComponent(gbifQ)}&limit=5`)))}>Match & Occurrences</Btn>
          </div>
          {gbifRes && (
            <div className="mt-2 space-y-2 text-xs">
              {gbifRes.match?.available ? <Kv data={{ scientificName: gbifRes.match.data?.scientificName, kingdom: gbifRes.match.data?.kingdom, family: gbifRes.match.data?.family, status: gbifRes.match.data?.status, confidence: gbifRes.match.data?.confidence }} /> : <div className="text-bad">{gbifRes.match?.error}</div>}
              {gbifRes.occurrences?.available && <div className="text-mute">Occurrences found: {gbifRes.occurrences.data?.count}</div>}
            </div>
          )}
        </Card>

        <Card title="Xeno-canto Bird Recordings">
          <div className="flex gap-2 text-xs">
            <input className="flex-1" value={xcQ} onChange={(e) => setXcQ(e.target.value)} placeholder="e.g. gen:parus sp:major" />
            <Btn disabled={busy !== null} onClick={() => run('xc', async () => setXcRes(await api.get(`/integrations/xenocanto?query=${encodeURIComponent(xcQ)}`)))}>Search</Btn>
          </div>
          {xcRes && (!xcRes.available ? <div className="mt-2 text-xs text-warn">{xcRes.error}</div> : (
            <div className="mt-2 space-y-1 text-xs">
              {(xcRes.results || []).slice(0, 6).map((r: any) => <div key={r.id} className="rounded border border-line px-2 py-1"><i>{r.species}</i> · q={r.quality} · {r.country} · <span className="text-mute">{r.license}</span></div>)}
            </div>
          ))}
        </Card>

        <Card title="Open-Meteo Weather Context">
          <div className="flex gap-2 text-xs">
            <input className="w-24" value={lat} onChange={(e) => setLat(e.target.value)} placeholder="Lat" />
            <input className="w-24" value={lon} onChange={(e) => setLon(e.target.value)} placeholder="Lon" />
            <Btn disabled={busy !== null} onClick={() => run('w', async () => setWRes(await api.get(`/integrations/weather?lat=${lat}&lon=${lon}`)))}>Fetch Weather</Btn>
          </div>
          {wRes && (!wRes.available ? <div className="mt-2 text-xs text-bad">{wRes.error}</div> : <div className="mt-2"><Kv data={wRes.data} /><div className="mt-1 text-[10px] text-mute">{wRes.attribution}</div></div>)}
        </Card>
      </div>

      {guide.data && (
        <Card className="mt-4" title="Dataset Sourcing & Licensing Guide">
          <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3 text-xs">
            {guide.data.map((g: any) => <div key={g.source} className="rounded border border-line p-3"><b>{g.source}</b><div className="mt-1 text-mute">{g.use}</div><div className="mt-1 text-[11px]">{g.terms}</div>{g.url && <a className="mt-1 inline-block text-emerald underline" target="_blank" href={g.url}>Terms</a>}</div>)}
          </div>
        </Card>
      )}
    </>
  )
}
