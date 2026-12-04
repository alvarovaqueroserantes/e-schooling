'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useEffect, useState } from 'react'
import { actions, api, type Account, type Task } from '@/lib/api'
import { useTasks } from '@/lib/tasks'
import { useAction } from '@/components/Actions'
import { t } from '@/i18n'

const SECTIONS = [
  { href: '/today', key: 'nav.today' },
  { href: '/subjects', key: 'nav.subjects' },
  { href: '/together', key: 'nav.together' },
  { href: '/ask', key: 'nav.ask' },
  { href: '/children', key: 'nav.children' },
  { href: '/records', key: 'nav.records' },
] as const

/**
 * The common frame of the adult's screens.
 *
 * Four sections and nothing else. The temptation in a product like this is to
 * grow menus — settings, models, integrations — and that is exactly what makes
 * the inherited frontend read as a tool and not as the place where you prepare
 * your child's lessons. The technical side still exists, in its own panel, with
 * no link from here.
 */
export function Frame({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const path = usePathname()
  const [account, setAccount] = useState<Account | null>(null)

  useEffect(() => {
    api.me().then(setAccount).catch(() => router.replace('/sign-in'))
  }, [router])

  async function signOut() {
    await api.signOut().catch(() => {})
    router.replace('/sign-in')
  }

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-6 py-4">
          <Link
            href="/today"
            className="font-serif text-xl text-forest-deep transition-opacity hover:opacity-70"
          >
            {t('app.name')}
          </Link>

          {/* Wraps instead of overflowing: on a 375px phone the five
              sections do not fit on one line, and without this "Records" ran off
              the screen with no way of reaching it. */}
          <nav aria-label={t('nav.sections')} className="flex flex-wrap items-center gap-1 text-sm">
            {SECTIONS.map((s) => {
              const active = path === s.href || path.startsWith(`${s.href}/`)
              return (
                <Link
                  key={s.href}
                  href={s.href}
                  aria-current={active ? 'page' : undefined}
                  className={`rounded-soft px-3 py-1.5 transition-colors ${
                    active
                      ? 'bg-tint text-forest-deep'
                      : 'text-muted hover:bg-tint hover:text-forest'
                  }`}
                >
                  {t(s.key)}
                </Link>
              )
            })}
          </nav>

          <div className="ml-auto flex shrink-0 items-center gap-3 text-sm">
            <span className="hidden text-muted sm:inline">{account?.email}</span>
            <button
              type="button"
              onClick={signOut}
              className="rounded-soft px-3 py-1.5 text-forest transition-colors hover:bg-tint"
            >
              {t('common.signOut')}
            </button>
          </div>
        </div>
      </header>

      <InProgress />
      <main className="mx-auto max-w-5xl px-6 py-12">{children}</main>
    </div>
  )
}

/**
 * The strip showing what is being prepared right now.
 *
 * It lives in the frame and not on the screen that started the work because
 * these processes take minutes: whoever starts them goes elsewhere meanwhile,
 * and on coming back has to be able to see how they are going without hunting.
 *
 * It never blocks the screen and it is never a mute spinner: it says what it is
 * doing, how far along it is and, if it fails, why.
 */
