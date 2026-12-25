import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'

type Monitor = { id: number; name: string; url: string; until: string | null }
type Check = { status_code: number | null; error: string | null; response_ms: number | null; checked_at: string }
type Incident = { id: number; monitor_id: number; started_at: string; resolved_at: string | null; ai_report: string | null }
type Row = Monitor & { checks: Check[] }

const paths = {
  pulse: 'M3 12h4l3-8 4 16 3-8h4',
  home: 'M3 11l9-8 9 8M5 10v10h14V10',
  info: 'M12 16v-5M12 8h.01M22 12a10 10 0 11-20 0 10 10 0 0120 0z',
  check: 'M20 6L9 17l-5-5',
  alert: 'M12 9v4M12 17h.01M10.3 3.9L2 18a2 2 0 001.7 3h16.6a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z',
  clock: 'M12 7v5l3 2M22 12a10 10 0 11-20 0 10 10 0 0120 0z',
  plus: 'M12 5v14M5 12h14',
  spark: 'M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z',
}
function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  )
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(path)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

const toDate = (t: string) => new Date(/(Z|[+-]\d\d:\d\d)$/.test(t) ? t : t + 'Z')
const finished = (r: { until: string | null }) => !!r.until && toDate(r.until) < new Date()

// The API stores UTC times without a time zone, so add "Z"
const time = (t: string) =>
  toDate(t).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

function reason(c: Check) {
  if (c.status_code) return `The site answered with error ${c.status_code}`
  if (c.error?.includes('Timeout')) return 'The site took too long to answer'
  return 'Could not connect to the site'
}

