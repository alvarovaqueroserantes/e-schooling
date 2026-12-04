/**
 * Client for the eSchooling BFF.
 *
 * The browser talks only to this service. The Open Notebook API stays behind it,
 * on the internal network: its authentication is a shared password in plain text
 * that cannot reach a family's browser.
 *
 * `credentials: 'include'` on every call because the session travels in an
 * httpOnly cookie, not in a token the page's JavaScript could read.
 */

import { t } from '@/i18n'

/**
 * Where the BFF is, fixed when the product is built: `NEXT_PUBLIC_*` is inlined
 * by `next build`, so changing it afterwards changes nothing.
 *
 * The literal `same-origin` means these pages and the BFF share one origin, as
 * behind the Cloudflare edge, which routes `/api/*` and `/learn/*` to the BFF.
 * Every call is then a relative `/api/...` and the session cookie is first-party.
 * Any other value is the BFF's own address, as on the laptop.
 */
const CONFIGURED = process.env.NEXT_PUBLIC_ESCHOOLING_API ?? 'http://localhost:5056'
const BASE = CONFIGURED === 'same-origin' ? '' : CONFIGURED

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      credentials: 'include',
      // An upload is `FormData`, and the browser has to set the multipart
      // boundary itself. Declaring JSON here would make every upload a 422 with
      // nothing on screen to explain why.
      headers: {
        ...(init?.body instanceof FormData
          ? {}
          : { 'Content-Type': 'application/json' }),
        ...init?.headers,
      },
    })
  } catch {
    throw new ApiError(0, t('common.noConnection'))
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new ApiError(res.status, body?.detail ?? t('common.somethingWrong'))
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

/**
 * The course drawn on one page, as an object URL for an `<img>`.
 *
 * Fetched rather than pointed at directly: the API is a different origin and the
 * session cookie is `SameSite=Lax`, so a plain `<img src>` would arrive without
 * it and come back 401 with nothing on screen to say why.
 *
 * And an `<img>` rather than the markup inlined into the page — the drawing is
 * ours and every string in it is escaped where it is written, but putting
 * server-sent markup into the DOM is the door ADR 002 keeps shut, and an image
 * gets the same picture without opening it.
 *
 * The caller owns the URL and has to `URL.revokeObjectURL` it.
 */
async function blobUrl(path: string): Promise<string> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { credentials: 'include' })
  } catch {
    throw new ApiError(0, t('common.noConnection'))
  }
  if (!res.ok) throw new ApiError(res.status, t('common.somethingWrong'))
  return URL.createObjectURL(await res.blob())
}

/**
 * Sends one upload and reports how much of it has gone, from 0 to 1.
 *
 * `XMLHttpRequest` and not `fetch`, because `fetch` reports no upload progress
 * in browsers, and a ninety-megabyte recording with no progress looks exactly
 * like a hang.
 */
