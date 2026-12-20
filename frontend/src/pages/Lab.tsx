/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Area, AreaChart, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { Btn, Card, PageHeader, useToast } from '../components/ui'
import ObsDetail from '../components/ObsDetail'
import { api } from '../services/api'

/** Audio / Image laboratory: upload one observation, get real feature extraction + open-set analysis. */
export default function Lab({ kind }: { kind: 'audio' | 'image' }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null); const [other, setOther] = useState<File | null>(null)
  const [f, setF] = useState<any>({ label: '', lat: '', lon: '', observed_at: '', habitat: '', license: '', source: 'user-upload' })
  const [weather, setWeather] = useState(false)
  const [busy, setBusy] = useState(false); const [res, setRes] = useState<any>(null)
  const submit = async () => {
    if (!file && !other) return toast('err', 'Choose a file')
    const fd = new FormData()
    if (kind === 'audio') { file && fd.append('audio', file); other && fd.append('image', other) } else { file && fd.append('image', file); other && fd.append('audio', other) }
    Object.entries(f).forEach(([k, v]: any) => v && fd.append(k, v)); if (weather) fd.append('fetch_weather', 'true')
    setBusy(true)
    try { const r = await api.form('/observations/upload', fd); setRes(r); toast('ok', `Analysed as ${r.observation.category}`) } catch (e: any) { toast('err', e.message) } finally { setBusy(false) }
  }
  const o = res?.observation
  return (
    <>
      <PageHeader title={kind === 'audio' ? 'Audio Laboratory' : 'Image Laboratory'}
        sub={kind === 'audio' ? 'WAV/MP3/FLAC → mono 16 kHz → MFCC / log-Mel fingerprint → noise and overlap analysis → open-set decision. Originals are preserved.' : 'JPG/PNG → validation, blur/obstruction scoring → embedding → open-set decision.'} />
      <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
        <Card title="Upload observation">
          <div className="space-y-2 text-xs">
            <label className="block">{kind === 'audio' ? 'Audio file' : 'Image file'}<input type="file" className="mt-1 w-full" accept={kind === 'audio' ? '.wav,.mp3,.flac' : '.jpg,.jpeg,.png'} onChange={(e) => setFile(e.target.files?.[0] || null)} /></label>
            <label className="block">Optional second modality ({kind === 'audio' ? 'image' : 'audio'})<input type="file" className="mt-1 w-full" accept={kind === 'audio' ? '.jpg,.jpeg,.png' : '.wav,.mp3,.flac'} onChange={(e) => setOther(e.target.files?.[0] || null)} /></label>
            <input className="w-full" placeholder="Verified species label (optional; builds the reference library)" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} />
            <div className="grid grid-cols-2 gap-2"><input placeholder="Latitude" value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} /><input placeholder="Longitude" value={f.lon} onChange={(e) => setF({ ...f, lon: e.target.value })} /></div>
            <input className="w-full" type="date" value={f.observed_at} onChange={(e) => setF({ ...f, observed_at: e.target.value })} />
            <input className="w-full" placeholder="Habitat" value={f.habitat} onChange={(e) => setF({ ...f, habitat: e.target.value })} />
            <input className="w-full" placeholder="Licence (e.g. CC-BY-4.0)" value={f.license} onChange={(e) => setF({ ...f, license: e.target.value })} />
            <input className="w-full" placeholder="Source" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} />
            <label className="flex items-center gap-2"><input type="checkbox" checked={weather} onChange={(e) => setWeather(e.target.checked)} /> Attach Open-Meteo weather (needs lat/lon + date)</label>
            <Btn kind="primary" disabled={busy} onClick={submit}>{busy ? 'Analysing...' : 'Analyse'}</Btn>
            <p className="text-mute">Leave coordinates empty if unknown - locations are never invented.</p>
          </div>
        </Card>
        <Card title="Result">{!o ? <div className="text-xs text-mute">No analysis yet.</div> : <>
          {o.analysis?.waveform_env && <div className="mb-3"><ResponsiveContainer height={80}><AreaChart data={o.analysis.waveform_env.map((v: number, i: number) => ({ i, v }))}><XAxis hide dataKey="i" /><YAxis hide /><Area dataKey="v" stroke="#34c38f" fill="#34c38f33" /></AreaChart></ResponsiveContainer><div className="text-[10px] text-mute">waveform envelope</div></div>}
          {res.weather_status && !res.weather_status.available && <div className="mb-2 text-xs text-warn">Weather unavailable: {res.weather_status.error}</div>}
          <ObsDetail o={o} /></>}</Card>
      </div>
    </>
  )
}
