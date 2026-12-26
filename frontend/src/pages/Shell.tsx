import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import {
  Activity,
  Bell,
  ChartColumn,
  LayoutDashboard,
  ListOrdered,
  Files,
  LogOut,
  Menu,
  Moon,
  QrCode,
  Settings,
  RefreshCw,
  Sun,
  Monitor,
  ChevronDown,
  TicketCheck,
} from 'lucide-react'
import { api, type Operator, type Ticket } from '../services/access'
import { errorMessage } from '../services/orders'
import { leave, Revision, useLive, useData } from '../hooks/live'
import { Submission } from '../components/Submission'
import { OrderPanel } from '../components/Orders'
import { DeskPages } from './Workspace'
import { QRPanel } from './AccessPage'

const links = [
  ['', 'Overview', LayoutDashboard],
  ['orders', 'Orders', Files],
  ['queue', 'Print Queue', ListOrdered],
  ['qr', 'QR Manager', QrCode],
  ['analytics', 'Analytics', ChartColumn],
  ['settings', 'Settings', Settings],
  ['status', 'System Status', Activity],
] as const
export function Brand() {
  return (
    <div className="brand">
      <img width="32" src="/mark.svg" alt="" />
      <span>PrintFlow</span>
    </div>
  )
}
function subscribe(listener: () => void) {
  const update = () => {
    document.documentElement.dataset.theme = appearance()
    listener()
  }
  window.addEventListener('storage', update)
  window.addEventListener('appearance', update)
  return () => {
    window.removeEventListener('storage', update)
    window.removeEventListener('appearance', update)
  }
}
function appearance() {
  return localStorage.getItem('appearance') || 'system'
}
export function Theme() {
  const mode = useSyncExternalStore(subscribe, appearance)
  const Icon = mode === 'dark' ? Moon : mode === 'light' ? Sun : Monitor
  return (
    <label className="theme" title={'Appearance · ' + mode}>
      <Icon size={18} />
      <select
        aria-label="Appearance"
        value={mode}
        onChange={(e) => {
          const value = e.target.value
          localStorage.setItem('appearance', value)
          window.dispatchEvent(new Event('appearance'))
        }}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  )
}

function Logout({ customer = false }) {
  const [dialog, open] = useState(false)
  const [error, fail] = useState('')
  const [busy, set] = useState(false)
  async function end(action = 'check') {
    set(true)
    fail('')
    try {
      if (!customer) {
        if (
          action === 'check' &&
          (await api<{ automatic: boolean }>('operator/scheduler/settings')).automatic
        ) {
          open(true)
          return
        }
        if (action === 'pause') await api('operator/queue/pause', {})
      }
      await api((customer ? 'customer' : 'operator') + '/logout', {})
      leave(customer ? 'customer' : 'operator')
    } catch (e) {
      fail(
        (action === 'pause' ? 'Pause or sign-out failed. Check the queue. ' : '') + errorMessage(e),
      )
    } finally {
      set(false)
    }
  }
  return (
    <>
      <button aria-label={customer ? "End session" : "Sign out"} title={customer ? 'End session' : 'Sign out'} disabled={busy} onClick={() => end()}>
        <LogOut size={17} />
        <span>{customer ? 'End session' : 'Sign out'}</span>
      </button>
      {dialog ? (
        <dialog
          ref={(el) => {
            if (el && !el.open) el.showModal()
          }}
          onCancel={() => open(false)}
          className="stack"
        >
          <h2>Automatic printing is active</h2>
          <p>
            Automatic processing will continue after sign out unless paused. Active work can finish.
          </p>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="primary" onClick={() => end('pause')}>
            Pause and sign out
          </button>
          <button disabled={busy} onClick={() => end('continue')}>
            Sign out and continue
          </button>
          <button onClick={() => open(false)}>Back</button>
        </dialog>
      ) : (
        error && <p role="alert">{error}</p>
      )}
    </>
  )
}

