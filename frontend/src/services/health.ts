import type { Health } from '../types/health'

function isHealth(value: unknown): value is Health {
  if (!value || typeof value !== 'object') return false
  const data = value as Record<string, unknown>
  return data.status === 'healthy' && data.application === 'PrintFlow'
    && typeof data.version === 'string' && /^\d+\.\d+\.\d+$/.test(data.version)
    && (data.environment === 'development' || data.environment === 'test'
        || data.environment === 'production')
}

export async function getHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch('/api/v1/health', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('Service unavailable')
  const data: unknown = await response.json()
  if (!isHealth(data)) throw new Error('Invalid service response')
  return data
}
