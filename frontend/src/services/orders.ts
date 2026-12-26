import { api, AccessError } from './access'

export type Draft = { draft_id: string; display_name: string; source_page_count: number; file_size_bytes: number; expires_at: string }
export type Library = { items: Draft[]; max_pages: number; max_bytes: number; max_copies: number; max_drafts: number }
type Price = { print_mode: 'mono' | 'colour'; copies: number; selected_pages: number[]; selected_page_count: number; source_page_count: number; impressions: number; unit_price_paise: number; total_amount_paise: number; currency: 'INR' }
export type Quote = Price & { draft_id: string; quote_id: string; expires_at: string }
export type Printer = { name: string; busy: boolean; order_id: number | null }
type PrintInfo = { retry: boolean; retries_left: number; failure?: string; available: boolean; pages?: number; size?: number; expires_at?: string }
export type Order = Price & { expires_at:string;priority:string;history:{action:string;at:string}[]; queue?: { position:number; ahead:number; projected_wait_ms:number; active:boolean }; printer?: PrintInfo; order_id: number; display_name: string; ticket_number: string; created_at: string; status: string }
export type Orders = { items: Order[]; total: number; pending: number; queued: number }

export const money = (n: number) => '₹' + String(n).padStart(3, '0').slice(0,-2) + '.' + String(n).padStart(2, '0').slice(-2)
export const mode = (m: string) => m === 'mono' ? 'Black and white' : 'Colour'
export const errorMessage = (e: unknown) => e instanceof AccessError ? e.message :
  'Connection interrupted. Refresh to check whether the request completed.'

export async function draftRequest(file?: File, id?: string) {
  const { csrf } = await api<{csrf: string}>('customer/csrf')
  const headers = new Headers({ 'X-CSRF-Token': csrf })
  if (file) {
    headers.set('Content-Type', file.type || 'application/octet-stream')
    headers.set('X-PDF-Name', encodeURIComponent(file.name))
  }
  const r = await fetch('/api/v1/customer/drafts' + (id ? '/' + id : ''), {
    method: file ? 'POST' : 'DELETE', headers, body: file, signal: AbortSignal.timeout(60000),
  })
  if (!r.ok) throw new AccessError(r.status, (await r.json()).detail)
  if (file) return await r.json() as Draft
}
