'use client'

import Link from 'next/link'
import { Breaks } from '@/components/Calendar'
import {State,PageHeader,Empty } from '@/components/Frame'
import { product, type SubjectSummary } from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t, type Key } from '@/i18n'

/**
 * The front page: the screen that gets opened out of habit.
 *
 * It used to show only what was waiting for the adult to approve, which is a
 * to-do list wearing the name of a morning. It can do better now: sessions are
 * recorded, so it knows which week nobody has taught, and subjects carry the
 * days they are worked, so it knows which of them are on at all.
 *
 * What it still refuses to say is that anything is late. A week becomes due
 * when the one before it is done, never on a date — so there is no plan here to
 * fall behind, which is the whole reason `schedule.py` exists.
 */
export default function Today() {
  const { version } = useTasks()
  const { data, error, loading, reload } = useData(() => product.today(), [version])

  return (
    <>
      <PageHeader
        heading={t('today.title')}
        description={t('today.subtitle')}
      />

      <State
        loading={loading}
        error={error}
        empty={
          !loading && !error && data?.children.length === 0 ? (
            <Empty heading={t('today.emptyTitle')}>
              {t('today.emptyText')}
            </Empty>
          ) : null
        }
      >
        {data && (
          <div className="space-y-12">
            <section aria-labelledby="on-today">
              <h2 id="on-today" className="text-xl">
                {t('today.onTitle')}
              </h2>
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
                {t('today.onText')}
              </p>
              {data.resting ? (
                <p className="mt-4 rounded-card border border-line bg-tint px-5 py-4 leading-relaxed">
                  {t('today.resting', { name: data.resting })}
                </p>
              ) : data.on_today.length === 0 ? (
                <p className="mt-4 max-w-lg leading-relaxed text-muted">
                  {t('today.onEmpty')}
                </p>
              ) : (
                <ul className="mt-4 divide-y divide-line rounded-card border border-line bg-surface">
                  {data.on_today.map((d) => (
                    <li key={`${d.subject_id}-${d.number}`}>
                      <Link
                        href={`/subjects/${encodeURIComponent(d.subject_id)}/week/${d.number}`}
                        className="block px-5 py-4 transition-colors hover:bg-tint"
                      >
                        <span className="text-sm text-muted">
                          {d.subject} · {d.student} ·{' '}
                          <span className="tabular">
                            {t('today.weekLabel', { n: d.number })}
                          </span>
                        </span>
                        {d.objective && (
                          <p className="mt-1 leading-relaxed">{d.objective}</p>
                        )}
                        {!d.ready && (
                          <p className="mt-1 text-sm text-clay">
                            {t('today.notReady')}
                          </p>
                        )}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {data.pending.length > 0 && (
              <section aria-labelledby="pending">
                <h2 id="pending" className="text-xl">
                  {t('today.pendingTitle')}
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-muted">
                  {t('today.pendingText')}
                </p>
                <ul className="mt-4 divide-y divide-line rounded-card border border-line bg-surface">
                  {data.pending.map((p) => (
                    <li key={`${p.subject_id}-${p.number}`}>
                      <Link
                        href={`/subjects/${encodeURIComponent(p.subject_id)}`}
                        className="block px-5 py-4 transition-colors hover:bg-tint"
                      >
                        <span className="text-sm text-muted">
                          {p.subject} · {p.student} ·{' '}
                          <span className="tabular">
                            {t('today.weekLabel', { n: p.number })}
                          </span>
                        </span>
                        <p className="mt-1 leading-relaxed">{p.objective}</p>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <Breaks onChange={reload} />

            {data.children.map((child) => (
              <section key={child.id} aria-labelledby={`child-${child.id}`}>
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <h2 id={`child-${child.id}`} className="text-2xl">
                    {child.name}
                  </h2>
                  <span className="tabular text-sm text-muted">
                    {t('common.years', { age: child.age })}
                  </span>
                </div>

                {child.subjects.length === 0 ? (
                  <p className="mt-3 max-w-lg leading-relaxed text-muted">
                    {t('today.noSubjects')}
                  </p>
                ) : (
                  <ul className="mt-4 grid gap-4 sm:grid-cols-2">
                    {child.subjects.map((a) => (
                      <li key={a.id}>
                        <Card subject={a} />
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>
        )}
      </State>
    </>
  )
}

function Card({ subject }: { subject: SubjectSummary }) {
  const { weeks, ready, approved_count, schedule } = subject
  return (
    <Link
      href={`/subjects/${encodeURIComponent(subject.id)}`}
      className="block h-full rounded-card border border-line bg-surface p-5 transition-colors hover:border-forest/40 hover:bg-tint"
    >
      <h3 className="text-lg">{subject.name}</h3>
      <p className="mt-2 tabular text-sm text-muted">
        {t('today.progress', { weeks: weeks, approved: approved_count, ready: ready })}
      </p>
      <Bar done={ready} total={weeks} />
      {subject.first_pending ? (
        <p className="mt-3 text-sm leading-relaxed text-clay">
          {t('today.pendingWeek', { n: subject.first_pending.number })}
        </p>
      ) : (
        <p className="mt-3 text-sm text-muted">{t('today.allReviewed')}</p>
      )}
      <Pace schedule={schedule} />
    </Link>
  )
}

/**
 * How fast it is really going — or that we cannot say yet.
 *
 * The empty case is the one that matters. Under three taught weeks the server
 * sends no pace at all, and this says so instead of drawing a line through two
 * points and calling it a finish date.
 */
function Pace({ schedule }: { schedule: SubjectSummary['schedule'] }) {
  const { pace, days } = schedule
  const rhythm =
    days.length === 0
      ? t('today.everyDay')
      : days.map((d) => t(`weekday.${d}` as Key)).join(' · ')
  return (
    <p className="mt-3 border-t border-line pt-3 text-sm leading-relaxed text-muted">
      <span className="tabular">{rhythm}</span>
      {' — '}
      {!pace
        ? t('today.paceUnknown')
        : pace.finishing
          ? t('today.pace', {
              taught: pace.weeks_taught,
              weeks: pace.calendar_weeks,
              date: pace.finishing,
            })
          : t('today.paceNoEnd', {
              taught: pace.weeks_taught,
              weeks: pace.calendar_weeks,
            })}
    </p>
  )
}

function Bar({ done, total }: { done: number; total: number }) {
  const percent = total ? Math.round((done / total) * 100) : 0
  return (
    <div
      className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-tint"
      role="progressbar"
      aria-valuenow={done}
      aria-valuemin={0}
      aria-valuemax={total}
      aria-label={t('today.progressLabel', { ready: done, weeks: total })}
    >
      <div className="h-full rounded-full bg-forest" style={{ width: `${percent}%` }} />
    </div>
  )
}
