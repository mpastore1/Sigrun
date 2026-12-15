import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, TIER_HINT, TIER_LABEL, type Contact, type Tier } from '../../api'
import type { CaseCtx } from '../CaseView'

const TIERS: Tier[] = [1, 2, 3]
const SAMPLE = `Anne Tremblay, 416-555-0101, daughter, 1
Bob Lee, 416-555-0102, friend from church, 2
Carla Diaz, 647-555-0103, neighbour, 3`

export default function People({ c, refresh }: CaseCtx) {
  const [contacts, setContacts] = useState<Contact[]>([])
  const [form, setForm] = useState({ name: '', phone: '', relationship: '', tier: 2 as Tier })
  const [csv, setCsv] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api.contacts(c.id).then(setContacts)
    refresh()
  }, [c.id, refresh])
  useEffect(load, [load])

  async function add(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await api.addContact(c.id, { ...form, phone: form.phone || null, relationship: form.relationship || null })
      setForm({ name: '', phone: '', relationship: '', tier: form.tier })
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function doImport() {
    setError('')
    const r = await api.importContacts(c.id, csv)
    setMsg(
      `Added ${r.added}.` +
        (r.skipped.length ? ` Skipped: ${r.skipped.map((s) => `${s.name} (${s.reason})`).join(', ')}.` : ''),
    )
    setCsv('')
    load()
  }

  async function setTier(ct: Contact, tier: Tier) {
    await api.updateContact(ct.id, { tier })
    load()
  }

  async function remove(ct: Contact) {
    try {
      await api.deleteContact(ct.id)
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <div className="stack">
      <div className="grid two" style={{ alignItems: 'start' }}>
        <form className="card stack" onSubmit={add}>
          <h3>Add someone</h3>
          <div>
            <label>Name</label>
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <div style={{ flex: 1 }}>
              <label>Mobile</label>
              <input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </div>
            <div style={{ flex: 1 }}>
              <label>Relationship</label>
              <input value={form.relationship} onChange={(e) => setForm({ ...form, relationship: e.target.value })} placeholder="cousin, coworker…" />
            </div>
          </div>
          <div>
            <label>How close?</label>
            <select value={form.tier} onChange={(e) => setForm({ ...form, tier: Number(e.target.value) as Tier })}>
              {TIERS.map((t) => <option key={t} value={t}>{TIER_LABEL[t]}: {TIER_HINT[t]}</option>)}
            </select>
          </div>
          {error && <p className="error">{error}</p>}
          <button className="primary">Add</button>
        </form>

        <div className="card stack">
          <h3>Paste a list</h3>
          <p className="muted small">One person per line: name, phone, relationship, closeness (1 = immediate family, 2 = close, 3 = wider).</p>
          <textarea value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={SAMPLE} style={{ minHeight: 130 }} />
          <div className="row">
            <button type="button" onClick={doImport} disabled={!csv.trim()}>Import</button>
            {msg && <span className="muted small">{msg}</span>}
          </div>
        </div>
      </div>

      {TIERS.map((t) => {
        const group = contacts.filter((x) => x.tier === t)
        return (
          <div className="card" key={t}>
            <div className="row spread">
              <h3>{TIER_LABEL[t]} <span className="muted small">({group.length})</span></h3>
              <span className="muted small">{TIER_HINT[t]}</span>
            </div>
            {group.length === 0 ? (
              <p className="muted small">No one here yet.</p>
            ) : (
              <table>
                <thead><tr><th>Name</th><th>Mobile</th><th>Relationship</th><th>Group</th><th /></tr></thead>
                <tbody>
                  {group.map((ct) => (
                    <tr key={ct.id}>
                      <td>{ct.name}</td>
                      <td>{ct.phone || <span className="pill warn">no number</span>}</td>
                      <td className="muted">{ct.relationship}</td>
                      <td>
                        <select value={ct.tier} onChange={(e) => setTier(ct, Number(e.target.value) as Tier)}>
                          {TIERS.map((x) => <option key={x} value={x}>{TIER_LABEL[x]}</option>)}
                        </select>
                      </td>
                      <td><button className="ghost" onClick={() => remove(ct)} aria-label={`Remove ${ct.name}`}>Remove</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )
      })}
    </div>
  )
}
