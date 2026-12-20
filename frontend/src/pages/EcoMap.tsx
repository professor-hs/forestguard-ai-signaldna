/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from 'react'
import { Card, ErrorBox, Loading, PageHeader, catColors, useAsync } from '../components/ui'
import GeoMini from '../maps/GeoMini'
import { api } from '../services/api'

export default function EcoMap() {
  const [maskCoords, setMaskCoords] = useState(false)
  const { data, error, loading, reload } = useAsync(() => api.get(`/dashboard?mask_coords=${maskCoords}`), [maskCoords])
  const [cat, setCat] = useState('')
  const [hideDemo, setHideDemo] = useState(false)
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox error={error} retry={reload} />
  const pts = (data.geo || []).filter((p: any) => (!cat || p.category === cat) && (!hideDemo || !p.is_demo))
  return (
    <>
      <PageHeader title="Ecological Map" sub="Real coordinates from uploaded or public biodiversity observations on OpenStreetMap. Coordinates are never fabricated and can be masked to protect sensitive wildlife locations." />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <select value={cat} onChange={(e) => setCat(e.target.value)}>
              <option value="">All categories</option>
              {Object.keys(catColors).map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={hideDemo} onChange={(e) => setHideDemo(e.target.checked)} /> Hide DEMO DATA</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={maskCoords} onChange={(e) => setMaskCoords(e.target.checked)} /> Mask sensitive coords (~11 km grid)</label>
            <span className="text-mute">{pts.length} plotted observation(s)</span>
          </div>
          <div className="flex flex-wrap gap-3">{Object.entries(catColors).map(([k, col]) => <span key={k} className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: col }} />{k}</span>)}</div>
        </div>
      </Card>
      <Card><GeoMini points={pts} height={540} /></Card>
    </>
  )
}
