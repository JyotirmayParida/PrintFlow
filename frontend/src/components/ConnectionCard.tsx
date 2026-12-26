import { Activity, Blocks, Clock3, RefreshCw, Server } from 'lucide-react'
import { useHealth } from '../hooks/useHealth'

const badges = {
  checking: ['Checking…', 'bg-blue-50 text-blue-800'],
  connected: ['Connected', 'bg-emerald-50 text-emerald-800'],
  unavailable: ['Unavailable', 'bg-red-50 text-red-800'],
}

export function ConnectionCard({ refreshServices }: { refreshServices?: () => void } = {}) {
  const { state, success, refresh } = useHealth()
  const busy = state.phase === 'checking'
  const data = state.phase === 'connected' ? state.data : null
  const [label, colors] = badges[state.phase]
  const fields = [
    { icon: Blocks, label: 'App version', value: data?.version },
    { icon: Server, label: 'Environment', value: data?.environment },
    { icon: Clock3, label: 'Last attempt', value: !busy ? state.time.toLocaleTimeString() : null },
    { icon: Clock3, label: 'Last successful check', value: success?.toLocaleTimeString() },
  ]

  return (
    <section className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-[0_8px_35px_#18395808]">
      <div className="p-5 sm:p-8">
        <div className="flex flex-wrap items-center gap-3">
          <div className="hidden rounded-xl bg-teal-50 p-3 text-teal-700 sm:block">
            <Activity aria-hidden />
          </div>
          <h2 className="mr-auto text-lg font-semibold tracking-tight sm:text-xl">Backend connection</h2>
          <span role="status" className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-semibold ${colors}`}>
            <span className="size-2 rounded-full bg-current" />{label}
          </span>
        </div>
        {state.phase === 'unavailable' && <p role="alert" className="mt-5 text-sm text-red-800">{state.message}</p>}
        <dl className="mt-6 grid gap-5 border-t border-slate-200 pt-6 sm:mt-8 sm:grid-cols-2 lg:grid-cols-4 sm:gap-0 sm:divide-x sm:divide-slate-200 sm:pt-8">
          {fields.map(({ icon: Icon, label, value }) => (
            <div key={label} className="flex justify-between gap-2 sm:block sm:px-6 sm:first:pl-0 sm:last:pr-0">
              <dt className="flex items-center gap-2 text-sm font-medium text-slate-600">
                <Icon size={17} aria-hidden />{label}
              </dt>
              <dd className="font-semibold capitalize tabular-nums sm:mt-2 sm:text-lg">{value ?? '—'}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 bg-slate-50/70 px-5 py-5 sm:px-8">
        <code className="text-sm text-slate-600"><b className="mr-2 text-teal-800">GET</b>/api/v1/health</code>
        <button type="button" disabled={busy} onClick={() => { refresh(); refreshServices?.() }}
          className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#08757b] px-5 py-3 text-sm font-semibold text-white hover:bg-teal-900 focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-teal-700 disabled:cursor-wait disabled:opacity-75 sm:w-auto">
          <RefreshCw size={16} aria-hidden className={busy ? 'animate-spin' : ''} />
          {busy ? 'Checking…' : state.phase === 'unavailable' ? 'Retry connection' : 'Refresh connection'}
        </button>
      </div>
    </section>
  )
}