function upload<T>(
  path: string,
  body: FormData,
  onProgress?: (sent: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${BASE}${path}`)
    xhr.withCredentials = true
    xhr.responseType = 'json'
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as T)
        return
      }
      const detail: unknown = (xhr.response as { detail?: unknown } | null)?.detail
      reject(
        new ApiError(
          xhr.status,
          typeof detail === 'string' ? detail : t('common.somethingWrong'),
        ),
      )
    }
    // No answer at all: the connection closed first. Behind the edge that is
    // what a body too big for it looks like, which is why sizes are checked
    // before anything is sent.
    xhr.onerror = () => reject(new ApiError(0, t('subject.uploadCut')))
    xhr.send(body)
  })
}

export type Account = { email: string; id: string }

/** What the BFF says before anybody signs in. */
export type AuthConfig = {
  /** Whether "Create one" is offered at all. */
  signup_open: boolean
  /** The hard cap on one file on this installation, or null when it has none. */
  max_upload_mb: number | null
  /** The most one document may weigh, in MB, the hard cap already applied. */
  max_document_mb: number
  /** The same for a recording. */
  max_recording_mb: number
}

export const api = {
  config: () => request<AuthConfig>('/api/auth/config'),

  signIn: (email: string, password: string) =>
    request<Account>('/api/auth/sign-in', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  /**
   * Creates the account and does not sign in: the product signs in right after.
   *
   * The BFF answers a taken email exactly like a new one, so that sign-up does
   * not tell anyone who is registered; a session on only one of the two answers
   * would say it anyway.
   */
  register: (email: string, password: string) =>
    request<{ email: string }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  signOut: () => request<void>('/api/auth/sign-out', { method: 'POST' }),

  me: () => request<Account>('/api/auth/me'),
}

/* ------------------------------------------------------------------ product
 *
 * The vocabulary of these types is the product's, not Open Notebook's: the BFF
 * already translated `notebook` into subject and `source` into material. Not one
 * word of the inherited project is left here, and that is the proof the
 * translation happens in a single place.
 */

export type Child = {
  id: string
  name: string
  age: number
  description: string | null
  language: string | null
  interests: string[]
  /** How this child is asked to show what they understood. */
  assessment: 'quiz' | 'narration' | 'both'
  has_access: boolean
  link: string | null
  /** Only on `GET /api/children`: what a delete would take with it. */
  subjects?: number
  materials?: number
}

export type SubjectSummary = {
  id: string
  name: string
  student: { id: string; name: string; assessment: 'quiz' | 'narration' | 'both' }
  /** Other subjects using the same material. */
  shared_with: { id: string; name: string; student: string }[]
  weeks: number
  weeks_planned: number | null
  materials: number
  /** The folder this subject reads material from, relative to the root. */
  folder: string | null
  /** Whether it is being looked at on its own. */
  watching: boolean
  /** When it was last looked at — null means never, not “nothing came in”. */
  folder_scanned: string | null
  approved_count: number
  with_guide: number
  ready: number
  /** Weeks somebody actually marked as taught. Not the same as prepared. */
  taught: number
  first_pending: { number: number; objective: string } | null
  schedule: Schedule
  source_fit_report: SourceFitObjective[]
  source_fit_gaps: string[]
  source_fit_reading: string[]
  source_fit_checked_at: string | null
}

export type SourceFitObjective = {
  id: number
  objective: string
  status: 'supported' | 'partial' | 'unsupported'
  source_id: string | null
  source_title: string | null
  mark: string | null
  quote: string | null
  explanation: string
  reading_level?: 'likely_accessible' | 'may_need_support' | 'unknown'
  reading_explanation?: string
}

export type SpacedReview = {
  interval_days: 7 | 14 | 28
  next_due_at: string
  due: boolean
  last_reviewed_at: string | null
  last_outcome: 'independent' | 'prompted' | 'not_yet' | null
}

/**
 * How fast this subject is really being taught, and where that lands.
 *
 * `null` on the whole object until there is enough taught to measure. That is
 * deliberate: a finish date drawn through two sessions is a guess wearing the
 * clothes of a measurement, so the screen has to say it does not know yet.
 */
export type Pace = {
  weeks_taught: number
  calendar_weeks: number
  /** Curriculum weeks per calendar week. */
  rate: number
  /** The last day worked in the week it would be finished. */
  finishing: string | null
}

/**
 * A subject's calendar.
 *
 * There is no due date per week anywhere in here, on purpose. A week is due
 * when the one before it has been taught, so a family cannot fall behind a
 * plan — there is no plan with dates in it to fall behind.
 */
export type Schedule = {
  /** Weekdays it is worked, 1 Monday to 7 Sunday. Empty means "whenever". */
  days: number[]
  starts_on: string | null
  on_today: boolean
  /** The name of the break today falls in, if it falls in one. */
  resting: string | null
  next_on: string | null
  /** The first week nobody has taught. `ready` says whether its material exists. */
  due: { number: number; objective: string | null; ready: boolean } | null
  taught: number
  remaining: number
  pace: Pace | null
}

/**
 * Children who could sit down together, and around what.
 *
 * Two children can be taught together when their subjects share a notebook,
 * which is the arrangement the family set up on purpose. Offering material one
 * of them cannot reach would be offering a session that cannot happen.
 */
export type SharedMaterial = {
  notebook: string
  name: string | null
  children: { id: string; name: string | null; age: number | null }[]
  subjects: { id: string; name: string | null }[]
  materials: number
}

/** One sitting: one material, several children, different expectations. */
export type FamilyLesson = {
  id: string
  source: string
  material: string | null
  children: { id: string; name: string | null; age: number | null }[]
  created: string
  has_guide: boolean
  /** Whether anybody has recorded this sitting as taught. */
  taught: boolean
}

export type FamilyLessonDetail = FamilyLesson & {
  guide: Document | null
  sessions: Session[]
}

/**
 * What the material already loaded could be taught as.
 *
 * `tightness` is the mean similarity of a group's members to its own centre. It
 * is shown rather than hidden because it is the number that says whether this is
 * a subject or a pile, and hiding it would be asking the family to take it on
 * trust.
 */
export type SuggestedSubject = {
  name: string | null
  size: number
  tightness: number
  examples: string[]
}

export type MaterialSuggestions = {
  id: string
  name: string | null
  materials: number
  /** When it was last looked at. Null when it never has been. */
  asked_on: string | null
  groups: SuggestedSubject[]
}

export type MaterialQuality = {
  ideas: number
  anchored: number
  unsupported: number
  disputed: number
  /** Weeks whose material still reads as the old Spanish. */
  spanish: number
  weeks: { week: number; subject: string | null; complaints: string[] }[]
  to_look_at: { week: number; subject: string | null; complaints: string[] }[]
}

/** A stretch of days the family is not teaching. Shared by every child. */
export type TeachingBreak = {
  id: string
  name: string
  starts_on: string
  ends_on: string
}

export type PendingWeek = {
  subject: string
  subject_id: string
  student: string
  number: number
  objective: string
}

export type Today = {
  children: (Child & { subjects: SubjectSummary[] })[]
  /** The adult's review queue: weeks waiting to be approved. */
  pending: PendingWeek[]
  /** The child's morning: what is worked today, and which week is next. */
  on_today: {
    subject: string
    subject_id: string
    student: string
    student_id: string
    number: number
    objective: string | null
    ready: boolean
  }[]
  /** Named, so a day off says “Christmas” instead of going blank. */
  resting: string | null
  date: string
}

export type Material = {
  heading: string | null
  /** What it is, which decides how a position inside it is written and opened:
   *  a minute for a video, a page for a document. Absent on material loaded
   *  before the source recorded its own kind. */
  kind?: 'video' | 'document'
  url?: string | null
  video_id?: string | null
  /** Where this service serves the file from, for a document it keeps. */
  file_url?: string | null
  /** The document's own name, which is what the family called the file. */
  name?: string | null
  author?: string
  publisher?: string
  date?: string
  reading_level?: 'likely_accessible' | 'may_need_support' | 'unknown' | null
  reading_explanation?: string | null
  family_notes?: boolean
  book_title?: string
  edition?: string
}

/** One of the units a course is divided into: a handful of weeks with one idea. */
export type CourseUnit = {
  position: number
  title: string | null
  idea: string | null
}

export type WeekSummary = {
  number: number
  objective: string | null
  rationale: string | null
  approved: boolean
  material: Material
  has: {
    guide: boolean
    story: boolean
    quiz: boolean
    narration: boolean
    debate: boolean
    activity: boolean
  }
  /** The unit this week belongs to. Null on plans made before units existed. */
  unit: CourseUnit | null
  /** Earlier weeks this one builds on, declared by the sequencer. */
  builds_on: number[]
  /**
   * Of those, the ones nobody has taught yet.
   *
   * Information, never a block: the plan is a suggestion and a family may take
   * it in whatever order suits them. Nothing here refuses anything.
   */
  waiting_on: number[]
  review: SpacedReview | null
  source_fit: Pick<SourceFitObjective, 'status' | 'mark' | 'quote' | 'explanation'> | null
}

export type Subject = SubjectSummary & {
  syllabus: WeekSummary[]
  units: CourseUnit[]
}

/** A piece of guide already classified by the server: never raw Markdown. */
export type Block =
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'paragraph'; text: string; reliability: Reliability | null }
  | { kind: 'bullet'; text: string; reliability: Reliability | null }
  | { kind: 'aside'; text: string }
  | {
      kind: 'quote'
      text: string
      /** What the reader sees: “12:34”, “p. 47”, “ch. 3”, or the heading. */
      mark: string
      /** Which of those it is. Null when the mark could not be read at all. */
      position: 'time' | 'page' | 'chapter' | 'section' | 'paragraph' | null
      /** What it came from. A video and a recording share `time` and differ. */
      source: 'video' | 'document' | 'book' | 'page' | 'recording' | null
      // Both null unless the position is that kind. They were typed as
      // non-null when a video was the only source there was, and the BFF has
      // been sending null for pages ever since.
      seconds: number | null
      page: number | null
      similarity: number
      link: string | null
    }
  | { kind: 'unsupported'; text: string; similarity: number }
  | { kind: 'table'; header: string[]; rows: string[][] }

export type Reliability = { level: 'verified' | 'disputed'; nuance: string | null }

export type Document = {
  heading: string
  content: string
  created: string
  blocks: Block[]
}

/** One "this got done": marked by the child, or recorded by the adult. */
export type Session = {
  id: string
  /**
   * Null when it belongs to no planned week: a museum, a book on the sofa, or a
   * sitting with a sibling around material only the sibling has in their
   * syllabus. The child was taught either way.
   */
  week: string | null
  /** What it was about, which is how a week-less session still says something. */
  source: string | null
  /** The family sitting it came out of, if it came out of one. */
  together: string | null
  student: string
  happened_on: string
  minutes: number | null
  parts: string[]
  logged_by: 'child' | 'adult'
  note: string | null
}

export type Week = {
  subject: { id: string; name: string }
  student: { id: string; name: string; assessment: 'quiz' | 'narration' | 'both' }
  number: number
  objective: string | null
  rationale: string | null
  approved: boolean
  material: Material
  source_fit: Pick<SourceFitObjective, 'status' | 'mark' | 'quote' | 'explanation'> | null
  review: SpacedReview | null
  guide: Document | null
  story: Document | null
  quiz: Document | null
  narration: Document | null
  /** Two sides of something the guide marked as genuinely open. */
  debate: Document | null
  /** Something to do with the hands, out of what is already in the house. */
  activity: Document | null
  /** What actually happened. Empty until somebody says so — never inferred. */
  sessions: Session[]
}

/**
 * The identifier exactly as it came in the path.
 *
 * Next hands dynamic segments over still percent-encoded, and RecordIDs carry a
 * colon: `curriculum_unit%3Aabc`. Passed to the client like that,
 * `encodeURIComponent` encodes the `%` again and the server receives `%253A`,
 * which is not a valid identifier. Decoding here is harmless even if Next
 * changes its mind: a RecordID never contains `%`, so decoding an already
 * decoded one leaves it alone.
 */
export function idFromPath(value: string): string {
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

export const product = {
  today: () => request<Today>('/api/today'),
  children: () => request<Child[]>('/api/children'),
  subjects: () => request<SubjectSummary[]>('/api/subjects'),
  subject: (id: string) => request<Subject>(`/api/subjects/${encodeURIComponent(id)}`),
  brief: (id: string) =>
    request<LearningBrief>(`/api/subjects/${encodeURIComponent(id)}/brief`),
  week: (id: string, number: number) =>
    request<Week>(`/api/subjects/${encodeURIComponent(id)}/week/${number}`),
  records: (studentId: string) =>
    request<{ markdown: string; blocks: Block[] }>(
      `/api/records/${encodeURIComponent(studentId)}`,
    ),
  breaks: () => request<TeachingBreak[]>('/api/breaks'),
  suggestions: () => request<MaterialSuggestions[]>('/api/suggestions'),

  /**
   * How the material measures up, and what is worth a second look.
   *
   * Every check behind this is a failure this codebase has actually had, so the
   * list is meant to be short and usually empty — a report that always says
   * something is a report nobody reads.
   */
  quality: (unitId?: string) =>
    request<MaterialQuality>(
      `/api/quality${unitId ? `?unit=${encodeURIComponent(unitId)}` : ''}`,
    ),
  /** The week on one page, for the table. Opened, not parsed. */
  sessionSheet: (id: string, number: number) =>
    blobUrl(`/api/subjects/${encodeURIComponent(id)}/week/${number}/sheet`),
  /** This week's cards, with the earlier weeks that come back with them. */
  /** What this week's guide left open, to choose a debate from. */
  disputed: (id: string, number: number) =>
    request<{ claim: string; reason: string }[]>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/disputed`,
    ),
  reviewDeck: (id: string, number: number) =>
    blobUrl(`/api/subjects/${encodeURIComponent(id)}/week/${number}/review`),
  /** The subject's dated events, once they have been gathered. */
  timeline: (id: string) =>
    blobUrl(`/api/subjects/${encodeURIComponent(id)}/timeline`),
  subjectMap: (id: string) =>
    blobUrl(`/api/subjects/${encodeURIComponent(id)}/map`),
  together: () => request<{ shared: SharedMaterial[] }>('/api/together'),
  sharedMaterials: (notebookId: string) =>
    request<{ id: string; title: string | null }[]>(
      `/api/together/${encodeURIComponent(notebookId)}/materials`,
    ),
  familyLessons: () => request<FamilyLesson[]>('/api/together/lessons'),
  familyLesson: (id: string) =>
    request<FamilyLessonDetail>(`/api/together/lessons/${encodeURIComponent(id)}`),
}

