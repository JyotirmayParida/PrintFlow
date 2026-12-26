import { useEffect, useState } from 'react'
import { Play, Pause } from 'lucide-react'

const policies = {
  FCFS: 'First Come First Served',
  SJF: 'Shortest Job First',
  PRIORITY: 'Priority Scheduling',
  AGING: 'Priority with Aging',
}
const priorities = ['LOW', 'NORMAL', 'HIGH', 'URGENT']
type Row = {
  display_name: string
  entered_at: string
  waited_ms: number
  position: number
  order_id: number
  current_rank: number
  impressions: number
  priority: string
  effective: string
  service_ms: number
  projected_wait_ms: number
}
export type Queue = {
  items: Row[]
  active: number | null
  policy: keyof typeof policies
  automatic: boolean
  skipped: number
  model: { aging_ms: number }
}
export type Change = (
  path: string,
  message: string,
  body?: object,
  method?: 'POST' | 'PATCH' | 'PUT',
) => void

function Wait({ row }: { row: Row }) {
  const [elapsed, set] = useState(row.waited_ms)
  useEffect(() => {
    const start = performance.now()
    const tick = () => set(previous => Math.max(previous, row.waited_ms + performance.now() - start))
    const id = window.setInterval(tick, 1000)
    document.addEventListener('visibilitychange', tick)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [row])
  return <span data-wait>{Math.floor(elapsed / 1000)}s</span>
}

export function PrintQueue({
  queue: q,
  busy,
  change,
  compact,
  settings,
}: {
  compact: boolean
  settings: boolean
  queue: Queue
  busy: boolean
  change: Change
}) {
  const total = q.items.reduce((sum,row)=>sum+row.service_ms,0)
  const aging = q.policy === 'AGING'
  return (
    <section aria-label="Print queue" className={compact ? 'stack' : 'stack panel'}>
      <div className="row">
        <b>{q.active ? 'Processing order #' + q.active : 'Available'}</b>
        <span>
          {q.items.length} waiting · {q.automatic ? 'Automatic' : 'Manual'}
        </span>
      </div>
      {compact && !settings ? (
        <p>{policies[q.policy]}</p>
      ) : (
        <>
          <label>
            Scheduling policy
            <select
              className="block mt-1 w-full rounded-xl border border-slate-300 bg-white p-3"
              value={q.policy}
              disabled={busy}
              onChange={(e) =>
                change('scheduler/settings', 'Policy updated', { policy: e.target.value }, 'PUT')
              }
            >
              {Object.entries(policies).map(([key, title]) => (
                <option key={key} value={key}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <p>
            {
              {
                FCFS: 'Process in arrival order for predictable service.',
                SJF: 'Handle shorter jobs first to reduce average waiting time.',
                PRIORITY: 'Serve urgent requests ahead of lower priority work.',
                AGING: 'Raise priority over time so older jobs get a turn.',
              }[q.policy]
            }
          </p>
        </>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          className="primary"
          disabled={busy || q.automatic || q.active !== null || !q.items.length}
          onClick={() => {
            if (confirm('Generate a PDF for the next eligible order?'))
              change('queue/print-next', 'Processing started')
          }}
        >
          <Play size={15} />
          Print Next
        </button>
        {q.automatic ? (
          <button
            disabled={busy}
            onClick={() => change('queue/pause', 'Queue paused. Active work can finish.')}
          >
            <Pause size={15} />
            Pause automatic
          </button>
        ) : (
          <button
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  'Automatically generate PDFs for all eligible orders, including new approvals?',
                )
              )
                change('queue/resume', 'Automatic dispatch enabled')
            }}
          >
            Resume automatic
          </button>
        )}
      </div>
      {q.skipped > 0 && (
        <p role="alert">{q.skipped} ineligible. Check input files or cancel affected orders.</p>
      )}
      {!compact &&
        (!q.items.length ? (
          <p>Queue empty</p>
        ) : (
          <>
            <h2>Waiting queue</h2>
            <div className="text-xs muted">
              Actual wait is elapsed queue time. <a href="/operator/analytics">Analytics</a> reports measured PDF rendering time.{' '}
              Projected order · Simulated service and wait exclude active work and future arrivals.
              {aging &&
                ' Current rank and effective priority shown. Aging interval ' +
                  q.model.aging_ms / 1000 +
                  ' s.'}
            </div>
            <div className="scroll" role="region" aria-label="Queued jobs" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    {[
                      'Position',
                      'Order',
                      'Impressions',
                      'Base priority',
                      'Effective',
                      'Actual wait',
                      'Sim. service',
                      'Projected wait',
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {q.items.map((r) => (
                    <tr key={r.order_id} data-order={r.order_id}>
                      <td>
                        {r.position} · rank {r.current_rank}
                      </td>
                      <td>
                        #{r.order_id} {r.display_name}
                      </td>
                      <td>{r.impressions}</td>
                      <td>
                        <select
                          aria-label={'Priority for order ' + r.order_id}
                          value={r.priority}
                          disabled={busy}
                          onChange={(e) =>
                            change(
                              'orders/' + r.order_id + '/priority',
                              'Priority updated',
                              { priority: e.target.value },
                              'PATCH',
                            )
                          }
                        >
                          {priorities.map((p) => (
                            <option key={p}>{p}</option>
                          ))}
                        </select>
                      </td>
                      <td>Effective {r.effective}</td>
                      <td><Wait key={r.entered_at} row={r} /></td>
                      <td>{r.service_ms / 1000}s</td>
                      <td>{r.projected_wait_ms / 1000}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>Projected timeline · simulated printer time</summary>
              <div className="scale" aria-hidden="true">
                <span>0 s</span><span>{total/1000} s</span>
              </div>
              <div className="timeline" aria-hidden="true">
                {q.items.map(r => <span key={r.order_id}
                  title={'#'+r.order_id+' · '+r.service_ms/1000+' s'}
                  style={{flex: r.service_ms+' 0 0px'}}>
                  {r.service_ms / total > 0.18 ? '#'+r.order_id : ''}
                </span>)}
              </div>
              <small>Widths follow simulated duration. Very short jobs may be narrower than one pixel.</small>
              <ol className="sequence" tabIndex={0} aria-label="Projected execution intervals">
                {q.items.map(r => <li key={r.order_id}>
                  <b>{r.position}. Order #{r.order_id}</b>
                  <span>{r.projected_wait_ms/1000}–{(r.projected_wait_ms+r.service_ms)/1000} s</span>
                  <span>{r.service_ms/1000} s service</span>
                </li>)}
              </ol>
            </details>
          </>
        ))}
    </section>
  )
}
