import { useEffect, useState } from 'react'
import { getHealth } from '../services/health'
import type { Health } from '../types/health'

type State =
  | { phase: 'checking' }
  | { phase: 'connected'; data: Health; time: Date }
  | { phase: 'unavailable'; message: string; time: Date }

const timeout = Number(import.meta.env.VITE_HEALTH_TIMEOUT_MS ?? 5000)

export function useHealth() {
  const [state, setState] = useState<State>({ phase: 'checking' })
  const [success, record] = useState<Date>()
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const timer = setTimeout(() => controller.abort(),
      Number.isInteger(timeout) && timeout > 0 && timeout <= 60000 ? timeout : 5000)

    getHealth(controller.signal).then(data => {
      if (active) {
        const time = new Date()
        record(time)
        setState({ phase: 'connected', data, time })
      }
    }).catch(() => {
      if (!active) return
      const message = controller.signal.aborted
        ? 'The request timed out. Check the backend and try again.'
        : 'Could not verify service health. Check that the backend is running on port 8765.'
      setState({ phase: 'unavailable', message, time: new Date() })
    }).finally(() => clearTimeout(timer))

    return () => {
      active = false
      clearTimeout(timer)
      controller.abort()
    }
  }, [attempt])

  return { state, success, refresh: () => {
    setState({ phase: 'checking' })
    setAttempt(value => value + 1)
  } }
}
