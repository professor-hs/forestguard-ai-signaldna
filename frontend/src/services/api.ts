/* eslint-disable @typescript-eslint/no-explicit-any */
export class ApiError extends Error {
  status: number
  detail: any
  constructor(status: number, message: string, detail?: any) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function handle(r: Response) {
  if (r.ok) {
    const ct = r.headers.get('content-type') || ''
    return ct.includes('json') ? r.json() : r
  }
  let detail: any = null
  try { detail = await r.json() } catch { /* not json */ }
  const d = detail?.detail
  const msg = typeof d === 'string' ? d : d?.error || (Array.isArray(d) ? d.map((x: any) => x.msg).join('; ') : r.statusText)
  throw new ApiError(r.status, msg, d)
}

export const api = {
  get: (p: string) => fetch('/api' + p).then(handle),
  post: (p: string, body?: any) =>
    fetch('/api' + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) }).then(handle),
  patch: (p: string, body: any) =>
    fetch('/api' + p, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(handle),
  del: (p: string) => fetch('/api' + p, { method: 'DELETE' }).then(handle),
  form: (p: string, fd: FormData) => fetch('/api' + p, { method: 'POST', body: fd }).then(handle),
}

export async function pollJob(id: number, onTick?: (j: any) => void, intervalMs = 1200): Promise<any> {
  for (;;) {
    const j = await api.get('/training/jobs/' + id)
    onTick?.(j)
    if (j.status === 'completed' || j.status === 'failed') return j
    await new Promise((r) => setTimeout(r, intervalMs))
  }
}

export const fmt = (v: any, d = 2) => (v === null || v === undefined ? 'n/a' : typeof v === 'number' ? v.toFixed(d) : String(v))
export const pct = (v: any) => (v === null || v === undefined ? 'n/a' : (v * 100).toFixed(0) + '%')
