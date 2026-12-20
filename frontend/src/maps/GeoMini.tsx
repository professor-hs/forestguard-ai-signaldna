/* eslint-disable @typescript-eslint/no-explicit-any */
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { useEffect } from 'react'
import L from 'leaflet'
import { catColors } from '../components/ui'

function Fit({ points }: { points: any[] }) {
  const map = useMap()
  useEffect(() => {
    if (points.length) map.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lon] as [number, number])).pad(0.3), { maxZoom: 12 })
  }, [points, map])
  return null
}

/** Only plots real coordinates returned by the backend; never invents locations. */
export default function GeoMini({ points, height = 400 }: { points: any[]; height?: number }) {
  if (!points.length) return <div className="p-6 text-xs text-mute">No observations with coordinates. Coordinates are only shown when supplied by uploads or public data.</div>
  return (
    <MapContainer center={[points[0].lat, points[0].lon]} zoom={8} style={{ height }} scrollWheelZoom>
      <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Fit points={points} />
      {points.map((p) => (
        <CircleMarker key={p.id} center={[p.lat, p.lon]} radius={6} pathOptions={{ color: catColors[p.category] || '#4b5d54', fillOpacity: 0.7 }}>
          <Popup><b>#{p.id}</b> {p.label || 'unlabelled'}<br />category: {p.category || 'n/a'}{p.is_demo ? <><br /><b>DEMO DATA</b></> : null}</Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
