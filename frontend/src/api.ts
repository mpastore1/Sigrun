// Typed client for the FastAPI backend. Types mirror backend/app/models.py.

export type Tier = 1 | 2 | 3
export type MessageKind = 'death_notice' | 'invitation'
export type MessageStatus = 'draft' | 'approved' | 'skipped' | 'sent' | 'failed'
export type Attending = 'yes' | 'no' | 'maybe'

export interface Case {
  id: number
  deceased_name: string
  preferred_name?: string | null
  date_of_death?: string | null
  organizer_name: string
  organizer_phone?: string | null
  about?: string | null
  created_at: string
}

export interface Contact {
  id: number
  case_id: number
  name: string
  phone?: string | null
  email?: string | null
  relationship?: string | null
  tier: Tier
  notes?: string | null
  called: boolean
  invite_token: string
}

export interface EventDetails {
  id?: number
  slug?: string
  title: string
  starts_at?: string | null
  ends_at?: string | null
  venue_name?: string | null
  address?: string | null
  livestream_url?: string | null
  obituary_url?: string | null
  details?: string | null
}

export interface Message {
  id: number
  kind: MessageKind
  body: string
  status: MessageStatus
  error?: string | null
  sent_at?: string | null
  contact: { id: number; name: string; phone?: string | null; tier: Tier; relationship?: string | null }
}

export interface RSVP {
  id: number
  name: string
  attending: Attending
  party_size: number
  note?: string | null
  contact_id?: number | null
  created_at: string
}

export type TaskStatus = 'todo' | 'in_progress' | 'done' | 'not_needed'
export type AccountAction = 'undecided' | 'memorialize' | 'close' | 'download_first' | 'leave'
export interface LinkRef { label: string; url: string }

export interface PaperworkStep {
  key: string
  title: string
  who: string
  summary: string
  details: string[]
  links: LinkRef[]
  status: TaskStatus
  notes?: string | null
}

export interface Estate {
  has_will?: string | null
  will_location?: string | null
  executor_name?: string | null
  executor_phone?: string | null
  owned_home?: string | null
  assets?: string | null
  debts?: string | null
  questions?: string | null
  lawyer_name?: string | null
  lawyer_email?: string | null
}

export interface Platform {
  key: string
  name: string
  covers: string
  options: string[]
  needs: string[]
  links: LinkRef[]
  tip?: string | null
}

export interface OnlineAccount {
  id: number
  platform?: string | null
  name: string
  handle?: string | null
  action: AccountAction
  status: TaskStatus
  notes?: string | null
}

export interface Summary {
  contacts: number
  by_tier: Record<string, number>
  inner_called: number
  inner_total: number
  messages: Record<MessageKind, Partial<Record<MessageStatus, number>>>
  has_event: boolean
  event_slug: string | null
  rsvp: { responses: number; attending_people: number; notes: number }
  paperwork_done: number
  paperwork_total: number
  accounts: { total: number; done: number }
}

export interface DraftResult {
  created: number
  skipped: { name: string; reason: string }[]
  templates: Record<string, { template: string; source: 'claude' | 'fallback' }>
}

