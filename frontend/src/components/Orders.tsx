import { type Queue } from './PrintQueue'
import { useState, useEffect, useContext } from 'react'
import { LoaderCircle, FileText, RefreshCw, X } from 'lucide-react'
import { Revision, useData } from '../hooks/live'
import { api } from '../services/access'
import { money, mode, errorMessage, type Order, type Orders, type Quote } from '../services/orders'

export function Breakdown({ value }: { value: Quote | Order }) {
  return (
    <dl className="breakdown space-y-3 text-sm">
      {[
        ['Pages', value.selected_pages.join(', ')],
        ['Mode', mode(value.print_mode)],
        ['Copies', value.copies],
        ['Rate per impression', money(value.unit_price_paise)],
        ['Billable impressions', value.impressions],
      ].map(([name, item]) => (
        <div key={name} className="flex justify-between gap-3">
          <dt className="shrink-0 text-slate-600">{name}</dt>
          <dd className="text-right font-semibold">{item}</dd>
        </div>
      ))}
      <div className="flex justify-between border-t border-slate-200 pt-4 text-xl font-bold">
        <dt>Total</dt>
        <dd>{money(value.total_amount_paise)}</dd>
      </div>
    </dl>
  )
}

const descriptions: Record<string, string> = {
  PENDING: 'Waiting for operator approval.',
  QUEUED: 'Your document is waiting for processing.',
  PROCESSING: 'Your document is being prepared.',
  READY: 'Your document is ready at the print desk.',
  FAILED: 'Processing could not be completed. Please contact the operator.',
  CANCELLED: 'Your order has been cancelled.',
  EXPIRED: 'This order is no longer available.',
}

export function Badge({ status }: { status: string }) {
  return <span className={'badge ' + status}>{status}</span>
}
const empty = { status: '', search: '', day: '', mode: '', oldest: 'false' }
const steps = ['Submitted', 'Awaiting approval', 'Queued', 'Processing', 'Ready']
function Track({ o }: { o: Order }) {
  const index = ['', 'PENDING', 'QUEUED', 'PROCESSING', 'READY'].indexOf(o.status)
  return (
    <>
      {index > 0 && (
        <ol className="track">
          {steps.map((label, i) => (
            <li key={label} aria-current={i === index ? "step" : undefined} className={i <= index ? 'done' : ''}>
              {label}
            </li>
          ))}
        </ol>
      )}
      <p>{descriptions[o.status]}</p>
      {o.status === 'PROCESSING' && <LoaderCircle className="animate-spin" />}
      {o.queue && (
        <div className="estimate">
          <b>
            Projected position {o.queue.position} · {o.queue.ahead} waiting ahead
          </b>
          <p>
            Simulated wait {o.queue.projected_wait_ms / 1000}s. Excludes active work and future
            orders.
          </p>
        </div>
      )}
    </>
  )
}

