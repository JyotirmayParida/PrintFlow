import { useState } from 'react'
import { Clock3, ListOrdered, CircleCheck, LoaderCircle, Printer, QrCode } from 'lucide-react'
import { api } from '../services/access'
import { money, errorMessage } from '../services/orders'
import { useData, type useLive } from '../hooks/live'
import { OrderPanel } from '../components/Orders'
import { PrintQueue, type Change, type Queue } from '../components/PrintQueue'
import { ConnectionCard } from '../components/ConnectionCard'
import { Preferences } from '../components/Preferences'

type Report = {
  counts: Record<string, number>
  today: number
  submitted_today: number
  days: Record<string, { orders: number; value: number }>
  status: Record<string, number>
  modes: Record<string, number>
  completed: number
  impressions: number
  wait: number | null
  render: number | null
  activity: { id: number; action: string; at: string }[]
}

type Live = ReturnType<typeof useLive>

function Bars({
  title,
  values,
  currency = false,
}: {
  title: string
  values: Record<string, number>
  currency?: boolean
}) {
  const max = Math.max(0, ...Object.values(values))

  return (
    <section className="panel stack">
      <h2>{title}</h2>
      {!Object.keys(values).length ? (
        <p>No data for these dates.</p>
      ) : (
        <div className="bars" tabIndex={0} role="group" aria-label={title}>
          <small>
            {max
              ? 'Scale · 0 to ' + (currency ? money(max) : max)
              : 'No activity in this period'}
          </small>
          {Object.entries(values).map(([label, n]) => (
            <div key={label}>
              <small>{label}</small>
              <span className="bar" aria-hidden="true">
                <i style={{ width: (max ? (n / max) * 100 : 0) + '%' }} />
              </span>
              <b>{currency ? money(n) : n}</b>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

// Export the current analytics report as a CSV file.
function downloadReportCsv(report: Report, range: string) {
  const params = new URLSearchParams(range.replace(/^\?/, ''))
  const start = params.get('start') || 'Last 7 days'
  const end = params.get('end') || new Date().toLocaleDateString('sv-SE')

  const rows: (string | number)[][] = [
    ['PrintFlow Analytics Report'],
    ['From', start],
    ['Through', end],
    [],
    ['Daily Report'],
    ['Date', 'Submitted Orders', 'Completed Order Value (INR)'],

    ...Object.entries(report.days)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, day]) => [date, day.orders, day.value]),

    [],
    ['Summary'],
    ['Metric', 'Value'],
    ['Completed Orders', report.completed],
    ['Impressions', report.impressions],
    ['Cancelled Orders', report.status.CANCELLED || 0],
    ['Failed Orders', report.status.FAILED || 0],
    ['Mean Queue Wait (seconds)', report.wait ?? 'N/A'],
    ['Mean PDF Duration (seconds)', report.render ?? 'N/A'],

    [],
    ['Status Distribution'],
    ['Status', 'Count'],
    ...Object.entries(report.status),

    [],
    ['Print Mode Distribution'],
    ['Print Mode', 'Count'],
    ...Object.entries(report.modes),
  ]

  // Escape CSV values and protect against spreadsheet formula injection.
  const escapeCell = (value: string | number) => {
    let cell = String(value)

    if (/^[\s]*[=+\-@]/.test(cell)) {
      cell = "'" + cell
    }

    return '"' + cell.replace(/"/g, '""') + '"'
  }

  const csv =
    '\uFEFF' +
    rows
      .map((row) => row.map(escapeCell).join(','))
      .join('\r\n')

  const blob = new Blob([csv], {
    type: 'text/csv;charset=utf-8;',
  })

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = `printflow-analytics-${start}-to-${end}.csv`

  document.body.appendChild(link)
  link.click()
  link.remove()

  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function Analytics() {
  const [range, set] = useState('')
  const { data: r, error } = useData<Report>('operator/report' + range)

  return (
    <>
      <form
        className="filters"
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          set('?start=' + f.get('start') + '&end=' + f.get('end'))
        }}
      >
        <label>
          From
          <input required type="date" name="start" />
        </label>

        <label>
          Through
          <input required type="date" name="end" />
        </label>

        <button className="primary">Apply dates</button>

        {r && (
          <button
            type="button"
            onClick={() => downloadReportCsv(r, range)}
          >
            Export CSV
          </button>
        )}

        <small>{range ? 'Up to 93 days' : 'Last 7 days'} · Shop local time</small>
      </form>

      {error && <p role="alert">{error}</p>}

      {r && (
        <>
          <div className="metrics">
            {Object.entries({
              Submitted: Object.values(r.days).reduce(
                (n, d) => n + d.orders,
                0
              ),
              Completed: r.completed,
              'Completed value': money(
                Object.values(r.days).reduce((n, d) => n + d.value, 0)
              ),
              Impressions: r.impressions,
              Cancelled: r.status.CANCELLED || 0,
              Failed: r.status.FAILED || 0,
              'Mean queue wait':
                r.wait === null ? '—' : r.wait.toFixed(2) + ' s',
              'Mean PDF duration':
                r.render === null ? '—' : r.render.toFixed(2) + ' s',
            }).map(([key, value]) => (
              <div className="panel" key={key}>
                <span>{key}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>

          <p>
            Submitted, cancelled and failed use submission dates and current
            status. Completed orders, impressions, quoted value and timings
            use completion dates and the successful PDF attempt. Payment
            collection is outside this report.
          </p>

          <div className="columns">
            <Bars
              title="Orders submitted"
              values={Object.fromEntries(
                Object.entries(r.days).map(([k, v]) => [k, v.orders])
              )}
            />

            <Bars
              title="Completed order value"
              currency
              values={Object.fromEntries(
                Object.entries(r.days).map(([k, v]) => [k, v.value])
              )}
            />

            <Bars
              title="Current status of submissions"
              values={r.status}
            />

            <Bars
              title="Print mode of submissions"
              values={r.modes}
            />
          </div>
        </>
      )}
    </>
  )
}

function System({ live, q }: { live: Live; q?: Queue }) {
  const db = useData<{ database: string }>('ready')
  const network = useData<{ lan: boolean }>('operator/network')

  return (
    <>
      <ConnectionCard refreshServices={live.refresh} />

      {(db.error || network.error || !q || live.status !== 'Live') && (
        <p role="status">
          Some services are still connecting or unavailable. Check that the
          desk is running, then refresh. For unverified rates, open Settings.
        </p>
      )}

      <div className="panel stack">
        {Object.entries({
          Database: db.error ? 'Unavailable' : db.data?.database || 'Checking',
          'Virtual printer': q
            ? q.active
              ? 'Busy'
              : 'Available'
            : 'Unavailable',
          Scheduler: q
            ? q.policy + (q.automatic ? ' · Automatic' : ' · Manual')
            : 'Unavailable',
          WebSocket: live.status,
          Deployment: network.error
            ? 'Unavailable'
            : network.data
              ? network.data.lan
                ? 'Trusted LAN'
                : 'Local'
              : 'Checking',
        }).map(([k, v]) => (
          <div key={k} className="row">
            {k}
            <b>{v}</b>
          </div>
        ))}
      </div>
    </>
  )
}

export function DeskPages({
  page,
  live,
}: {
  page: string
  live: Live
}) {
  const { data: snapshot, error } = useData<Queue>(
    page === 'analytics' ? '' : 'operator/queue'
  )

  const q = error ? undefined : snapshot
  const today = new Date().toLocaleDateString('sv-SE')

  const report = useData<Report>(
    page ? '' : 'operator/report?start=' + today + '&end=' + today
  )

  const [busy, set] = useState(false)
  const [issue, fail] = useState('')
  const [notice, say] = useState('')

  const refresh = live.refresh

  const change: Change = async (
    path,
    message,
    body = {},
    method = 'POST'
  ) => {
    if (busy) return

    set(true)
    fail('')
    say('')

    try {
      await api('operator/' + path, body, method)
      say(message)

      if (path === 'queue/pause') {
        live.notify('Automatic queue paused')
      }
    } catch (e) {
      fail(errorMessage(e))
    } finally {
      set(false)
      refresh()
    }
  }

  if (page === 'analytics') return <Analytics />
  if (page === 'status') return <System live={live} q={q} />

  const r = report.data

  const controls = q && (
    <PrintQueue
      queue={q}
      busy={busy}
      change={change}
      compact={page !== 'queue'}
      settings={page === 'settings'}
    />
  )

  return (
    <>
      {(error || issue || report.error) && (
        <p role="alert">{error || issue || report.error}</p>
      )}

      {notice && <small role="status">{notice}</small>}

      {page === 'settings' ? (
        <>
          <Preferences live={live} />
          {controls}
        </>
      ) : page === 'orders' ? (
        <OrderPanel operator queue={q} />
      ) : page === 'queue' ? (
        <>
          {controls}
          <h2>Dispatch &amp; output</h2>
          <OrderPanel operator queue={q} dispatch />
        </>
      ) : (
        <>
          <div className="row">
            <div>
              <h2>Current workload</h2>
              <p>
                {new Date().toLocaleDateString('en-GB', {
                  weekday: 'long',
                  day: 'numeric',
                  month: 'long',
                  year: 'numeric',
                })}
              </p>
            </div>

            <a className="btn primary" href="/operator/qr">
              <QrCode size={16} />
              Show QR
            </a>
          </div>

          <div className="metrics">
            {(['Pending', 'Queued', 'Processing', 'Ready'] as const).map(
              (label, i) => {
                const Icon = [
                  Clock3,
                  ListOrdered,
                  LoaderCircle,
                  CircleCheck,
                ][i]

                return (
                  <div className="panel" key={label}>
                    <span className={'tile t' + i}>
                      <Icon size={19} />
                    </span>

                    {[
                      'Pending approval',
                      'Waiting in queue',
                      'Processing',
                      'Ready orders',
                    ][i]}

                    <strong>
                      {r ? r.counts[label.toUpperCase()] || 0 : '—'}
                    </strong>
                  </div>
                )
              }
            )}
          </div>

          <section className="today panel">
            <h2>Today</h2>
            <span>
              Submitted <b>{r?.submitted_today ?? '—'}</b>
            </span>
            <span>
              Completed <b>{r?.completed ?? '—'}</b>
            </span>
            <span>
              Completed value <b>{r ? money(r.today) : '—'}</b>
            </span>
            <a href="/operator/analytics">Analytics →</a>
          </section>

          <OrderPanel operator recent queue={q} />

          <div className="overview">
            <div className="panel stack">
              <h2 className="actions">
                <Printer size={18} />
                Virtual PDF printer
              </h2>
              {controls}
            </div>

            <section className="panel stack">
              <div className="row">
                <h2>Up next</h2>
                <a href="/operator/queue">Queue →</a>
              </div>

              {q?.items.slice(0, 4).map((j) => (
                <div className="row" key={j.order_id}>
                  <span>
                    #{j.order_id} · {j.display_name}
                  </span>
                  <small>{j.impressions} imp.</small>
                </div>
              ))}

              {q && !q.items.length && (
                <p>Approve a pending order to fill the queue.</p>
              )}
            </section>

            <section className="panel stack">
              <h2>Recent activity</h2>

              {r?.activity.slice(0, 4).map((v, i) => (
                <div className="row" key={i}>
                  <span>
                    #{v.id} · {v.action.replace('_', ' ')}
                  </span>
                  <small>{new Date(v.at).toLocaleTimeString()}</small>
                </div>
              ))}

              {r && !r.activity.length && (
                <p>Activity appears after the first submission.</p>
              )}
            </section>
          </div>
        </>
      )}
    </>
  )
}
