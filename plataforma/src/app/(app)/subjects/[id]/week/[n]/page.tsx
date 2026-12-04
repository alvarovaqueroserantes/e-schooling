'use client'

import { use, useState } from 'react'
import Link from 'next/link'
import { usePathname, useSearchParams } from 'next/navigation'
import { Button, ErrorLine, useAction } from '@/components/Actions'
import { Blocks } from '@/components/Blocks'
import { Debate } from '@/components/Debate'
import { Sessions } from '@/components/Sessions'
import {State,PageHeader,Empty } from '@/components/Frame'
import { actions, idFromPath, product, type Document, type Week } from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

const VIEWS = [
  { key: 'guide', label: 'week.guide', audience: 'week.forYou' },
  { key: 'story', label: 'week.story', audience: 'week.forChild' },
  { key: 'quiz', label: 'week.quiz', audience: 'week.forChild' },
  { key: 'narration', label: 'week.narration', audience: 'week.forChild' },
  { key: 'debate', label: 'week.debate', audience: 'week.forChild' },
  { key: 'activity', label: 'week.activity', audience: 'week.forChild' },
] as const

type ViewKey = (typeof VIEWS)[number]['key']

/**
 * A whole week: what is taught, what it is taught with, and what the child sees.
 *
 * The tab lives in the URL and not in component state. That way a link to one
 * particular week's guide can be sent, and going back in the browser does what
 * you expect.
 */
