import { Shell, Brand, Theme } from './Shell'
import { useEffect, useState, type FormEvent } from 'react'
import { QrCode, ShieldCheck, Eye, EyeOff } from 'lucide-react'
import { AccessError, api, type Operator, type QR, type Ticket } from '../services/access'

function message(error: unknown) {
  return error instanceof AccessError
    ? error.message
    : 'Connection failed. Check the service and retry.'
}

function SignIn({ setup }: { setup: boolean }) {
  const [visible, reveal] = useState(false)
  const [invalid, explain] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setError('')
    setBusy(true)
    try {
      const fields = Object.fromEntries(new FormData(event.currentTarget))
      await api(setup ? 'operator/setup' : 'operator/login', fields)
      location.replace(setup ? '/operator/login' : '/operator')
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} method="post" className="space-y-5">
      <div className="eyebrow"><ShieldCheck size={17} /> Operator access</div>
      <h1>{setup ? 'Set up your print desk' : 'Operator sign in'}</h1>
      <p>
        {setup
          ? 'Create the single operator account for this computer.'
          : 'Manage orders and prepare PDFs at this print desk.'}
      </p>
      {setup && (
        <label>
          Shop name
          <input name="shop_name" required maxLength={80} autoComplete="organization" />
        </label>
      )}
      <label>
        Username
        <input
          name="username"
          autoComplete="username"
          required
          pattern={setup ? '[A-Za-z0-9][A-Za-z0-9_.\\-]{2,31}' : undefined}
        />
        {setup && (
          <small>
            3–32 letters, digits, dots, underscores or hyphens. Start with a letter or digit.
          </small>
        )}
      </label>
      <div>
        <label htmlFor="pass" id="password-label">Password</label>
        <span className="password">
        <input id="pass" aria-labelledby="password-label"
          name="password"
          type={visible ? 'text' : 'password'}
          aria-invalid={!!invalid}
          onBlur={event => explain(setup && (!event.target.value.trim() || event.target.value.length < 15) ? 'Enter at least 15 characters including non-space text.' : '')}
          onChange={() => explain('')}
          required
          minLength={setup ? 15 : 1}
          maxLength={256}
          autoComplete={setup ? 'new-password' : 'current-password'}
        />
        <button type="button" onClick={()=>reveal(!visible)} aria-label={visible ? 'Hide password' : 'Show password'}>
          {visible ? <EyeOff size={18}/> : <Eye size={18}/>}
        </button>
        </span>
        {invalid && <small role="alert">{invalid}</small>}
        {setup && <small>Use a passphrase of 15–256 characters.</small>}
      </div>
      {error && <p role="alert">{error}</p>}
      <button className="primary w-full" disabled={busy}>
        {busy ? 'Please wait…' : setup ? 'Create account' : 'Sign in'}
      </button>
      {!setup && <small>Locked out? Use the documented offline recovery procedure on the desk computer.</small>}
    </form>
  )
}