export function OrderPanel({
  operator = false,
  revision = 0,
  recent = false,
  dispatch = false,
  queue,
  refresh,
}: {
  operator?: boolean
  revision?: number
  recent?: boolean
  dispatch?: boolean
  queue?: Queue
  refresh?: () => void
}) {
  const live = useContext(Revision)
  const [filter, set] = useState(empty)
  const [page, go] = useState(1)
  const [search, term] = useState('')
  const [detail, open] = useState(0)
  const [print, ask] = useState<Order>()
  const [busy, lock] = useState(false)
  const [error, fail] = useState('')
  const [tick, bump] = useState(0)
  const base = operator ? 'operator/orders' : 'customer/orders'
  const id = Number(location.pathname.split('/')[3])
  const reload = () => {
    bump((n) => n + 1)
    refresh?.()
  }
  useEffect(() => {
    const t = setTimeout(() => {
      set((f) => ({ ...f, search }))
      go(1)
    }, 250)
    return () => clearTimeout(t)
  }, [search])
  const params = new URLSearchParams({ page: String(page), limit: recent && operator ? '5' : '10' })
  Object.entries(filter).forEach(([key, v]) => {
    if (v) params.set(key, v)
  })
  const key = '&snapshot=' + [tick, revision].join('-')
  const list = useData<Orders>(!id ? base + '?' + params + key : '')
  const one = useData<Order>(id || detail ? base + '/' + (id || detail) + '?view=detail' + key : '')
  const items = id ? (one.data ? [one.data] : undefined) : list.data?.items
  const total = list.data?.total || 0
  async function act(o: Order, action: string) {
    if (busy || (action !== 'print' && !confirm(action + ' order #' + o.order_id + '?'))) return
    lock(true)
    fail('')
    ask(undefined)
    try {
      await api(base + '/' + o.order_id + '/' + action, {})
      open(0)
    } catch (e) {
      fail(errorMessage(e))
    } finally {
      lock(false)
      reload()
    }
  }
  function actions(o: Order) {
    return (
      <div className="actions">
        {operator && o.status === 'PENDING' && (
          <button className="primary" disabled={busy} onClick={() => act(o, 'approve')}>
            Approve order
          </button>
        )}
        {operator && o.status === 'QUEUED' && (
          <button
            disabled={busy || !queue || !!queue.active || queue.automatic}
            onClick={() => ask(o)}
          >
            Print PDF
          </button>
        )}
        {operator &&
          o.status === 'READY' &&
          (o.printer?.available ? (
            <a download href={'/api/v1/operator/orders/' + o.order_id + '/output'}>
              Download PDF
            </a>
          ) : (
            <small>Output unavailable</small>
          ))}
        {operator && o.status === 'FAILED' && o.printer?.retry && (
          <button disabled={busy} onClick={() => act(o, 'retry')}>
            Retry to queue
          </button>
        )}
        {(o.status === 'PENDING' || (operator && ['FAILED', 'QUEUED'].includes(o.status))) && (
          <button className="danger" disabled={busy} onClick={() => act(o, 'cancel')}>
            Cancel order
          </button>
        )}
      </div>
    )
  }
  function patch(change: Partial<typeof empty>) {
    set({ ...filter, ...change })
    go(1)
  }
  return (
    <section className={operator ? 'panel orders' : 'stack'} aria-label="Orders" data-live={live}>
      {operator ? (
        dispatch ? <a href="/operator/orders">Search and filter all orders →</a> : recent ? (
          <div className="row">
            <h2>Recent orders</h2>
            <a href="/operator/orders">View all →</a>
          </div>
        ) : (
          <>
            <div className="filters">
              <input
                aria-label="Search orders"
                placeholder="Order, ticket or filename"
                maxLength={120}
                value={search}
                onChange={(e) => term(e.target.value)}
              />
              <select
                aria-label="Filter by status"
                value={filter.status}
                onChange={(e) => patch({ status: e.target.value })}
              >
                <option value="">All orders</option>
                {Object.keys(descriptions).map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
              <select
                aria-label="Print mode"
                value={filter.mode}
                onChange={(e) => patch({ mode: e.target.value })}
              >
                <option value="">All modes</option>
                <option value="mono">Mono</option>
                <option value="colour">Colour</option>
              </select>
              <input
                aria-label="Submission date"
                type="date"
                value={filter.day}
                onChange={(e) => patch({ day: e.target.value })}
              />
              <select
                aria-label="Sort"
                value={filter.oldest}
                onChange={(e) => patch({ oldest: e.target.value })}
              >
                <option value="false">Newest first</option>
                <option value="true">Oldest first</option>
              </select>
              <button
                onClick={() => {
                  set(empty)
                  term('')
                  go(1)
                }}
              >
                Clear filters
              </button>
            </div>
            <p>
              Pending {list.data?.pending} · Queued {list.data?.queued}
            </p>
          </>
        )
      ) : (
        <div className="row">
          <h2>{recent ? 'Latest order updates' : 'Your orders'}</h2>
          <button onClick={reload}>
            <RefreshCw size={15} />
            Refresh orders
          </button>
        </div>
      )}
      {(error || list.error || one.error) && <p role="alert">{error || list.error || one.error}</p>}
      {!items && !list.error && !one.error && <p role="status">Loading orders…</p>}
      {items?.length === 0 && (
        <div className="empty">
          <FileText />
          {operator && !recent && <small>Try a different filter or share the desk QR to receive orders.</small>}
          <p>{operator && !recent ? 'No matching orders.' : 'No orders yet.'}</p>
          {operator ? (
            <a href="/operator/qr">Share a QR code</a>
          ) : (
            <a href="/customer">Start a print</a>
          )}
        </div>
      )}
      {operator && !!items?.length && (
        <div className="orderline labels">
          <span>Order / Document</span>
          <span>Ticket</span>
          <span>Print</span>
          <span>Amount</span>
          <span>Status</span>
          <span>Submitted</span>
          <span>Actions</span>
        </div>
      )}
      {items?.map((o) =>
        operator ? (
          <article key={o.order_id} className="orderline">
            <button
              className="filename"
              aria-label={'Order details #' + o.order_id}
              title={o.display_name}
              onClick={() => open(o.order_id)}
            >
              <FileText size={17} />
              <span>
                #{o.order_id} {o.display_name}
              </span>
            </button>
            <small data-private>{o.ticket_number}</small>
            <span>
              {o.print_mode} · {o.impressions}
            </span>
            <b>{money(o.total_amount_paise)}</b>
            <Badge status={o.status} />
            <small>
              {new Date(o.created_at).toLocaleString('en-GB', {
                day: 'numeric',
                month: 'short',
                hour: '2-digit',
                minute: '2-digit',
              })}
            </small>
            {recent ? <button onClick={() => open(o.order_id)}>Details</button> : actions(o)}
          </article>
        ) : (
          <article key={o.order_id} className="panel stack">
            <div className="row">
              <a href={'/customer/orders/' + o.order_id}>Order #{o.order_id}</a>
              <Badge status={o.status} />
            </div>
            <b>{o.display_name}</b>
            <small>
              {new Date(o.created_at).toLocaleString()} · {money(o.total_amount_paise)}
            </small>
            <Track o={o} />
            <details>
              <summary>Order details</summary>
              <Breakdown value={o} />
            </details>
            {actions(o)}
          </article>
        ),
      )}
      {(!recent || !operator) && !id && (total > 10 || page > 1) && (
        <div className="row">
          <button disabled={page === 1} onClick={() => go(page - 1)}>
            Previous
          </button>
          Page {page}
          <button disabled={page * 10 >= total} onClick={() => go(page + 1)}>
            Next
          </button>
        </div>
      )}
      {detail > 0 && one.data && (
        <dialog
          aria-label="Order details"
          className="drawer stack"
          ref={(el) => {
            if (el && !el.open) el.showModal()
          }}
          onClose={() => open(0)}
        >
          <div className="row">
            <h2>Order #{detail}</h2>
            <button aria-label="Close details" onClick={e => e.currentTarget.closest('dialog')?.close()}>
              <X />
            </button>
          </div>
          <Badge status={one.data.status} />
          <h3>Document</h3>
          <b>{one.data.display_name}</b>
          <p data-private>{one.data.ticket_number}</p>
          <p>
            {one.data.priority} priority · Position{' '}
            {queue?.items.find((j) => j.order_id === detail)?.position ?? '—'}
          </p>
          <h3>Print details &amp; pricing</h3>
          <Breakdown value={one.data} />
          <p>Expires {new Date(one.data.expires_at).toLocaleString()}</p>
          {one.data.printer?.failure && (
            <p>
              {one.data.printer.failure} · {one.data.printer.retries_left} retries left
            </p>
          )}
          <h2>Activity</h2>
          {one.data.history.map((h, i) => (
            <p className="event" key={i}>
              {h.action} · {new Date(h.at).toLocaleString()}
            </p>
          ))}
          {actions(one.data)}
          {error && <p role="alert">{error}</p>}
        </dialog>
      )}
      {print && (
        <dialog
          aria-label="Generate PDF" className="stack"
          ref={(el) => {
            if (el && !el.open) el.showModal()
          }}
          onCancel={() => ask(undefined)}
        >
          <h2>Generate PDF?</h2>
          <p>
            {mode(print.print_mode)} · {print.impressions} output pages
          </p>
          <button className="primary" onClick={() => act(print, 'print')}>
            Generate PDF
          </button>
          <button onClick={() => ask(undefined)}>Back</button>
        </dialog>
      )}
    </section>
  )
}