export default function Week({
  params,
}: {
  params: Promise<{ id: string; n: string }>
}) {
  const { id, n } = use(params)
  const subjectId = idFromPath(id)
  const number = Number(n)
  const path = usePathname()
  const search = useSearchParams()

  const { version } = useTasks()
  const { data, error, loading, reload } = useData(
    () => product.week(subjectId, number),
    [subjectId, number, version],
  )

  const requested = search.get('view')
  const view: ViewKey = VIEWS.some((v) => v.key === requested) ? (requested as ViewKey) : 'guide'
  const doc: Document | null = data ? data[view] : null

  return (
    <>
      {data && (
        <>
          <PageHeader
            heading={t('week.title', { n: data.number })}
            back={{
              href: `/subjects/${encodeURIComponent(subjectId)}`,
              text: data.subject.name,
            }}
          />

          <Sessions
            subjectId={subjectId}
            number={data.number}
            sessions={data.sessions}
            childName={data.student.name}
            onChange={reload}
          />

          <section className="-mt-4 mb-10 rounded-card border border-line bg-surface p-6">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">
              {t('week.objective')}
            </h2>
            <p className="mt-2 text-lg leading-relaxed">{data.objective}</p>

            {data.rationale && (
              <>
                <h2 className="mt-6 text-sm font-semibold uppercase tracking-wide text-muted">
                  {t('week.why')}
                </h2>
                <p className="mt-2 leading-relaxed text-muted">{data.rationale}</p>
              </>
            )}

            {data.material.heading && (
              <>
                <h2 className="mt-6 text-sm font-semibold uppercase tracking-wide text-muted">
                  {t('week.material')}
                </h2>
                <p className="mt-2 leading-relaxed">
                  {data.material.url ? (
                    <a
                      href={data.material.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-forest underline decoration-forest/30 underline-offset-4 transition-colors hover:decoration-forest"
                    >
                      {data.material.heading}
                    </a>
                  ) : (
                    data.material.heading
                  )}
                </p>
                <dl className="mt-3 grid max-w-xl gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                  <Meta label={t('sourceFit.author')} value={data.material.author ?? t('sourceFit.unknown')} />
                  <Meta label={t('sourceFit.publisher')} value={data.material.publisher ?? t('sourceFit.unknown')} />
                  <Meta label={t('sourceFit.date')} value={data.material.date ?? t('sourceFit.unknown')} />
                  {data.material.family_notes && (
                    <Meta label={t('sourceFit.edition')} value={data.material.edition ?? t('sourceFit.unknown')} />
                  )}
                </dl>
                {data.material.family_notes && (
                  <p className="mt-3 text-sm leading-relaxed text-muted">{t('sourceFit.familyNotesLabel')}</p>
                )}
                {data.material.reading_level && (
                  <p className="mt-3 text-sm leading-relaxed text-muted">
                    {t('sourceFit.readingLevel', {
                      level: data.material.reading_level === 'likely_accessible'
                        ? t('sourceFit.level.accessible')
                        : data.material.reading_level === 'may_need_support'
                          ? t('sourceFit.level.support')
                          : t('sourceFit.level.unknown'),
                    })}{' '}{data.material.reading_explanation}
                  </p>
                )}
              </>
            )}

            {data.source_fit && (
              <div className="mt-6 border-t border-line pt-5">
                <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">
                  {t('sourceFit.evidenceTitle')}
                </h2>
                {data.source_fit.quote && (
                  <blockquote className="mt-2 border-l-2 border-forest/30 pl-3 leading-relaxed">
                    “{data.source_fit.quote}” <span className="text-muted">[{data.source_fit.mark}]</span>
                  </blockquote>
                )}
                <p className="mt-2 text-sm leading-relaxed text-muted">{data.source_fit.explanation}</p>
              </div>
            )}

            {!data.approved && (
              <p className="mt-6 rounded-soft border border-clay/40 px-4 py-3 text-sm leading-relaxed text-clay">
                {t('week.notApproved')}
              </p>
            )}
          </section>

          <SpacedRecall subjectId={subjectId} week={data} onChange={reload} />

          <ForTheTable
            subjectId={subjectId}
            week={number}
            hasStory={Boolean(data.story)}
          />

          <Debate subjectId={subjectId} week={number} />

          <nav aria-label={t('week.docs')} className="mb-8 flex flex-wrap gap-2">
            {VIEWS.filter(
              // A child assessed by quiz would otherwise carry a "Narration —
              // not generated" tab for the rest of the year, which is noise
              // dressed as a missing feature.
              (v) =>
                (v.key !== 'narration' || data.student.assessment !== 'quiz') &&
                // A debate exists only where the material left something open,
                // which is most weeks not at all. An empty tab for the rest of
                // the year is noise dressed as a missing feature.
                (v.key !== 'debate' || Boolean(data.debate)) &&
                (v.key !== 'activity' || Boolean(data.activity)),
            ).map((v) => {
              const exists = Boolean(data[v.key])
              const active = view === v.key
              // Links and not buttons: they change the URL, so they have to
              // open in another tab, be copyable and answer the back button.
              if (!exists) {
                return (
                  <span
                    key={v.key}
                    className="rounded-soft border border-line px-4 py-2 text-left text-sm text-muted/50"
                  >
                    <span className="block">{t(v.label)}</span>
                    <span className="block text-xs">{t('week.notGenerated')}</span>
                  </span>
                )
              }
              return (
                <Link
                  key={v.key}
                  href={v.key === 'guide' ? path : `${path}?view=${v.key}`}
                  replace
                  scroll={false}
                  aria-current={active ? 'page' : undefined}
                  className={`rounded-soft border px-4 py-2 text-left text-sm transition-colors ${
                    active
                      ? 'border-forest bg-tint text-forest-deep'
                      : 'border-line text-muted hover:border-forest/40 hover:bg-tint'
                  }`}
                >
                  <span className="block">{t(v.label)}</span>
                  <span className="block text-xs opacity-70">{t(v.audience)}</span>
                </Link>
              )
            })}
          </nav>
        </>
      )}

      <State
        loading={loading}
        error={error}
        empty={
          data && !doc ? (
            <Empty heading={t('week.missingTitle')}>
              {t('week.missingText')}{' '}
              <Link
                href={`/subjects/${encodeURIComponent(subjectId)}`}
                className="text-forest underline underline-offset-4"
              >
                {t('week.missingLink')}
              </Link>{' '}
              {t('week.missingTail')}
            </Empty>
          ) : null
        }
      >
        {doc && (
          <article className="max-w-2xl">
            <p className="mb-6 text-sm text-muted">
              {t('week.preparedOn', { date: doc.created })}
            </p>
            <Blocks blocks={doc.blocks} />
          </article>
        )}
      </State>
    </>
  )
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      <dd className="mt-0.5 leading-relaxed">{value}</dd>
    </div>
  )
}