function Report({ text }: { text: string | null }) {
  if (!text) return <p className="muted">The AI report is not ready yet.</p>
  const clean = text.replace(/^#+\s*/gm, '')
  return (
    <p className="report">
      {clean.split('**').map((part, i) => (i % 2 ? <b key={i}>{part}</b> : part))}
    </p>
  )
}

function Pill({ kind, children }: { kind: 'up' | 'down' | 'wait'; children: ReactNode }) {
  const icon = kind === 'up' ? 'check' : kind === 'down' ? 'alert' : 'clock'
  return <span className={`pill ${kind}`}><Icon name={icon} />{children}</span>
}

function About() {
  const steps = [
    ['plus', 'Add a website', 'Enter a name and the full address.'],
    ['pulse', 'We check it', 'PingSense visits it once a minute and records the response time.'],
    ['alert', 'Incidents open', 'After 3 failed checks in a row, an incident starts.'],
    ['spark', 'AI helps', 'You get a likely cause and what to check first. It is a suggestion, not a diagnosis.'],
  ] as const
  return (
    <>
      <h1>About PingSense</h1>
      <p className="muted">A website uptime monitor that helps you understand why a site may be down.</p>
      <div className="grid">
        {steps.map(([icon, title, text], i) => (
          <article className="card" key={title}>
            <span className="tile"><Icon name={icon} /></span>
            <h3>{i + 1}. {title}</h3>
            <p className="muted">{text}</p>
          </article>
        ))}
      </div>
    </>
  )
}

export default function App() {
  const [rows, setRows] = useState<Row[]>([])
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [duration, setDuration] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [offline, setOffline] = useState(false)
  const [notice, setNotice] = useState('')
  const [page, setPage] = useState(location.hash)

  async function load() {
    try {
      const monitors = await getJson<Monitor[]>('/monitors')
      setRows(await Promise.all(monitors.map(async (m) => ({
        ...m, checks: await getJson<Check[]>(`/monitors/${m.id}/checks`),
      }))))
      setIncidents(await getJson<Incident[]>('/incidents'))
      setOffline(false)
    } catch {
      setOffline(true)
    }
    setLoading(false)
  }

  useEffect(() => {
    const initialLoad = setTimeout(load, 0)
    const timer = setInterval(load, 15000)
    const onHash = () => setPage(location.hash)
    window.addEventListener('hashchange', onHash)
    return () => {
      clearTimeout(initialLoad)
      clearInterval(timer)
      window.removeEventListener('hashchange', onHash)
    }
  }, [])

  async function add(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setNotice('')
    try {
      const res = await fetch('/monitors', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, url, duration_minutes: duration ? Number(duration) : null }),
      })
      if (res.ok) {
        setNotice(`${name} added. Its first check runs within a minute.`)
        setName('')
        setUrl('')
        await load()
      } else setNotice('That address is not valid. Try https://example.com')
    } catch {
      setNotice('Could not save. Check that PingSense is running.')
    }
    setSaving(false)
  }

  async function remove(r: Row) {
    if (!confirm(`Delete ${r.name}? Its history and incidents will be removed too.`)) return
    try {
      const res = await fetch(`/monitors/${r.id}`, { method: 'DELETE' })
      setNotice(res.ok ? `${r.name} deleted.` : 'Could not delete it.')
      await load()
    } catch {
      setNotice('Could not delete. Check that PingSense is running.')
    }
  }

  const active = rows.filter((r) => !finished(r))
  const down = active.filter((r) => r.checks[0]?.error).length
  const up = active.filter((r) => r.checks[0] && !r.checks[0].error).length
  const sorted = [...incidents].sort((a, b) => b.id - a.id)
  const nameOf = (id: number) => rows.find((r) => r.id === id)?.name ?? `Website ${id}`
  const summary = offline ? 'Connection lost. Showing the last data.'
    : down ? `${down} website${down > 1 ? 's are' : ' is'} down`
    : !active.length ? 'No websites are being monitored'
    : up === active.length ? 'All websites are online' : 'Waiting for first checks'

  return (
    <div className="app">
      <nav aria-label="Main">
        <a className="logo" href="#"><Icon name="pulse" />PingSense</a>
        <a href="#" aria-current={page !== '#about' ? 'page' : undefined}><Icon name="home" />Dashboard</a>
        <a href="#about" aria-current={page === '#about' ? 'page' : undefined}><Icon name="info" />About</a>
      </nav>
      <main>
        {page === '#about' ? <About /> : loading ? <p className="muted">Loading your websites...</p> : (
          <>
            <h1>Dashboard</h1>
            <div className={`banner ${offline || down ? 'down' : up && up === active.length ? 'up' : 'wait'}`} role="status">
              <Icon name={offline || down ? 'alert' : up ? 'check' : 'clock'} />{summary}
            </div>

            <form className="card" onSubmit={add}>
              <label>Name
                <input placeholder="My shop" value={name} required onChange={(e) => setName(e.target.value)} />
              </label>
              <label>Website address
                <input placeholder="https://example.com" type="url" value={url} required onChange={(e) => setUrl(e.target.value)} />
              </label>
              <label>Monitor for
                <select value={duration} onChange={(e) => setDuration(e.target.value)}>
                  <option value="">Until I delete it</option>
                  <option value="30">30 minutes</option>
                  <option value="60">1 hour</option>
                  <option value="1440">24 hours</option>
                  <option value="10080">7 days</option>
                </select>
              </label>
              <button disabled={saving}><Icon name="plus" />{saving ? 'Adding...' : 'Add website'}</button>
            </form>
            {notice && <p className="muted" role="status">{notice}</p>}

            <h2>Websites ({rows.length})</h2>
            {rows.map((r) => {
              const last = r.checks[0]
              const history = r.checks.slice(0, 30).reverse()
              const ok = r.checks.filter((c) => !c.error).length
              return (
                <article className="card site" key={r.id}>
                  <div>
                    <h3>{r.name}</h3>
                    <a className="muted" href={r.url} target="_blank" rel="noreferrer">{r.url}</a>
                    {r.until && <p className="muted">{finished(r) ? 'Finished' : 'Runs until'} {time(r.until)}</p>}
                    {last?.error && <p className="problem">{reason(last)}</p>}
                  </div>
                  <div>
                    <div className="bars" aria-hidden="true">
                      {history.map((c, i) => (
                        <i key={i} className={c.error ? 'down' : 'up'} title={`${time(c.checked_at)}: ${c.error ? reason(c) : 'Online'}`} />
                      ))}
                    </div>
                    <small className="muted">
                      {last ? `${Math.round((ok / r.checks.length) * 100)}% of last ${r.checks.length} checks passed` : 'No checks yet'}
                    </small>
                  </div>
                  <div className="right">
                    <Pill kind={finished(r) || !last ? 'wait' : last.error ? 'down' : 'up'}>
                      {finished(r) ? 'Finished' : !last ? 'Waiting' : last.error ? 'Down' : 'Online'}
                    </Pill>
                    {last?.response_ms != null && <small className="muted">{Math.round(last.response_ms)} ms</small>}
                    <button type="button" className="delete" onClick={() => remove(r)} aria-label={`Delete ${r.name}`}>Delete</button>
                  </div>
                </article>
              )
            })}

            <h2>Incidents ({incidents.length})</h2>
            {!sorted.length && <p className="card muted">No incidents. Problems will appear here.</p>}
            {sorted.map((i, index) => (
              <details className="card" key={i.id} open={index === 0}>
                <summary>
                  <Pill kind={i.resolved_at ? 'up' : 'down'}>{i.resolved_at ? 'Resolved' : 'Open'}</Pill>
                  <b>{nameOf(i.monitor_id)}</b>
                  <small className="muted">{time(i.started_at)}</small>
                </summary>
                <h3 className="ai"><Icon name="spark" />AI suggestion</h3>
                <Report text={i.ai_report} />
              </details>
            ))}
          </>
        )}
      </main>
    </div>
  )
}