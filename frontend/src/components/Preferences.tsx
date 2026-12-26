import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api } from '../services/access'
import { errorMessage } from '../services/orders'
import { useData, type useLive } from '../hooks/live'
import { Theme } from '../pages/Shell'

type Live = ReturnType<typeof useLive>
const fields = {
  mono_paise: 'Black and white', colour_paise: 'Colour',
  mono_ms: 'Black and white', colour_ms: 'Colour',
  setup_ms: 'Printer setup', aging_ms: 'Priority aging interval',
}
const groups = [
  ['Printing prices', 'Rupees per impression', ['mono_paise','colour_paise']],
  ['Scheduling', 'Simulated seconds per impression', ['mono_ms','colour_ms']],
  ['Advanced timing', 'Seconds per job and per priority increase', ['setup_ms','aging_ms']],
] as const
type Settings = Partial<Record<keyof typeof fields, number>> & { shop_name: string; revision: number }
type Draft = { revision: number; values: Record<string, string> }

function display(key: string, value: number | string | undefined) {
  if (value === undefined) return ''
  if (typeof value === 'string' || key === 'revision') return String(value)
  const currency = key.endsWith('_paise')
  const scale = currency ? 2 : 3
  const digits = String(value).padStart(scale+1,'0')
  const amount = digits.slice(0,-scale)+'.'+digits.slice(-scale)
  return currency ? amount : amount.replace(/\.?0+$/, '')
}

// Shift the decimal point as digits. Never multiply a fractional JS number.
function units(key: string, value: string) {
  const currency = key.endsWith('_paise')
  const scale = currency ? 2 : 3
  const [whole, fraction=''] = value.split('.')
  if (!/^\d+(?:\.\d+)?$/.test(value) || fraction.length > scale) return undefined
  const integer = Number(whole + fraction.padEnd(scale,'0'))
  if (integer > (currency ? 10000000 : 86400000)) return undefined
  if (!currency && key !== 'setup_ms' && integer === 0) return undefined
  return integer
}

export function Preferences({ live }: { live: Live }) {
  const path = 'operator/preferences'
  const { data, error } = useData<Settings>(path)
  const submitting = useRef(false)
  const [saved, remember] = useState<Settings>()
  const latest = saved && (!data || saved.revision > data.revision) ? saved : data
  const [draft, edit] = useState<Draft>()
  const [busy, lock] = useState(false)
  const [issue, fail] = useState('')
  const [notice, inform] = useState('')
  const changed = draft && latest && draft.revision !== latest.revision

  useEffect(() => {
    if (!draft) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [draft])

  function field(key: keyof Settings) {
    return {
      value: draft ? draft.values[key] ?? '' : display(key, latest?.[key]),
      disabled: busy,
      onChange: (event: React.ChangeEvent<HTMLInputElement>) => {
        if (!latest) return
        inform('')
        const original = Object.fromEntries(Object.entries(latest).map(([k,v]) => [k, display(k,v)]))
        const values = { ...(draft?.values ?? original), [key]: event.target.value }
        edit(Object.keys(values).some(k => values[k] !== original[k])
          ? {revision: draft?.revision ?? latest.revision, values} : undefined)
      },
    }
  }

  async function synchronize(save: boolean) {
    if (submitting.current || !latest) return
    if (!save && draft && !confirm('Discard unsaved changes and reload saved preferences?')) return
    if (save && (!draft || changed)) return
    submitting.current = true
    lock(true)
    fail('')
    try {
      const values = Object.fromEntries(Object.entries(draft?.values ?? {}).map(
        ([k,v]) => [k, k === 'shop_name' ? v.trim() : k === 'revision' ? Number(v) : units(k,v)]))
      if (save && Object.values(values).includes(undefined)) {
        fail('Check the highlighted units.')
        return
      }
      const result = save
        ? await api<Settings>(path, values, 'PUT')
        : await api<Settings>(path)
      remember(result)
      inform(save ? 'Changes saved' : 'Latest settings loaded')
      edit(undefined)
      if (save) live.refresh()
    } catch (e) {
      fail(errorMessage(e))
    } finally {
      submitting.current = false
      lock(false)
    }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    void synchronize(true)
  }
  return latest ? (
    <form onSubmit={save} className="panel stack">
      <div className="row">
        <h2>Desk preferences</h2>
        <div className="actions">
          Appearance <Theme />
        </div>
      </div>
      {!latest.revision && <p role="alert">Billing paused. Previous rates could not be verified. Enter all six verified values and save to restore pricing.</p>}
      <p role="status">{changed ? 'Saved settings changed elsewhere. Refresh to review them before saving.' :
        draft ? 'Unsaved changes' : latest.revision ? 'Saved preferences' : 'Recovery required'}</p>
      <label>Shop name
        <input name="shop_name" {...field('shop_name')} maxLength={80} required />
      </label>
      {groups.map(([title, hint, keys]) => (
        <fieldset className="setting-group" key={title}>
          <legend>{title}</legend>
          <small>{hint}</small>
          <div className="columns">
            {keys.map(key => {
              const currency = key.endsWith('_paise')
              const control = field(key)
              const invalid = control.value !== '' && units(key, control.value) === undefined
              const range = currency ? '₹0–100,000 · up to 2 decimals'
                : (key === 'setup_ms' ? '0' : '0.001') + '–86,400 seconds · up to 3 decimals'
              return <label key={key}>{fields[key]} ({currency ? '₹' : 'seconds'})
                <input name={key} inputMode="decimal" {...control} required maxLength={16}
                  aria-invalid={invalid} aria-describedby={invalid ? key+'-error' : undefined}/>
                {invalid && <small id={key+'-error'} role="alert">{range}</small>}
              </label>
            })}
          </div>
        </fieldset>
      ))}
      <p>
        Changing rates requires a new quote for affected drafts. Confirmed prices are preserved.
        Timing values are simulated.
      </p>
      <div className="actions">
        <button disabled={busy || !draft || !!changed} className="primary">Save preferences</button>
        <button disabled={busy} type="button" onClick={() => synchronize(false)}>
          Refresh
        </button>
      </div>
      {notice && <small role="status">{notice}</small>}
      {(issue || error) && <p role="alert">{issue || error}</p>}
    </form>
  ) : (
    <p>{error || 'Loading preferences…'}</p>
  )
}