function InProgress() {
  const { active, tasks } = useTasks()
  // A just-failed task is shown too: learning about the failure matters as much
  // as seeing the progress, and if only the active ones were shown the error
  // would vanish at the very instant it happened.
  const failed_tasks = tasks
    .filter((t) => t.state === 'failed')
    .slice(0, 1)
    .filter((t) => Date.now() - new Date(t.created).getTime() < 10 * 60 * 1000)

  const visible = [...active, ...failed_tasks]
  if (visible.length === 0) return null

  return (
    <div className="border-b border-line bg-tint/50">
      <div className="mx-auto max-w-5xl px-6 py-3" aria-live="polite">
        <ul className="space-y-2">
          {visible.map((t) => (
            <li key={t.id}>
              <Progress task={t} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function Progress({ task }: { task: Task }) {
  const failed_run = task.state === 'failed'
  const stopping = task.state === 'stopping'
  const percent = task.total ? Math.round((task.done / task.total) * 100) : 0
  const { run } = useAction()

  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm">
        <span className={failed_run ? 'text-danger' : 'text-forest-deep'}>
          {failed_run ? t('tasks.failedPrefix') : ''}
          {task.heading}
        </span>
        {!failed_run && task.total > 0 && (
          <span className="tabular text-muted">
            {t('tasks.ofTotal', { done: task.done, total: task.total })}
          </span>
        )}
        {task.state === 'queued' && (
          <span className="text-muted">{t('tasks.queued')}</span>
        )}
        {stopping && <span className="text-muted">{t('tasks.stopping')}</span>}
        {/* Only while there is something to stop. A button on a task that has
            already ended would be the `DELETE` this replaces: a control that
            claims to do something and does not. */}
        {!failed_run && !stopping && (
          <button
            type="button"
            onClick={() => run(() => actions.stopTask(task.id))}
            className="text-xs text-muted underline underline-offset-4 hover:text-forest"
          >
            {t('tasks.stop')}
          </button>
        )}
      </div>

      {!failed_run && (
        <div
          className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-line"
          role="progressbar"
          aria-valuenow={task.done}
          aria-valuemin={0}
          aria-valuemax={task.total || 1}
          aria-label={task.heading}
        >
          {/* With no known total no percentage is faked: the bar is left at
              zero rather than inventing progress nobody measured. */}
          <div
            className="h-full rounded-full bg-forest transition-[width] duration-500"
            style={{ width: `${percent}%` }}
          />
        </div>
      )}

      {(task.error || task.message) && (
        <p className={`mt-1.5 text-xs leading-relaxed ${failed_run ? 'text-danger' : 'text-muted'}`}>
          {task.error || task.message}
        </p>
      )}

      {/* Said once it has been asked for, not before: it is the answer to
          "why is it still going?", and nobody asks that until they press it. */}
      {stopping && (
        <p className="mt-1 text-xs leading-relaxed text-muted">
          {t('tasks.stoppingWhy')}
        </p>
      )}
    </div>
  )
}

/** Screen header: title, one explaining line, and breadcrumbs if needed. */
export function PageHeader({
  heading,
  description,
  back,
}: {
  heading: string
  description?: string
  back?: { href: string; text: string }
}) {
  return (
    <div className="mb-10">
      {back && (
        <Link
          href={back.href}
          className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-forest"
        >
          <span aria-hidden="true">←</span> {back.text}
        </Link>
      )}
      <h1 className="text-4xl">{heading}</h1>
      {description && (
        <p className="mt-3 max-w-2xl leading-relaxed text-muted">{description}</p>
      )}
    </div>
  )
}

/**
 * The states that are not "there is data".
 *
 * They are gathered here so no screen is left with a mute spinner: the
 * `aria-live` makes a screen reader announce the change, which otherwise goes
 * completely unnoticed.
 */
export function State({
  loading,
  error,
  empty,
  children,
}: {
  loading: boolean
  error: string | null
  empty?: React.ReactNode
  children?: React.ReactNode
}) {
  if (loading) {
    return (
      <p aria-live="polite" className="text-muted">
        {t('common.loading')}
      </p>
    )
  }
  if (error) {
    return (
      <div role="alert" className="rounded-card border border-danger/40 bg-surface p-6">
        <h2 className="text-lg text-danger">{t('common.cannotLoad')}</h2>
        <p className="mt-2 leading-relaxed text-muted">{error}</p>
      </div>
    )
  }
  if (empty) return <>{empty}</>
  return <>{children}</>
}

/** A written empty state. Never a blank screen. */
export function Empty({ heading, children }: { heading: string; children: React.ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-line p-8">
      <h2 className="text-xl">{heading}</h2>
      <div className="mt-3 max-w-lg leading-relaxed text-muted">{children}</div>
    </div>
  )
}
