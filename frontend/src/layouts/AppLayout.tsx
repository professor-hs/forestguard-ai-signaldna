import { NavLink, Outlet } from 'react-router-dom'
import { useState } from 'react'
import { Activity, Radio, Leaf, Fingerprint, HelpCircle, Network, AudioWaveform, Image as Img, Database, Cpu, BarChart3, RefreshCw, Map as MapIcon, Sparkles, Plug, FileText, Settings, LayoutDashboard, Menu, Server, HeartPulse, Flame, Plane, Ghost } from 'lucide-react'
import { useAsync } from '../components/ui'
import { api } from '../services/api'

const nav = [
  ['/', 'Command Centre', LayoutDashboard], ['/ghost-population', 'The Ghost Population', Ghost], ['/observations', 'Live Observations', Radio], ['/nodes', 'Sensor Nodes & Hex', Server],
  ['/map', 'Ecological Map', MapIcon], ['/species', 'Species Intelligence', Leaf], ['/signal-dna', 'Signal DNA', Fingerprint],
  ['/unknown', 'Unknown Discoveries', HelpCircle], ['/clusters', 'Discovery Clusters', Network],
  ['/audio-lab', 'Audio Laboratory', AudioWaveform], ['/image-lab', 'Image Laboratory', Img], ['/datasets', 'Dataset Studio', Database],
  ['/training', 'Model Training', Cpu], ['/evaluation', 'Model Evaluation', BarChart3], ['/incremental', 'Incremental Learning', RefreshCw],
  ['/adaption', 'Adaption AI', Sparkles], ['/welfare', 'Welfare Review Alerts', HeartPulse], ['/hazards', 'Environmental Hazards', Flame],
  ['/drones', 'Drone Requests', Plane], ['/integrations', 'API Integrations', Plug],
  ['/reports', 'Reports & Audit Log', FileText], ['/settings', 'Settings', Settings],
] as const

export default function AppLayout() {
  const [open, setOpen] = useState(false)
  const { data } = useAsync(() => api.get('/health'), [])
  return (
    <div className="flex h-full">
      <aside className={`fixed inset-y-0 left-0 z-50 w-60 shrink-0 overflow-y-auto border-r border-line bg-panel transition-transform lg:static lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="border-b border-line p-4">
          <div className="flex items-center gap-2"><Activity className="text-emerald" size={18} /><span className="font-semibold tracking-tight">ForestGuard AI</span></div>
          <div className="mt-0.5 font-mono text-[11px] text-lime">SIGNAL//DNA</div>
          <div className="mt-2 text-[10px] leading-tight text-mute">Discover the unknown. Decode the signal. Protect biodiversity.</div>
        </div>
        <nav className="p-2">
          {nav.map(([to, label, Icon]) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)}
              className={({ isActive }) => `flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] ${isActive ? 'bg-emerald/10 text-emerald' : 'text-ink/80 hover:bg-panel2'}`}>
              <Icon size={15} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="p-4 text-[10px] text-mute">OOTY HACKS 2026 · Mission 02<br />Clusters are unconfirmed candidates, not verified species.</div>
      </aside>
      {open && <div className="fixed inset-0 z-40 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-line px-4 py-2.5 lg:px-6">
          <button className="lg:hidden" onClick={() => setOpen(true)}><Menu size={18} /></button>
          <div className="text-xs text-mute">Backend: <span className={data ? 'text-emerald' : 'text-bad'}>{data ? 'online' : 'checking...'}</span></div>
        </header>
        <main className="flex-1 overflow-y-auto p-4 lg:p-6"><Outlet /></main>
      </div>
    </div>
  )
}
