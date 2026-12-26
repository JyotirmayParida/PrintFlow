import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, AccessError } from '../services/access'
import { errorMessage } from '../services/orders'

const messages: Record<string, string> = {
  'order.created': 'New order received',
  'order.approved': 'Order approved and queued',
  'order.queued': 'Added to queue',
  'order.processing': 'Processing started',
  'order.ready': 'Order ready',
  'order.failed': 'Processing failed',
  'order.cancelled': 'Order cancelled',
  'order.expired': 'Order expired',
  'priority.updated': 'Priority updated',
  'scheduler.updated': 'Scheduler updated',
  'queue.updated': '',
  'qr.updated': 'QR updated',
  'desk.updated': 'Desk settings updated',
  heartbeat: '',
}
type Packet = { v: 1; type: string; revision: number; utc: string; id: string }
let leaving = false
export function leave(role: string) {
  if (leaving) return
  leaving = true
  const root = document.getElementById('root')
  if (root) root.hidden = true
  location.replace(role === 'operator' ? '/operator/login' : '/join')
}
export const Revision = createContext(0)

export function useData<T>(path: string) {
  const revision = useContext(Revision)
  const [data, set] = useState<{ path: string; value: T }>()
  const [error, fail] = useState('')
  useEffect(() => {
    let current = true
    if (path && revision >= 0)
      api<T>(path)
        .then((value) => {
          if (current) {
            set({ path, value })
            fail('')
          }
        })
        .catch((e) => {
          if (current) fail(errorMessage(e))
        })
    return () => {
      current = false
    }
  }, [revision, path])
  return { data: data?.path === path ? data.value : undefined, error }
}

export function useLive(role: string, expires: string) {
  const [revision, bump] = useState(-1)
  const [shop, rename] = useState("")
  const refresh = useCallback(() => bump((i) => i + 1), [])
  const [status, set] = useState('Connecting')
  const [log, record] = useState<string[]>([])
  const [toast, show] = useState('')
  const notify = useCallback((s: string) => {
    if (!s) return
    record((list) => (list[0] === s ? list : [s, ...list.slice(0, 7)]))
    show(s)
  }, [])
  useEffect(() => {
    if (!toast) return
    const id = setTimeout(() => show(''), 3600)
    return () => clearTimeout(id)
  }, [toast])
  useEffect(() => {
    let stopped = false,
      connecting = false,
      attempts = 0,
      last = 0,
      lost = false
    let retry = 0,
      poll = 0,
      burst = 0
    let handshake = 0
    let socket: WebSocket | undefined
    function update() {
      if (!burst)
        burst = window.setTimeout(() => {
          burst = 0
          if (navigator.onLine) refresh()
        }, 110)
    }
    function end() {
      stopped = true
      socket?.close()
      leave(role)
    }
    const remaining = Date.parse(expires) - Date.now()
    const expiry = setTimeout(end, Math.max(0, remaining))
    const warning = setTimeout(
      () => notify('Session expires in under two minutes'),
      Math.max(0, remaining - 120000),
    )
    function fallback() {
      if (stopped) return
      if (!lost && navigator.onLine) refresh()
      if (!lost) notify('Live connection lost')
      lost = true
      set(navigator.onLine ? 'Polling' : 'Offline')
      if (!poll)
        poll = window.setInterval(() => {
          if (navigator.onLine) update()
        }, 5000)
      clearTimeout(retry)
      if (navigator.onLine)
        retry = window.setTimeout(
          connect,
          Math.min(30000, 800 * 2 ** Math.min(attempts++, 6) * (1 + Math.random())),
        )
    }
    async function connect() {
      if (stopped || connecting || socket) return
      if (!navigator.onLine) return fallback()
      connecting = true
      try {
        if (lost) rename((await api<{shop_name: string}>(role + '/me')).shop_name)
        const { csrf } = await api<{ csrf: string }>(role + '/csrf')
        if (stopped) return
        const ws = new WebSocket(
          (location.protocol === 'https:' ? 'wss://' : 'ws://') +
            location.host +
            '/api/v1/' +
            role +
            '/ws',
          ['pf.v1', 'csrf.' + csrf],
        )
        socket = ws
        handshake = window.setTimeout(() => ws.close(), 12000)
        last = Date.now()
        let high = 0
        const seen = new Set<string>()
        ws.onopen = () => {
          if (stopped) return ws.close()
          clearTimeout(handshake)
          set('Live')
          attempts = 0
          clearInterval(poll)
          poll = 0
          if (lost) notify('Live connection restored')
          lost = false
          refresh()
        }
        ws.onmessage = (e) => {
          if (stopped) return
          try {
            const p: Packet = JSON.parse(e.data)
            if (
              p.v !== 1 ||
              !Object.hasOwn(messages, p.type) ||
              !Number.isSafeInteger(p.revision) ||
              p.revision <= high ||
              !/^[a-f0-9]{32}$/.test(p.id) ||
              seen.has(p.id) ||
              !Number.isFinite(Date.parse(p.utc))
            )
              return
            high = p.revision
            last = Date.now()
            if (seen.size >= 128) seen.delete([...seen][0])
            seen.add(p.id)
            if (p.type !== 'heartbeat') {
              if (p.type === 'desk.updated')
                void api<{shop_name: string}>(role + '/me').then(u => rename(u.shop_name)).catch(() => ws.close())
              notify(role === 'customer' && p.type === 'order.created'
                ? 'Order submitted successfully' : messages[p.type])
              update()
            }
          } catch {
            ws.close()
          }
        }
        ws.onclose = (e) => {
          clearTimeout(handshake)
          socket = undefined
          if (!stopped) {
            if (e.code === 4401) end()
            else fallback()
          }
        }
      } catch (e) {
        if (stopped) return
        if (e instanceof AccessError && [401, 403].includes(e.status)) end()
        else fallback()
      } finally {
        connecting = false
      }
    }
    const offline = () => {
      socket?.close()
      fallback()
    }
    const visible = () => {
      if (!document.hidden && navigator.onLine) {
        update()
        void connect()
      }
    }
    const watchdog = setInterval(() => {
      if (socket && Date.now() - last > 25000) socket.close()
    }, 5000)
    window.addEventListener('online', connect)
    window.addEventListener('offline', offline)
    document.addEventListener('visibilitychange', visible)
    void connect()
    return () => {
      stopped = true
      socket?.close()
      clearTimeout(retry)
      clearTimeout(burst)
      clearInterval(poll)
      clearTimeout(handshake)
      clearTimeout(expiry)
      clearTimeout(warning)
      clearInterval(watchdog)
      window.removeEventListener('online', connect)
      window.removeEventListener('offline', offline)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [role, expires, refresh, notify])
  return { status, shop, log, revision, toast, refresh, notify }
}