export function Shell({ user, page }: { user: Operator | Ticket; page: string }) {
  const customer = 'ticket_number' in user
  const live = useLive(customer ? 'customer' : 'operator', user.expires_at)
  const [collapsed, toggle] = useState(false)
  const [mobile, drawer] = useState(false)
  const [menu, show] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!mobile) return
    const panel = dialog.current!
    const opener = trigger.current
    const desktop = matchMedia('(min-width: 901px)')
    const close = () => drawer(false)
    desktop.addEventListener('change', close)
    panel.showModal()
    return () => {
      desktop.removeEventListener('change', close)
      panel.close()
      opener?.focus()
    }
  }, [mobile])
  const nav = (
          <aside>
            <Brand />
            {mobile && <button onClick={() => drawer(false)}>Close navigation</button>}
            <nav>
              {links.map(([slug, label, Icon]) => (
                <a
                  key={slug}
                  href={'/operator' + (slug ? '/' + slug : '')}
                  aria-current={slug === page ? 'page' : undefined}
                  aria-label={label} title={label}
                >
                  <Icon size={18} />
                  <span>{label}</span>
                </a>
              ))}
            </nav>
            <Logout />
          </aside>
  )
  const title = links.find(([slug]) => slug === page)?.[1]
  const status = (
    <span className={'connection ' + live.status}>
      <i />
      {live.status}
    </span>
  )
  return (
    <Revision.Provider value={live.revision}>
      {customer ? (
        <main className="phone stack">
          <div className="row">
            <Brand />
            {status}
            <Theme />
          </div>
          <div className="ticket">
            <TicketCheck size={20} />
            <div>
              <b>{live.shop || user.shop_name}</b>
              <div>Your ticket</div>
              <h1 data-private>{user.ticket_number}</h1>
            </div>
            <small>Expires {new Date(user.expires_at).toLocaleTimeString()}</small>
          </div>
          <nav aria-label="Customer">
            <a aria-current={!page ? 'page' : undefined} className={!page ? 'active' : ''} href="/customer">
              New print
            </a>
            <a aria-current={page ? 'page' : undefined} className={page ? 'active' : ''} href="/customer/orders">
              My orders
            </a>
          </nav>
          {['Offline','Polling'].includes(live.status) && <p role="status" className="hint">Updates interrupted. Keep this tab open while we reconnect.</p>}
          {page ? <OrderPanel /> : <Submission />}
          <Logout customer />
        </main>
      ) : (
        <div
          className={'shell ' + (collapsed ? 'mini ' : '') + (mobile ? 'opened' : '')}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              drawer(false)
              show('')
            }
          }}
        >
          {mobile ? (
            <dialog className="mobile-nav" aria-label="Desk navigation"
              ref={dialog} onCancel={() => drawer(false)}
              onClick={e => { if (e.target === e.currentTarget) drawer(false) }}>
              {nav}
            </dialog>
          ) : nav}
          <div className="work">
            <header>
              <button
                ref={trigger} aria-haspopup="dialog" aria-label="Toggle navigation"
                onClick={() =>
                  matchMedia('(max-width: 900px)').matches ? drawer(!mobile) : toggle(!collapsed)
                }
              >
                <Menu size={18} />
              </button>
              <h1>{title}</h1>
              <b className="shop">{live.shop || user.shop_name}</b>
              {status}
              <button aria-label="Refresh orders" title="Refresh" onClick={live.refresh}>
                <RefreshCw size={17} />
              </button>
              <Theme />
              <button
                aria-label="Notifications"
                onClick={() => show(menu === 'news' ? '' : 'news')}
              >
                <Bell size={18} />
              </button>
              <button
                aria-label="Profile"
                onClick={() => show(menu === 'profile' ? '' : 'profile')}
              >
                <b className="avatar">{user.username[0].toUpperCase()}</b>
                <ChevronDown size={14} />
              </button>
              {menu && (
                <div className="popup stack">
                  {menu === 'news' ? (
                    <>
                      <h2>Notifications</h2>
                      {live.log.length ? (
                        live.log.map((item, i) => <p key={i}>{item}</p>)
                      ) : (
                        <p>No updates this session.</p>
                      )}
                    </>
                  ) : (
                    <>
                      <b data-private>Signed in as {user.username}</b>
                      <p>{live.shop || user.shop_name}</p>
                      <a href="/operator/settings">Desk settings</a>
                      <Logout />
                    </>
                  )}
                </div>
              )}
            </header>
            <main className="workspace stack">
              {page === 'qr' ? <Code user={user} /> : <DeskPages page={page} live={live} />}
            </main>
          </div>
        </div>
      )}
      {live.toast && (
        <div className="toast" role="status">
          {live.toast}
        </div>
      )}
    </Revision.Provider>
  )
}
function Code({ user }: { user: Operator }) {
  const { data, error } = useData<import('../services/access').QR>('operator/qr')
  return data ? (
    <QRPanel operator={user} initial={data} key={data.url || data.state} />
  ) : (
    <p>{error || 'Loading QR…'}</p>
  )
}
