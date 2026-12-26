import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, FileText, FileUp, Minus, Plus } from 'lucide-react'
import { api } from '../services/access'
import {
  draftRequest,
  errorMessage,
  money,
  type Library,
  type Draft,
  type Order,
  type Quote,
} from '../services/orders'
import { Breakdown, OrderPanel } from './Orders'

export function Submission() {
  const [library, setLibrary] = useState<Library>()
  const [draft, setDraft] = useState<Draft>()
  const [mode, setMode] = useState('mono')
  const [copies, setCopies] = useState(1)
  const [range, setRange] = useState('')
  const [custom, setCustom] = useState(false)
  const [quote, setQuote] = useState<Quote>()
  const [receipt, setReceipt] = useState<Order>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const running = useRef(false)
  const picker = useRef<HTMLInputElement>(null)
  const step = receipt ? 3 : quote ? 2 : draft ? 1 : 0

  async function run(label: string, work: () => Promise<void>) {
    if (running.current) return
    running.current = true
    setBusy(label)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      running.current = false
      setBusy('')
    }
  }
  async function refresh() {
    setLibrary(await api<Library>('customer/drafts'))
  }
  useEffect(() => {
    refresh().catch((e) => setError(errorMessage(e)))
  }, [])

  function choose(d?: Draft) {
    setDraft(d)
    setQuote(undefined)
    setReceipt(undefined)
    setError('')
    setCustom(false)
    setRange('')
    setCopies(1)
    setMode('mono')
  }
  function upload(file: File) {
    void run('Checking PDF…', async () => {
      const result = await draftRequest(file)
      choose(result)
      await refresh()
    })
  }
  function remove(d: Draft) {
    void run('Removing…', async () => {
      await draftRequest(undefined, d.draft_id)
      choose()
      await refresh()
    })
  }
  function review(d: Draft) {
    void run('Calculating…', async () => {
      setQuote(
        await api<Quote>('customer/quotes', {
          draft_id: d.draft_id,
          print_mode: mode,
          copies,
          pages: custom ? range : 'all',
        }),
      )
    })
  }
  function confirmOrder(q: Quote) {
    void run('Confirming…', async () => {
      const result = await api<Order>('customer/orders', {
        draft_id: q.draft_id,
        quote_id: q.quote_id,
      })
      setReceipt(result)
      setRevision((n) => n + 1)
      setDraft(undefined)
      setQuote(undefined)
      setLibrary(undefined)
      await refresh().catch(() => setError('Order submitted. Drafts could not be refreshed. Reload before starting another document.'))
    })
  }
  return (
    <>
      <div className="panel space-y-5 rounded-2xl border border-slate-200 p-4 sm:p-6">
        <ol className="steps grid grid-cols-4 gap-1">
          {['Upload', 'Configure', 'Review', 'Confirm'].map((label, i) => (
            <li
              key={label}
              aria-current={step === i ? 'step' : undefined}
              className={
                'border-t-4 pt-2 text-center text-xs font-semibold ' +
                (step >= i ? 'border-teal-700 text-teal-800' : 'border-slate-200 text-slate-500')
              }
            >
              {label}
            </li>
          ))}
        </ol>
        <fieldset aria-busy={!!busy} disabled={!!busy} className="min-w-0 space-y-4">
          {receipt ? (
            <>
              <CheckCircle2 className="text-teal-700" size={30} />
              <h2 className="text-xl font-bold">Submission receipt · Order #{receipt.order_id}</h2>
              <p>Confirmed amount · {money(receipt.total_amount_paise)}</p>
              <a className="btn" href={'/customer/orders/' + receipt.order_id}>
                View order
              </a>
              <button className="primary w-full" onClick={() => {
                choose()
                if (!library) void run('Refreshing drafts…', refresh)
              }}>
                Submit another document
              </button>
            </>
          ) : draft ? (
            <>
              <div className="flex items-center gap-3">
                <FileText className="shrink-0 text-teal-800" />
                <div>
                  <b>{draft.display_name}</b>
                  <p>
                    {draft.source_page_count} pages · {Math.ceil(draft.file_size_bytes / 1024)} KB
                  </p>
                </div>
              </div>
              {quote ? (
                <>
                  <h2 className="text-lg font-bold">Review your order</h2>
                  <Breakdown value={quote} />
                  <p>Quote valid until {new Date(quote.expires_at).toLocaleTimeString()}</p>
                  <button className="primary w-full" onClick={() => confirmOrder(quote)}>
                    Confirm order
                  </button>
                  <button
                    className="w-full"
                    onClick={() => {
                      setQuote(undefined)
                      setError('')
                    }}
                  >
                    Edit preferences
                  </button>
                </>
              ) : (
                <>
                  <fieldset>
                    <legend className="mb-2 text-sm font-semibold">Print mode</legend>
                    <div className="grid grid-cols-[1.4fr_1fr] gap-2">
                      <button aria-pressed={mode === 'mono'} onClick={() => setMode('mono')}>
                        Black and white
                      </button>
                      <button aria-pressed={mode === 'colour'} onClick={() => setMode('colour')}>
                        Colour
                      </button>
                    </div>
                  </fieldset>
                  <fieldset>
                    <legend className="mb-2 text-sm font-semibold">Pages</legend>
                    <div className="grid grid-cols-2 gap-2">
                      <button aria-pressed={!custom} onClick={() => setCustom(false)}>
                        All pages
                      </button>
                      <button aria-pressed={custom} onClick={() => setCustom(true)}>
                        Custom
                      </button>
                    </div>
                    {custom && (
                      <label className="mt-3">
                        Page range
                        <input
                          maxLength={160}
                          aria-describedby="range-help" placeholder="1-3, 5"
                          value={range}
                          onChange={(e) => {
                            setRange(e.target.value)
                            setError('')
                          }}
                        />
                        <small id="range-help">Use commas or ranges such as 1-3, 5. Repeated pages count once.</small>
                      </label>
                    )}
                  </fieldset>
                  <div className="flex items-center justify-between">
                    <b className="text-sm">Copies</b>
                    <div className="flex items-center gap-4">
                      <button
                        aria-label="Decrease copies"
                        disabled={copies === 1}
                        onClick={() => setCopies(copies - 1)}
                      >
                        <Minus size={18} />
                      </button>
                      <b>{copies}</b>
                      <button
                        aria-label="Increase copies"
                        disabled={copies >= (library?.max_copies ?? 1)}
                        onClick={() => setCopies(copies + 1)}
                      >
                        <Plus size={18} />
                      </button>
                    </div>
                  </div>
                  <button className="primary w-full" onClick={() => review(draft)}>
                    Get quote
                  </button>
                  <button className="danger w-full" onClick={() => remove(draft)}>
                    Remove PDF
                  </button>
                  <button className="w-full" onClick={() => choose()}>
                    Back to drafts
                  </button>
                </>
              )}
            </>
          ) : library ? (
            <>
              <h2 className="text-lg font-bold">Upload a document</h2>
              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault()
                  if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0])
                }}
                className="drop space-y-3 rounded-2xl border-2 border-dashed border-teal-300 bg-teal-50/50 p-5 text-center"
              >
                <FileUp size={32} className="mx-auto text-teal-800" />
                <p>
                  Select an unlocked PDF · {library.max_bytes / 1048576} MiB · {library.max_pages} pages max
                </p>
                <input
                  hidden
                  type="file"
                  ref={picker}
                  aria-label="PDF file"
                  accept=".pdf,application/pdf"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    e.target.value = ''
                    if (file) upload(file)
                  }}
                />
                <button
                  className="primary w-full"
                  disabled={library.items.length >= library.max_drafts}
                  onClick={() => picker.current?.click()}
                >
                  Choose PDF
                </button>
              </div>
              {library.items.map((d) => (
                <div key={d.draft_id} className="space-y-2">
                  <b>{d.display_name}</b>
                  <p>Draft expires {new Date(d.expires_at).toLocaleTimeString()}</p>
                  <div className="grid grid-cols-2 gap-2">
                    <button onClick={() => choose(d)}>Configure</button>
                    <button onClick={() => remove(d)}>Remove</button>
                  </div>
                </div>
              ))}
            </>
          ) : (
            !error && <p>Loading drafts…</p>
          )}
        </fieldset>
        {busy && <p role="status">{busy}</p>}
        {error && (
          <>
            <p role="alert">{error}</p>
            <button disabled={!!busy} onClick={() => location.reload()}>
              Reload session
            </button>
          </>
        )}
      </div>
      {!draft && <OrderPanel revision={revision} recent />}
    </>
  )
}
