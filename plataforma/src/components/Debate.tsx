'use client'

import { useState } from 'react'
import { Button, ErrorLine, Field, input, useAction } from '@/components/Actions'
import { actions, product } from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

/**
 * Setting up a debate on something the material genuinely leaves open.
 *
 * The list comes from the `[DISPUTED]` tags the anchoring step wrote — nothing
 * here asks a model what is controversial, because a model asked that always
 * finds something, and a manufactured argument in a child's material teaches
 * that a settled thing is open.
 *
 * Which of the flagged claims is worth arguing is not shown as a recommendation
 * either. That was tried in code and measured against the real guides: there is
 * no textual signal separating "two sides have a case" from "nobody backs this
 * up", so it is a choice, and it is the adult's.
 */
export function Debate({
  subjectId,
  week,
}: {
  subjectId: string
  week: number
}) {
  const { version, refresh } = useTasks()
  const { data } = useData(() => product.disputed(subjectId, week), [
    subjectId,
    week,
    version,
  ])
  const [claim, setClaim] = useState('')
  const [asked, setAsked] = useState(false)
  const { busy, error, run } = useAction()

  async function make() {
    if (await run(() => actions.debate(subjectId, week, claim || undefined))) {
      setAsked(true)
      refresh()
    }
  }

  if (!data) return null

  return (
    <section className="mb-8 rounded-card border border-line bg-surface p-5">
      <h2 className="text-lg">{t('debate.title')}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('debate.text')}
      </p>

      {data.length === 0 ? (
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted">
          {t('debate.none')}
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          <Field label={t('debate.pick')}>
            <select
              className={input}
              value={claim}
              onChange={(e) => setClaim(e.target.value)}
            >
              {data.map((idea) => (
                <option key={idea.claim} value={idea.claim}>
                  {idea.claim}
                </option>
              ))}
            </select>
          </Field>
          {/* Why it was flagged, in the tag's own words. It is what tells the
              adult whether this is a real argument or a claim nobody backs. */}
          <p className="text-xs leading-relaxed text-muted">
            {t('debate.because', {
              reason:
                data.find((i) => i.claim === claim)?.reason ?? data[0].reason,
            })}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button tone="primary" busy={busy} onClick={make}>
              {t('debate.make')}
            </Button>
            {asked && !busy && (
              <span className="text-sm text-muted">{t('debate.making')}</span>
            )}
          </div>
          <p className="text-xs leading-relaxed text-muted">
            {t('debate.mayRefuse')}
          </p>
        </div>
      )}
      <ErrorLine message={error} />
    </section>
  )
}
