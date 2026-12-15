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
  templates: Record<string, { template: string; source: 'ai' | 'fallback' }>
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

export const OPS_TOKEN_KEY = 'sigrun_ops_token'
export const FAMILY_TOKEN_KEY = 'sigrun_family_token'

function store(key: string, value?: string | null): string | null {
  try {
    if (value === undefined) return localStorage.getItem(key)
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    /* storage unavailable */
  }
  return value ?? null
}
export const opsToken = (v?: string | null) => store(OPS_TOKEN_KEY, v)
export const familyToken = (v?: string | null) => store(FAMILY_TOKEN_KEY, v)

// Where the backend lives. Empty = same address (local dev through Vite's proxy).
// On Vercel, set VITE_API_URL to the Hugging Face Space, e.g. https://sigrunai-mp-sigrun.hf.space
const API_BASE = ((import.meta.env.VITE_API_URL as string | undefined) ?? '').replace(/\/$/, '')

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const token = opsToken()
  let res: Response
  try {
    res = await fetch(`${API_BASE}/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Operator-Token': token } : {}), ...(init?.headers ?? {}) },
    })
  } catch {
    throw new ApiError(0, "couldn't reach Sigrun's server. Check your connection, or try again in a minute.")
  }
  if (res.status === 401 && !path.startsWith('/auth') && window.location.pathname.startsWith('/ops')) {
    opsToken(null)
    window.location.assign(`/ops/login?next=${encodeURIComponent(window.location.pathname)}`)
  }
  if (!res.ok) {
    let msg = ''
    let isJson = false
    try {
      const body = await res.json()
      isJson = true
      if (typeof body.detail === 'string') msg = body.detail
      else if (body.detail) msg = JSON.stringify(body.detail)
    } catch {
      /* not json */
    }
    if (!isJson && !API_BASE && import.meta.env.PROD) {
      // The request reached the website host instead of the backend.
      msg = "this site isn't connected to Sigrun's server yet (VITE_API_URL isn't set on the website host)."
    }
    throw new ApiError(res.status, msg || res.statusText || `the server answered with error ${res.status}`)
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

// ---------------------------------------------------------------- concierge
export type TaskKind = 'find_service' | 'obituary' | 'notify' | 'tell_people' | 'visitation' | 'other'
export type CStatus = 'new' | 'needs_review' | 'awaiting_family' | 'in_progress' | 'waiting' | 'done' | 'cancelled'
export type RequestType = 'choose_option' | 'approve_text' | 'provide_info' | 'confirm'
export interface Option { label: string; detail?: string }
export interface TaskRequest {
  type: RequestType
  prompt: string
  options?: Option[]
  text?: string
  questions?: string[]
  at?: string
}
export interface TaskResponse {
  choice?: number
  text?: string
  answers?: string[]
  approved?: boolean
  comment?: string | null
  at?: string
}
export interface FamilyTask {
  id: number
  kind: TaskKind
  title: string
  summary?: string | null
  status: CStatus
  status_label: string
  due_date?: string | null
  request?: TaskRequest | null
  result?: string | null
  updated_at: string
}
export interface ChatMsg { id: number; role: 'family' | 'sigrun' | 'team' | 'notice'; from_team?: boolean; body: string; created_at: string; needs_attention?: boolean; channel?: string; task_id?: number | null }
export interface TimelineItem { id: number; text: string; actor: string; created_at: string; visible?: boolean; task_id?: number | null }
export interface FamilyPage {
  case: { deceased_name: string; preferred_name?: string | null; organizer_name: string; date_of_death?: string | null }
  channel: string
  tasks: FamilyTask[]
  chat: ChatMsg[]
  timeline: TimelineItem[]
  awaiting_reply: boolean
  ai_error: boolean
}
export interface ServicePlan {
  service_type: string
  service_label: string
  criteria: string[]
  questions: string[]
  search_links: LinkRef[]
  outreach: { subject: string; body: string }
  source: string
}
export interface OpsTask {
  id: number
  case_id: number
  kind: TaskKind
  title: string
  summary?: string | null
  status: CStatus
  due_date?: string | null
  data: Record<string, any> & {
    plan?: ServicePlan
    draft?: { text: string; source: string }
    options?: Option[]
    result?: string | null
    history?: { request: TaskRequest; response: TaskResponse }[]
  }
  request?: TaskRequest | null
  response?: TaskResponse | null
  created_at: string
  updated_at: string
}
export interface QueueTask { id: number; case_id: number; case_name: string; kind: TaskKind; title: string; status: CStatus; due_date?: string | null; updated_at: string }
export interface Queue {
  messages: { id: number; case_id: number; case_name: string; body: string; created_at: string }[]
  to_do: QueueTask[]
  with_family: QueueTask[]
  waiting: QueueTask[]
  cases: { id: number; deceased_name: string; organizer_name: string; open_tasks: number; needs_you: number; created_at: string }[]
}
export interface OpsCase {
  case: Case
  access: { token: string; link: string; channel: string; phone?: string | null }
  tasks: OpsTask[]
  chat: ChatMsg[]
  timeline: TimelineItem[]
  sms_mode: string
}
export interface AskBody { type: RequestType; prompt: string; options?: Option[]; text?: string; questions?: string[] }

export const concierge = {
  start: (b: Record<string, string | null>) => req<{ token: string }>('/family/start', json('POST', b)),
  page: (t: string) => req<FamilyPage>(`/family/${t}`),
  chat: (t: string, body: string) => req<FamilyPage>(`/family/${t}/chat`, json('POST', { body })),
  greet: (t: string) => req<FamilyPage>(`/family/${t}/greet`, json('POST')),
  retry: (t: string) => req<FamilyPage>(`/family/${t}/retry`, json('POST')),
  respond: (t: string, taskId: number, r: TaskResponse) => req<FamilyPage>(`/family/${t}/tasks/${taskId}/respond`, json('POST', r)),

  login: (password: string) => req<{ token: string }>('/auth/login', json('POST', { password })),
  queue: () => req<Queue>('/ops/queue'),
  aiCheck: () => req<{ ok: boolean; provider: string; model: string; seconds?: number; sample?: string | null; error?: string | null }>('/ops/ai-check'),
  case: (id: number) => req<OpsCase>(`/ops/cases/${id}/concierge`),
  setAccess: (id: number, a: { channel?: string; phone?: string }) => req<unknown>(`/ops/cases/${id}/access`, json('PATCH', a)),
  teamChat: (id: number, body: string) => req<OpsCase>(`/ops/cases/${id}/chat`, json('POST', { body })),
  seen: (id: number) => req<unknown>(`/ops/cases/${id}/chat/seen`, json('POST')),
  createTask: (id: number, t: { kind: TaskKind; title: string; summary?: string; due_date?: string; data?: Record<string, unknown> }) =>
    req<OpsTask>(`/ops/cases/${id}/tasks`, json('POST', t)),
  paperworkPlan: (id: number) => req<{ created: number }>(`/ops/cases/${id}/paperwork-plan`, json('POST')),
  updateTask: (tid: number, u: Partial<Pick<OpsTask, 'title' | 'summary' | 'status' | 'due_date'>> & { data?: Record<string, unknown>; result?: string; tell_family?: string }) =>
    req<OpsTask>(`/ops/tasks/${tid}`, json('PATCH', u)),
  ask: (tid: number, a: AskBody) => req<OpsTask>(`/ops/tasks/${tid}/ask`, json('POST', a)),
  draft: (tid: number) => req<OpsTask>(`/ops/tasks/${tid}/draft`, json('POST')),
  importContacts: (tid: number) => req<{ added: number; skipped: { name: string; reason: string }[] }>(`/ops/tasks/${tid}/import-contacts`, json('POST')),
}

export const KIND_LABEL: Record<TaskKind, string> = {
  find_service: 'Find a service', obituary: 'Obituary', notify: 'Paperwork', tell_people: 'Messages to people', visitation: 'Visitation', other: 'Other',
}
export const OPS_STATUS: Record<CStatus, string> = {
  new: 'New', needs_review: 'Your turn', awaiting_family: 'With family', in_progress: 'In progress', waiting: 'Waiting on others', done: 'Done', cancelled: 'Cancelled',
}

export function timeAgo(iso: string) {
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
  const s = (Date.now() - d.getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function niceDate(day?: string | null) {
  if (!day) return ''
  const d = new Date(day + 'T12:00')
  return isNaN(d.getTime()) ? day : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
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