export function QRPanel({ operator, initial }: { operator: Operator; initial: QR }) {
  const [qr, setQR] = useState(initial)
  const [network, setNetwork] = useState<{ lan: boolean; origin: string; connected: boolean }>()
  useEffect(() => {
    let active = true
    let timer: number | undefined
    async function check() {
      try {
        const info = await api<{ lan: boolean; origin: string; connected: boolean }>(
          'operator/network',
        )
        if (!active) return
        setNetwork(info)
        if (info.lan) timer = window.setTimeout(check, 10000)
      } catch {
        if (active) setNetwork(undefined)
      }
    }
    void check()
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    if (!qr.expires_at) return
    const timer = setTimeout(
      () => setQR({ state: 'inactive' }),
      Math.max(0, Date.parse(qr.expires_at) - Date.now()),
    )
    return () => clearTimeout(timer)
  }, [qr.expires_at])
  async function change(action: string) {
    if (
      action !== 'generate' &&
      !confirm('Stop new joins with the previous code? Existing tickets will stay active.')
    )
      return
    setBusy(true)
    setError('')
    try {
      setQR(await api<QR>('operator/qr/' + action, {}))
      setRevision((n) => n + 1)
    } catch (e) {
      if (e instanceof AccessError && e.status === 401) location.replace('/operator/login')
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="code columns">
      <div className="stack">
        <section className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-5 text-center">
          <div className="poster">
            <Brand />
            <h2>{operator.shop_name}</h2>
            <p>Scan to submit a PDF</p>
            <b>{qr.state.toUpperCase()}</b>
          </div>
          {network && (
            <div data-private className="break-all text-sm">
              <b className="block text-teal-800">
                {network.lan ? 'Trusted LAN demo' : 'Local development'}
              </b>
              {network.origin}
              {network.lan && (
                <small className="block break-normal">Unencrypted HTTP. Sample PDFs only.</small>
              )}
            </div>
          )}
          {network && !network.connected ? (
            <p role="alert">Network changed. Restart LAN mode and rotate the QR code.</p>
          ) : qr.state === 'active' ? (
            <>
              <img
                key={revision}
                className="mx-auto w-56 rounded-lg"
                src={'/api/v1/operator/qr/image?v=' + revision}
                alt="Customer onboarding code"
                onError={() => setError('Code unavailable. Reload to check its status.')}
              />
              <p>Expires {new Date(qr.expires_at!).toLocaleString()}</p>
              <a href={qr.url} target="_blank" rel="noreferrer">
                Open customer link
              </a>
            </>
          ) : (
            <>
              <QrCode size={56} className="mx-auto text-slate-400" />
              <p>
                {qr.state === 'rotate'
                  ? 'Rotate the code to display a new one after restart.'
                  : 'No active code. Generate a new QR after expiry or revocation.'}
              </p>
            </>
          )}
        </section>
        {error && <p role="alert">{error}</p>}
        {qr.state === 'inactive' ? (
          <button className="primary w-full" disabled={busy} onClick={() => change('generate')}>
            Generate QR
          </button>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <button className="primary" disabled={busy} onClick={() => change('rotate')}>
              Rotate QR
            </button>
            <button className="text-red-800" disabled={busy} onClick={() => change('revoke')}>
              Revoke QR
            </button>
          </div>
        )}
      </div>
      <div className="panel stack">
        <h2>Customer access</h2>
        <div className="hint">
          {network?.lan ? 'Connect the phone to the same trusted network. Use sample PDFs only.'
            : 'Local development is available on this computer only. For phone scans, start trusted LAN mode.'}
        </div>
        <ol className="instructions">
          <li>Open the camera and scan the code.</li>
          <li>Choose a PDF and review the price.</li>
          <li>Keep the ticket open to follow the order.</li>
        </ol>
        <p>
          Rotation or revocation stops new joins. Existing tickets stay active. If your network
          address changes, restart LAN mode and rotate the code.
        </p>
        {qr.state === 'active' && network?.connected && (
          <>
            <a className="btn" href="/api/v1/operator/qr/image" download="PrintFlow.png">
              Download PNG
            </a>
            <button onClick={() => window.print()}>Print QR</button>
          </>
        )}
      </div>
    </div>
  )
}

export function AccessPage({ path, code }: { path: string; code: string }) {
  const [content, setContent] = useState(<p role="status">Connecting…</p>)
  useEffect(() => {
    document.title = 'PrintFlow | ' + (path.startsWith('/operator') ? 'Operator' : 'Customer')
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) location.reload()
    }
    window.addEventListener('pageshow', restore)
    async function load() {
      if (path === '/join') {
        if (!code)
          return (
            <>
              <QrCode size={52} className="mx-auto" />
              <h1>Join a print desk</h1>
              <p>Scan the current shop QR code with your camera to start a private session.</p>
              <p>Have your PDF ready. You can review the price before confirming.</p>
            </>
          )
        await api('customer/join', { credential: code })
        location.replace('/customer')
      } else if (path.startsWith('/customer')) {
        const ticket = await api<Ticket>('customer/me')
        return <Shell user={ticket} page={path.split('/')[2] || ''} />
      } else if (path.startsWith('/operator')) {
        const { configured } = await api<{ configured: boolean }>('operator/setup-status')
        if (!configured && path !== '/operator/setup') location.replace('/operator/setup')
        else if (!configured) return <SignIn setup />
        else if (configured && path === '/operator/setup') location.replace('/operator/login')
        else if (path !== '/operator/login') {
          const operator = await api<Operator>('operator/me')
          return <Shell user={operator} page={path.split('/')[2] || ''} />
        } else return <SignIn setup={!configured} />
      } else return <h1>Page not found</h1>
      return <p>Opening…</p>
    }
    load()
      .then(setContent)
      .catch((e) => {
        if (path.startsWith('/operator') && e instanceof AccessError && e.status === 401) {
          location.replace('/operator/login')
          return
        }
        setContent(
          <div className="space-y-5">
            <h1>Access unavailable</h1>
            <p role="alert">{message(e)}</p>
            {path === '/join' && <p>Ask the operator for the current QR and scan it again.</p>}
            {path === '/join' || path.startsWith('/customer') ? (
              <a href="/join">Scan a new code</a>
            ) : (
              <a href="/operator">Try again</a>
            )}
          </div>,
        )
      })
    return () => window.removeEventListener('pageshow', restore)
  }, [path, code])

  if (content.type === Shell) return content
  return (
    <main className="access">
      <div className="panel stack">
        <div className="row">
          <Brand />
          <Theme />
        </div>
        {content}
      </div>
    </main>
  )
}
