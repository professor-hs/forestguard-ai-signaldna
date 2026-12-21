import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import { ToastProvider } from './components/ui'
import Overview from './pages/Overview'
import Observations from './pages/Observations'
import Species from './pages/Species'
import SignalDNA from './pages/SignalDNA'
import Clusters from './pages/Clusters'
import Dossier from './pages/Dossier'
import Lab from './pages/Lab'
import DatasetStudio from './pages/DatasetStudio'
import Training from './pages/Training'
import Evaluation from './pages/Evaluation'
import Incremental from './pages/Incremental'
import EcoMap from './pages/EcoMap'
import AdaptionPage from './pages/AdaptionPage'
import Integrations from './pages/Integrations'
import Reports from './pages/Reports'
import SettingsPage from './pages/SettingsPage'
import SensorNodes from './pages/SensorNodes'
import WelfareAlerts from './pages/WelfareAlerts'
import Hazards from './pages/Hazards'
import DroneRequests from './pages/DroneRequests'
import GhostPopulation from './pages/GhostPopulation'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<Overview />} />
            <Route path="ghost-population" element={<GhostPopulation />} />
            <Route path="observations" element={<Observations />} />
            <Route path="species" element={<Species />} />
            <Route path="signal-dna" element={<SignalDNA />} />
            <Route path="unknown" element={<Clusters mode="unknown" />} />
            <Route path="clusters" element={<Clusters mode="explorer" />} />
            <Route path="discoveries/:id" element={<Dossier />} />
            <Route path="audio-lab" element={<Lab kind="audio" />} />
            <Route path="image-lab" element={<Lab kind="image" />} />
            <Route path="datasets" element={<DatasetStudio />} />
            <Route path="training" element={<Training />} />
            <Route path="evaluation" element={<Evaluation />} />
            <Route path="incremental" element={<Incremental />} />
            <Route path="map" element={<EcoMap />} />
            <Route path="nodes" element={<SensorNodes />} />
            <Route path="welfare" element={<WelfareAlerts />} />
            <Route path="hazards" element={<Hazards />} />
            <Route path="drones" element={<DroneRequests />} />
            <Route path="adaption" element={<AdaptionPage />} />
            <Route path="integrations" element={<Integrations />} />
            <Route path="reports" element={<Reports />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  )
}