function SpacedRecall({
  subjectId,
  week,
  onChange,
}: {
  subjectId: string
  week: Week
  onChange: () => void
}) {
  const { busy, error, run } = useAction()
  const review = week.review
  if (!review) return null

  async function rate(outcome: 'independent' | 'prompted' | 'not_yet') {
    const ok = await run(() => actions.recordReview(subjectId, week.number, outcome))
    if (ok) onChange()
  }

  const next = new Date(review.next_due_at).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })

  return (
    <section className="mb-10 rounded-card border border-line bg-surface p-6" aria-labelledby="spaced-recall-title">
      <h2 id="spaced-recall-title" className="text-xl">{t('spacedRecall.title')}</h2>
      <p className="mt-2 leading-relaxed">{t('spacedRecall.askAloud')}</p>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        {week.quiz || week.narration
          ? t('spacedRecall.useExisting')
          : t('spacedRecall.openQuestion', { objective: week.objective ?? '' })}
      </p>
      <p className="mt-3 text-sm leading-relaxed text-muted">
        {review.due ? t('spacedRecall.due') : t('spacedRecall.next', { date: next })}
      </p>
      {review.due && (
        <div className="mt-4">
          <p className="mb-2 text-sm font-medium">{t('spacedRecall.outcomePrompt')}</p>
          <div className="flex flex-wrap gap-2">
            <Button tone="primary" onClick={() => rate('independent')} busy={busy}>
              {t('spacedRecall.independent')}
            </Button>
            <Button tone="soft" onClick={() => rate('prompted')} busy={busy}>
              {t('spacedRecall.prompted')}
            </Button>
            <Button tone="quiet" onClick={() => rate('not_yet')} busy={busy}>
              {t('spacedRecall.notYet')}
            </Button>
          </div>
        </div>
      )}
      <p className="mt-3 text-xs leading-relaxed text-muted">{t('spacedRecall.noWrittenAnswer')}</p>
      <ErrorLine message={error} />
    </section>
  )
}


/**
 * The two things that leave the screen: the sheet you print, and the story read
 * aloud for the child who does not read it.
 *
 * Both are the same material in another shape and neither generates anything new
 * — the sheet is the guide with the reading matter taken out, and the reading is
 * the story with the answer key stripped by the same guard as the page.
 */
function ForTheTable({
  subjectId,
  week,
  hasStory,
}: {
  subjectId: string
  week: number
  hasStory: boolean
}) {
  const { refresh } = useTasks()
  const [asked, setAsked] = useState(false)
  const { busy, error, run } = useAction()

  async function sheet() {
    await run(async () => {
      const url = await product.sessionSheet(subjectId, week)
      window.open(url, '_blank', 'noreferrer')
      // The tab holds its own reference now; ours would leak the blob for the
      // life of this document.
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    })
  }

  async function activity() {
    if (await run(() => actions.activity(subjectId, week))) {
      setAsked(true)
      refresh()
    }
  }

  async function review() {
    await run(async () => {
      const url = await product.reviewDeck(subjectId, week)
      window.open(url, '_blank', 'noreferrer')
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    })
  }

  async function aloud() {
    if (await run(() => actions.readAloud(subjectId, week))) {
      setAsked(true)
      refresh()
    }
  }

  return (
    <div className="mb-8 rounded-card border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-3">
        <Button busy={busy} onClick={sheet}>
          {t('week.sheet')}
        </Button>
        <Button busy={busy} onClick={review}>
          {t('week.review')}
        </Button>
        <Button busy={busy} disabled={!hasStory} onClick={aloud}>
          {t('week.readAloud')}
        </Button>
        <Button busy={busy} onClick={activity}>
          {t('week.makeActivity')}
        </Button>
        {asked && !busy && (
          <span className="text-sm text-muted">{t('week.reading')}</span>
        )}
        {!hasStory && <span className="text-sm text-muted">{t('week.noStory')}</span>}
      </div>
      <p className="mt-2 max-w-2xl text-xs leading-relaxed text-muted">
        {t('week.sheetHint')}
      </p>
      <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
        {t('week.reviewHint')}
      </p>
      <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
        {t('week.activityHint')}
      </p>
      <ErrorLine message={error} />
    </div>
  )
}
