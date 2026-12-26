export type Operator = { shop_name: string; username: string; expires_at: string }
export type Ticket = { shop_name: string; ticket_number: string; expires_at: string }
export type QR = { state: 'inactive' | 'active' | 'rotate'; url?: string; expires_at?: string }

export class AccessError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function api<T>(path: string, data?: object, method: "POST" | "PUT" | "PATCH" = "POST"): Promise<T> {
  const headers = new Headers()
  if (data) {
    const { csrf } = await api<{ csrf: string }>(path.split('/')[0] + '/csrf')
    headers.set('X-CSRF-Token', csrf)
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch('/api/v1/' + path, {
    headers, method: data ? method : 'GET', credentials: 'same-origin',
    body: data ? JSON.stringify(data) : undefined, cache: 'no-store',
    signal: AbortSignal.timeout(12000),
  })
  if (!response.ok) {
    const result = await response.json().catch(() => ({}))
    throw new AccessError(response.status, result.detail || 'Service unavailable')
  }
  return response.status === 204 ? undefined as T : response.json()
}