export interface PublicEvent {
  event: EventDetails
  deceased_name: string
  preferred_name?: string | null
  family_contact: string
  guest: { name: string; responded: boolean } | null
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const body = await res.json()
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg)
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const api = {
  health: () => req<{ ok: boolean; sms_mode: string; ai: string }>('/health'),

  cases: () => req<Case[]>('/cases'),
  createCase: (c: Partial<Case>) => req<Case>('/cases', json('POST', c)),
  getCase: (id: number) => req<Case>(`/cases/${id}`),
  updateCase: (id: number, c: Partial<Case>) => req<Case>(`/cases/${id}`, json('PATCH', c)),
  summary: (id: number) => req<Summary>(`/cases/${id}/summary`),

  contacts: (id: number) => req<Contact[]>(`/cases/${id}/contacts`),
  addContact: (id: number, c: Partial<Contact>) => req<Contact>(`/cases/${id}/contacts`, json('POST', c)),
  importContacts: (id: number, csv: string) =>
    req<{ added: number; skipped: { name: string; reason: string }[] }>(
      `/cases/${id}/contacts/import`,
      json('POST', { csv }),
    ),
  updateContact: (cid: number, c: Partial<Contact>) => req<Contact>(`/contacts/${cid}`, json('PATCH', c)),
  deleteContact: (cid: number) => req<void>(`/contacts/${cid}`, json('DELETE')),

  event: (id: number) => req<EventDetails | null>(`/cases/${id}/event`),
  saveEvent: (id: number, e: EventDetails) => req<EventDetails>(`/cases/${id}/event`, json('PUT', e)),

  messages: (id: number) => req<Message[]>(`/cases/${id}/messages`),
  draft: (id: number, kind: MessageKind, tiers: Tier[], instructions?: string) =>
    req<DraftResult>(`/cases/${id}/drafts`, json('POST', { kind, tiers, instructions })),
  updateMessage: (mid: number, m: { body?: string; status?: MessageStatus }) =>
    req<Message>(`/messages/${mid}`, json('PATCH', m)),
  approveAll: (id: number, kind: MessageKind) =>
    req<{ approved: number }>(`/cases/${id}/messages/approve-all?kind=${kind}`, json('POST')),
  send: (id: number, kind: MessageKind) =>
    req<{ sent: number; failed: number; mode: string }>(`/cases/${id}/messages/send?kind=${kind}`, json('POST')),

  rsvps: (id: number) => req<RSVP[]>(`/cases/${id}/rsvps`),

  paperwork: (id: number) => req<PaperworkStep[]>(`/cases/${id}/paperwork`),
  updatePaperwork: (id: number, key: string, p: { status?: TaskStatus; notes?: string | null }) =>
    req<unknown>(`/cases/${id}/paperwork/${key}`, json('PATCH', p)),
  estate: (id: number) => req<Estate | null>(`/cases/${id}/estate`),
  saveEstate: (id: number, e: Estate) => req<Estate>(`/cases/${id}/estate`, json('PUT', e)),
  lawyerEmail: (id: number) =>
    req<{ to: string | null; subject: string; body: string; source: string }>(`/cases/${id}/estate/lawyer-email`, json('POST')),

  platforms: () => req<Platform[]>('/catalog/platforms'),
  tips: () => req<{ find_more: string[]; good_practice: string[] }>('/catalog/tips'),
  accounts: (id: number) => req<OnlineAccount[]>(`/cases/${id}/accounts`),
  addAccount: (id: number, a: { platform?: string; name?: string; handle?: string }) =>
    req<OnlineAccount>(`/cases/${id}/accounts`, json('POST', a)),
  updateAccount: (aid: number, a: Partial<OnlineAccount>) => req<OnlineAccount>(`/accounts/${aid}`, json('PATCH', a)),
  deleteAccount: (aid: number) => req<void>(`/accounts/${aid}`, json('DELETE')),

  publicEvent: (slug: string, t?: string | null) =>
    req<PublicEvent>(`/public/events/${slug}${t ? `?t=${encodeURIComponent(t)}` : ''}`),
  rsvp: (slug: string, body: { name: string; attending: Attending; party_size: number; note?: string; token?: string | null }) =>
    req<{ ok: boolean }>(`/public/events/${slug}/rsvp`, json('POST', body)),
}

export const TIER_LABEL: Record<Tier, string> = {
  1: 'Immediate family',
  2: 'Close friends & relatives',
  3: 'Wider circle',
}

export const TIER_HINT: Record<Tier, string> = {
  1: 'Someone should call them personally',
  2: 'A personal text from you',
  3: 'Colleagues, neighbours, community',
}

export function displayName(c: Pick<Case, 'deceased_name' | 'preferred_name'>) {
  return c.preferred_name || c.deceased_name
}

export function formatWhen(start?: string | null, end?: string | null) {
  if (!start) return ''
  const s = new Date(start)
  if (isNaN(s.getTime())) return start
  const day = s.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })
  const t = (d: Date) => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
  const e = end ? new Date(end) : null
  return e && !isNaN(e.getTime()) ? `${day}, ${t(s)} – ${t(e)}` : `${day}, ${t(s)}`
}

export const STATUS_LABEL: Record<TaskStatus, string> = {
  todo: 'To do',
  in_progress: 'In progress',
  done: 'Done',
  not_needed: 'Not needed',
}
