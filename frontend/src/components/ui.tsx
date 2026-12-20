/* eslint-disable @typescript-eslint/no-explicit-any */
import { createContext, useContext, useEffect, useState, useCallback } from 'react'
import type { ReactNode } from 'react'
import { Loader2, AlertTriangle, Inbox, X } from 'lucide-react'

export function Card({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-panel p-4 fade ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-mute">{title}</h3>
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: 'lime' | 'warn' }) {
  return (
    <div className="rounded-lg border border-line bg-panel p-4 fade">
      <div className="text-[11px] uppercase tracking-[0.12em] text-mute">{label}</div>
      <div className={`mt-1 font-mono text-2xl ${tone === 'lime' ? 'text-lime' : tone === 'warn' ? 'text-warn' : ''}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-mute">{hint}</div>}
    </div>
  )
}

export function Btn({ children, onClick, disabled, kind = 'ghost', type = 'button', title }: any) {
  const base = 'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed'
  const k = kind === 'primary' ? 'bg-emerald text-bg hover:bg-lime' : kind === 'danger' ? 'border border-bad/60 text-bad hover:bg-bad/10' : 'border border-line text-ink hover:border-emerald hover:text-emerald'
  return <button type={type} title={title} disabled={disabled} onClick={onClick} className={`${base} ${k}`}>{children}</button>
}

const tones: Record<string, string> = {
  known: 'border-emerald/50 text-emerald', unfamiliar: 'border-lime/60 text-lime', ambiguous: 'border-warn/60 text-warn',
  noise: 'border-line text-mute', unclassified: 'border-line text-mute', completed: 'border-emerald/50 text-emerald',
  failed: 'border-bad/60 text-bad', running: 'border-warn/60 text-warn', queued: 'border-line text-mute',
}
export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  return <span className={`inline-block rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide ${tones[tone || String(children)] || 'border-line text-mute'}`}>{children}</span>
}
export const DemoBadge = () => <span className="rounded bg-warn/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-warn">DEMO DATA</span>

export const Loading = ({ label = 'Loading' }: { label?: string }) => (
  <div className="flex items-center gap-2 p-6 text-mute"><Loader2 className="animate-spin" size={16} /> {label}...</div>
)
export const ErrorBox = ({ error, retry }: { error: any; retry?: () => void }) => (
  <div className="flex items-start gap-3 rounded-lg border border-bad/50 bg-bad/10 p-4 text-sm">
    <AlertTriangle size={18} className="mt-0.5 shrink-0 text-bad" />
    <div className="flex-1"><div className="font-semibold text-bad">Request failed</div><div className="break-words text-ink/80">{error?.message || String(error)}</div></div>
    {retry && <Btn onClick={retry}>Retry</Btn>}
  </div>
)
export const Empty = ({ title, hint }: { title: string; hint?: string }) => (
  <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-line p-8 text-center text-mute"><Inbox size={22} /><div className="text-ink">{title}</div>{hint && <div className="max-w-md text-xs">{hint}</div>}</div>
)

export function PageHeader({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-xl font-semibold tracking-tight">{title}</h1>{sub && <p className="mt-1 max-w-3xl text-sm text-mute">{sub}</p>}</div>
      <div className="flex flex-wrap gap-2">{right}</div>
    </div>
  )
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="mt-3 flex items-center justify-between text-xs text-mute">
      <span>{total} records</span>
      <div className="flex items-center gap-2"><Btn disabled={page <= 1} onClick={() => onPage(page - 1)}>Prev</Btn><span className="font-mono">{page}/{pages}</span><Btn disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Btn></div>
    </div>
  )
}

export function useAsync<T = any>(fn: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(() => { setLoading(true); setError(null); fn().then(setData).catch(setError).finally(() => setLoading(false)) }, deps)
  useEffect(() => { load() }, [load])
  return { data, error, loading, reload: load }
}

// ---- toasts
type Toast = { id: number; kind: 'ok' | 'err' | 'info'; text: string }
const ToastCtx = createContext<(kind: Toast['kind'], text: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((kind: Toast['kind'], text: string) => {
    const id = Date.now() + Math.random()
    setItems((s) => [...s, { id, kind, text }])
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 6000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[2000] flex w-80 flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className={`fade flex items-start gap-2 rounded-md border bg-panel2 p-3 text-xs shadow-lg ${t.kind === 'err' ? 'border-bad/60' : t.kind === 'ok' ? 'border-emerald/60' : 'border-line'}`}>
            <div className="flex-1 break-words">{t.text}</div>
            <button onClick={() => setItems((s) => s.filter((x) => x.id !== t.id))}><X size={12} /></button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export function Kv({ data }: { data: Record<string, any> }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
      {Object.entries(data).map(([k, v]) => (
        <div key={k} className="contents"><dt className="text-mute">{k}</dt><dd className="break-all font-mono">{typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v ?? 'n/a')}</dd></div>
      ))}
    </dl>
  )
}

export const catColors: Record<string, string> = { known: '#34c38f', unfamiliar: '#a5d86a', ambiguous: '#e0b04a', noise: '#6b7f75', unclassified: '#4b5d54' }
export const chartTip = { contentStyle: { background: '#1a2621', border: '1px solid #263630', borderRadius: 6, fontSize: 12 }, labelStyle: { color: '#e9efe6' } }