/* ----------------------------------------------------------------- actions */

/**
 * What a subject is for, agreed with the parent before the plan (ADR 038).
 * Empty strings and lists until each step has happened.
 */
export type LearningBrief = {
  goal: string
  reason: string
  questions: string[]
  answers: string[]
  brief: string
}

export type Task = {
  id: string
  kind: string
  heading: string
  /**
   * `stopping` is its own state and not a flavour of running, because it is a
   * different promise: the step in flight finishes first, and the screen has to
   * say that rather than look like it already stopped.
   */
  state: 'queued' | 'running' | 'stopping' | 'finished' | 'failed' | 'stopped'
  done: number
  total: number
  message: string | null
  error: string | null
  objective: string | null
  created: string
}

export type NewChild = {
  name: string
  age: number
  description?: string
  language?: string
  interests?: string[]
  assessment?: 'quiz' | 'narration' | 'both'
}

export type NewSubject = {
  student: string
  name: string
  weeks: number
  /** Id of another subject whose material is reused instead of starting fresh. */
  material_of?: string
}

export const actions = {
  createChild: (data: NewChild) =>
    request<Child>('/api/children', { method: 'POST', body: JSON.stringify(data) }),

  createSubject: (data: NewSubject) =>
    request<SubjectSummary>('/api/subjects', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  addMaterial: (id: string, urls: string[]) =>
    request<{ task: string }>(`/api/subjects/${encodeURIComponent(id)}/material`, {
      method: 'POST',
      body: JSON.stringify({ urls }),
    }),

  askConsultant: (id: string, goal: string, reason: string) =>
    request<{ task: string }>(`/api/subjects/${encodeURIComponent(id)}/brief/goal`, {
      method: 'POST',
      body: JSON.stringify({ goal, reason: reason || null }),
    }),

  answerConsultant: (id: string, answers: string[]) =>
    request<{ task: string }>(`/api/subjects/${encodeURIComponent(id)}/brief/answers`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    }),

  editBrief: (id: string, brief: string) =>
    request<LearningBrief>(`/api/subjects/${encodeURIComponent(id)}/brief`, {
      method: 'PUT',
      body: JSON.stringify({ brief }),
    }),

  sequence: (id: string) =>
    request<{ task: string }>(`/api/subjects/${encodeURIComponent(id)}/syllabus`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  logSession: (
    id: string,
    number: number,
    data: { minutes?: number; happened_on?: string; note?: string },
  ) =>
    request<Session>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/session`,
      { method: 'POST', body: JSON.stringify(data) },
    ),

  amendSession: (sessionId: string, data: { minutes?: number | null }) =>
    request<Session>(`/api/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),

  forgetSession: (sessionId: string) =>
    request<void>(`/api/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
    }),

  /** One material, several children. The guide takes a couple of minutes. */
  createFamilyLesson: (data: {
    source: string
    children: string[]
    objective?: string
  }) =>
    request<{ task: string; lesson: string }>('/api/together/lessons', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /** One sitting, one action, one session per child. */
  recordFamilyLesson: (
    lessonId: string,
    data: { minutes?: number; happened_on?: string; note?: string },
  ) =>
    request<{ sessions: Session[] }>(
      `/api/together/lessons/${encodeURIComponent(lessonId)}/session`,
      { method: 'POST', body: JSON.stringify(data) },
    ),

  /**
   * Reads one of the week's materials aloud.
   *
   * About a minute of work per story, on the CPU — the big model on the GPU is
   * not disturbed. Needs the audio extra installed on the server; without it
   * the task fails saying so.
   */
  /**
   * Two sides of a claim the guide already marked as disputed.
   *
   * `claim` is the adult's choice from `product.disputed`. Which one deserves a
   * debate is a judgement no pattern could make — it was tried and measured —
   * so it is not defaulted away silently: left out, it argues the first.
   */
  /**
   * Something to do with the hands.
   *
   * The step that checks it against the safe list may refuse, and then nothing
   * is saved — an activity is not worth having if nobody checked it.
   */
  activity: (id: string, number: number) =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/activity`,
      { method: 'POST', body: JSON.stringify({}) },
    ),

  debate: (id: string, number: number, claim?: string) =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/debate`,
      { method: 'POST', body: JSON.stringify({ claim }) },
    ),

  readAloud: (id: string, number: number, part = 'story') =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/audio`,
      { method: 'POST', body: JSON.stringify({ part }) },
    ),

  /**
   * Reads every source of the subject for dates. A minute or two.
   *
   * Only dates the source actually says survive; the rest are dropped and
   * counted on the page.
   */
  buildTimeline: (id: string) =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/timeline`,
      { method: 'POST', body: JSON.stringify({}) },
    ),

  /** Looks again at what the material could become. Takes about a minute. */
  suggestSubjects: (notebookId: string, groups?: number) =>
    request<{ task: string }>(
      `/api/suggestions/${encodeURIComponent(notebookId)}`,
      { method: 'POST', body: JSON.stringify({ groups }) },
    ),

  addBreak: (data: { name: string; starts_on: string; ends_on: string }) =>
    request<TeachingBreak>('/api/breaks', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  forgetBreak: (breakId: string) =>
    request<void>(`/api/breaks/${encodeURIComponent(breakId)}`, {
      method: 'DELETE',
    }),

  /** Which days a subject is worked. An empty list means "whenever we open it". */
  setRhythm: (id: string, data: { days?: number[]; starts_on?: string | null }) =>
    request<{ days: number[]; starts_on: string | null }>(
      `/api/subjects/${encodeURIComponent(id)}/rhythm`,
      { method: 'PUT', body: JSON.stringify(data) },
    ),

  /** Whether a password reset link still works. No session needed, obviously. */
  resetValid: (token: string) =>
    request<{ valid: boolean }>(`/api/auth/reset/${encodeURIComponent(token)}`),

  /** Uses up the link and sets the new password. Closes every session. */
  resetPassword: (token: string, password: string) =>
    request<{ ok: boolean; sessions_closed: number }>('/api/auth/reset', {
      method: 'POST',
      body: JSON.stringify({ token, password }),
    }),

  /** The folders on this machine the adult may read material from. */
  folders: () =>
    request<{ root: string | null; folders: string[]; missing?: boolean }>(
      '/api/folders',
    ),

  /**
   * Reads a folder of material into a subject. Safe to run again: a file
   * already read is recognised by its contents, so only what is new is loaded.
   */
  addFolder: (id: string, path: string, download = false, watch = true) =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/folder`,
      { method: 'POST', body: JSON.stringify({ path, download, watch }) },
    ),

  /** Keeps looking at the subject's folder, or stops. */
  watchFolder: (id: string, on: boolean) =>
    request<{ watching: boolean; folder: string | null }>(
      `/api/subjects/${encodeURIComponent(id)}/folder/watch`,
      { method: 'POST', body: JSON.stringify({ on }) },
    ),

  /**
   * One document or recording, uploaded rather than pasted: one file per request.
   *
   * One per request because the Cloudflare edge cuts any body over 100 MB by
   * closing the connection, with no answer to explain it; several files sent
   * together crossed that line long before any one of them did. It also gives
   * each file its own progress and its own answer.
   *
   * `FormData` and no `Content-Type`: the browser has to set the multipart
   * boundary itself, and naming the header by hand is how that breaks.
   */
  addDocument: (id: string, file: File, onProgress?: (sent: number) => void) => {
    const body = new FormData()
    body.append('files', file)
    return upload<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/documents`,
      body,
      onProgress,
    )
  },

  approve: (id: string, number: number, approved: boolean) =>
    request<{ number: number; approved: boolean }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/approve`,
      { method: 'POST', body: JSON.stringify({ approved }) },
    ),

  recordReview: (
    id: string,
    number: number,
    outcome: 'independent' | 'prompted' | 'not_yet',
  ) =>
    request<{ number: number; review: SpacedReview }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/review`,
      { method: 'POST', body: JSON.stringify({ outcome }) },
    ),

  generateWeek: (id: string, number: number, redo = false) =>
    request<{ task: string }>(
      `/api/subjects/${encodeURIComponent(id)}/week/${number}/material`,
      { method: 'POST', body: JSON.stringify({ redo }) },
    ),

  tasks: () => request<Task[]>('/api/tasks'),

  /**
   * Asks a task to stop. It does not remove it, and for a running one it does
   * not stop it now — the step already in flight finishes first, which is why
   * this is a POST to `/stop` and not a `DELETE`.
   */
  stopTask: (taskId: string) =>
    request<{ stopping: boolean; state?: string; why?: string }>(
      `/api/tasks/${encodeURIComponent(taskId)}/stop`,
      { method: 'POST', body: JSON.stringify({}) },
    ),

  grantAccess: (studentId: string) =>
    request<{ link: string }>(`/api/children/${encodeURIComponent(studentId)}/access`, {
      method: 'POST',
    }),

  revokeAccess: (studentId: string) =>
    request<{ revoked: boolean }>(`/api/children/${encodeURIComponent(studentId)}/access`, {
      method: 'DELETE',
    }),

  deleteChild: (studentId: string, withMaterial = false) =>
    request<{
      deleted: string
      subjects: number
      weeks: number
      cards: number
      materials: number
    }>(
      `/api/children/${encodeURIComponent(studentId)}?material=${withMaterial}`,
      { method: 'DELETE' },
    ),
}

/* ---------------------------------------------------------------- ask */

/** A piece of answer: plain text, or a reference to a passage. */
export type Part = { t: 'text'; v: string } | { t: 'source'; n: number }

export type CitedSource = {
  n: number
  heading: string | null
  text: string
  mark: string | null
  similarity: number
  link: string | null
}

export type Answer = {
  question: string
  blocks: { kind: 'paragraph'; parts: Part[] }[]
  sources: CitedSource[]
  /** What was searched with. It is shown: it explains why this came back. */
  search_terms: string[]
  /** Citation numbers the model invented, removed from the text. */
  invented: number[]
}

export const questions = {
  ask: (text: string, subject?: string) =>
    request<Answer>('/api/ask', {
      method: 'POST',
      body: JSON.stringify({ text, subject: subject ?? null }),
    }),
}
