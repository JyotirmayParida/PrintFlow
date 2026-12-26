import { Laptop } from 'lucide-react'
import { ConnectionCard } from '../components/ConnectionCard'

export function StatusPage() {
  return (
    <>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-10">
          <div className="flex items-center gap-2.5 text-2xl font-bold tracking-tight">
            <img src="/mark.svg" alt="" width="38" height="38" />PrintFlow
          </div>
          <div className="flex items-center gap-2 text-sm font-medium text-slate-600">
            <Laptop size={18} aria-hidden />Local workspace
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-5 pb-12 sm:px-10">
        <div className="flex items-center justify-between gap-4 py-10 sm:py-14">
          <div>
            <h1 className="text-4xl font-bold tracking-[-0.045em] sm:text-5xl">System status</h1>
            <p className="mt-4 max-w-md leading-relaxed text-slate-600 sm:text-lg">
              Check the connection to PrintFlow’s local document printing and queue management service.
            </p>
          </div>
          <img src="/printer.svg" className="hidden w-[32%] sm:block" alt="" />
        </div>
        <ConnectionCard />
        <a className="mt-6 inline-block font-semibold text-teal-800 underline" href="/operator">Operator access</a>
      </main>
    </>
  )
}
