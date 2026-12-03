import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, STATUS_LABEL, displayName, type AccountAction, type OnlineAccount, type Platform, type TaskStatus } from '../../api'
import type { CaseCtx } from '../CaseView'

const ACTION_LABEL: Record<AccountAction, string> = {
  undecided: 'Not decided yet',
  memorialize: 'Memorialize',
  close: 'Close / delete',
  download_first: 'Save photos first, then decide',
  leave: 'Leave it as it is',
}
const STATUSES: TaskStatus[] = ['todo', 'in_progress', 'done', 'not_needed']

export default function Accounts({ c, refresh }: CaseCtx) {
  const [platforms, setPlatforms] = useState<Platform[]>([])
  const [tips, setTips] = useState<{ find_more: string[]; good_practice: string[] } | null>(null)
  const [accounts, setAccounts] = useState<OnlineAccount[]>([])
  const [custom, setCustom] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api.platforms().then(setPlatforms)
    api.tips().then(setTips)
  }, [])

  const load = useCallback(() => {
    api.accounts(c.id).then(setAccounts)
    refresh()
  }, [c.id, refresh])
  useEffect(load, [load])

  const byKey = Object.fromEntries(platforms.map((p) => [p.key, p]))
  const added = new Set(accounts.map((a) => a.platform).filter(Boolean))

  async function add(body: { platform?: string; name?: string }) {
    setError('')
    try {
      await api.addAccount(c.id, body)
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function addCustom(e: FormEvent) {
    e.preventDefault()
    if (!custom.trim()) return
    await add({ name: custom.trim() })
    setCustom('')
  }

  async function update(a: OnlineAccount, patch: Partial<OnlineAccount>) {
    await api.updateAccount(a.id, patch)
    load()
  }

  return (
    <div className="stack">
      <div className="grid two" style={{ alignItems: 'start' }}>
        <div className="card" style={{ marginBottom: 0 }}>
          <h3>Which accounts did {displayName(c)} have?</h3>
          <p className="muted small">Tap the ones you know about. You can add more as you find them.</p>
          <div className="row">
            {platforms.map((p) => (
              <button key={p.key} className="chip" disabled={added.has(p.key)} onClick={() => add({ platform: p.key })}>
                {added.has(p.key) ? '✓ ' : '+ '}{p.name}
              </button>
            ))}
          </div>
          <form className="composer" onSubmit={addCustom} style={{ marginTop: '1rem' }}>
            <input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder="Something else: Netflix, Spotify, a bank app…" />
            <button className="primary" disabled={!custom.trim()}>Add</button>
          </form>
          {error && <p className="error" style={{ marginTop: '.5rem' }}>{error}</p>}
        </div>

        {tips && (
          <div className="notice" style={{ background: 'var(--brand-soft)', color: 'var(--ink)' }}>
            <strong>Good to know</strong>
            <ul style={{ margin: '.5rem 0 0', paddingLeft: '1.1rem' }}>
              {tips.good_practice.map((t) => <li key={t} style={{ marginBottom: '.35rem' }}>{t}</li>)}
            </ul>
          </div>
        )}
      </div>

      {accounts.map((a) => {
        const p = a.platform ? byKey[a.platform] : undefined
        const finished = a.status === 'done' || a.status === 'not_needed'
        return (
          <div className="card" key={a.id} style={{ marginBottom: 0 }}>
            <div className="row spread">
              <div>
                <h3 style={{ margin: 0 }} className={finished ? 'done' : ''}>{a.name}</h3>
                {p && <span className="muted small">{p.covers}</span>}
              </div>
              <div className="row">
                <select value={a.status} onChange={(e) => update(a, { status: e.target.value as TaskStatus })} style={{ width: 'auto', borderRadius: 999 }}>
                  {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
                </select>
                <button className="ghost" onClick={() => api.deleteAccount(a.id).then(load)} aria-label={`Remove ${a.name}`}>Remove</button>
              </div>
            </div>

            <div className="grid two" style={{ marginTop: '1rem', alignItems: 'start' }}>
              <div className="stack">
                <div>
                  <label>What would the family like?</label>
                  <select value={a.action} onChange={(e) => update(a, { action: e.target.value as AccountAction })}>
                    {(Object.keys(ACTION_LABEL) as AccountAction[]).map((k) => <option key={k} value={k}>{ACTION_LABEL[k]}</option>)}
                  </select>
                </div>
                <div>
                  <label>Their username, email or profile link</label>
                  <input defaultValue={a.handle ?? ''} onBlur={(e) => e.target.value !== (a.handle ?? '') && update(a, { handle: e.target.value || null })} />
                </div>
                <div>
                  <label>Notes</label>
                  <input defaultValue={a.notes ?? ''} onBlur={(e) => e.target.value !== (a.notes ?? '') && update(a, { notes: e.target.value || null })} placeholder="Request sent Dec 2, case #…" />
                </div>
              </div>

              {p ? (
                <div className="small stack" style={{ background: 'var(--cream)', borderRadius: 14, padding: '1rem' }}>
                  <div><strong>What you can ask for</strong><ul style={{ margin: '.25rem 0 0', paddingLeft: '1.1rem' }}>{p.options.map((o) => <li key={o}>{o}</li>)}</ul></div>
                  <div><strong>Have ready</strong><ul style={{ margin: '.25rem 0 0', paddingLeft: '1.1rem' }}>{p.needs.map((o) => <li key={o}>{o}</li>)}</ul></div>
                  {p.tip && <p className="muted" style={{ margin: 0 }}>{p.tip}</p>}
                  <div className="row">
                    {p.links.map((l) => <a key={l.url} className="btn primary" href={l.url} target="_blank" rel="noreferrer">{l.label} ↗</a>)}
                  </div>
                </div>
              ) : (
                <div className="small muted" style={{ background: 'var(--cream)', borderRadius: 14, padding: '1rem' }}>
                  Most services have a "deceased account" or bereavement page in their help center. If it's a paid subscription, cancelling the card through the bank also stops it.
                </div>
              )}
            </div>
          </div>
        )
      })}

      {tips && (
        <div className="card">
          <h3>Finding the accounts you don't know about</h3>
          <ul className="muted" style={{ margin: 0, paddingLeft: '1.1rem' }}>
            {tips.find_more.map((t) => <li key={t} style={{ marginBottom: '.35rem' }}>{t}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}
