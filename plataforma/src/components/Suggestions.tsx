'use client'

import { useState } from 'react'
import { Button, ErrorLine, Field, input, useAction } from '@/components/Actions'
import { actions, product, type MaterialSuggestions } from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

/**
 * What the material already loaded could be taught as.
 *
 * It sits above the box where the family types a subject name, because that is
 * the whole point of it: today they type a name and find out three minutes later
 * whether there was anything behind it, when the sequencer comes back with a
 * syllabus built from whatever was nearest.
 *
 * Nothing here moves or copies material. A subject shares the whole notebook and
 * the sequencer picks by affinity to its name — so choosing one of these names is
 * choosing exactly the group it was found in.
 */
export function Suggestions({ onPick }: { onPick?: (name: string) => void }) {
  const { version, refresh } = useTasks()
  const { data, error, loading, reload } = useData(
    () => product.suggestions(),
    [version],
  )

  if (loading || error || !data?.length) return null

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('suggest.title')}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('suggest.text')}
      </p>
      <div className="mt-5 space-y-8">
        {data.map((notebook) => (
          <Notebook
            key={notebook.id}
            notebook={notebook}
            onPick={onPick}
            onLook={() => {
              refresh()
              reload()
            }}
          />
        ))}
      </div>
    </section>
  )
}

function Notebook({
  notebook,
  onPick,
  onLook,
}: {
  notebook: MaterialSuggestions
  onPick?: (name: string) => void
  onLook: () => void
}) {
  const [groups, setGroups] = useState('')
  const [asked, setAsked] = useState(false)
  const { busy, error, run } = useAction()

  async function look() {
    const ok = await run(() =>
      actions.suggestSubjects(notebook.id, groups ? Number(groups) : undefined),
    )
    if (ok) {
      setAsked(true)
      onLook()
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-lg">{notebook.name}</h3>
        <span className="tabular text-sm text-muted">
          {t('suggest.materials', { n: notebook.materials })}
        </span>
      </div>
      <p className="mt-1 text-sm text-muted">
        {notebook.asked_on
          ? t('suggest.asked', { date: notebook.asked_on.slice(0, 10) })
          : t('suggest.never')}
      </p>

      {notebook.groups.length > 0 && (
        <ul className="mt-3 divide-y divide-line rounded-card border border-line">
          {notebook.groups.map((group, i) => (
            <li key={i} className="px-4 py-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <span className={group.name ? 'leading-relaxed' : 'leading-relaxed text-muted'}>
                  {group.name ?? t('suggest.unnamed')}
                </span>
                <span className="tabular text-sm text-muted">
                  {t('suggest.groupSize', { n: group.size })}
                </span>
              </div>
              {/* Shown and not hidden: it is the number that says whether this
                  is a subject or a pile, and hiding it would be asking the
                  family to take the grouping on trust. */}
              <p
                className="mt-1 text-xs text-muted"
                title={t('suggest.tightnessHint')}
              >
                {t('suggest.tightness', { n: group.tightness.toFixed(2) })}
              </p>
              <p className="mt-1 truncate text-xs text-muted" title={group.examples.join(' · ')}>
                {group.examples.slice(0, 2).join(' · ')}
              </p>
              {!group.name && (
                <p className="mt-1 text-xs leading-relaxed text-muted">
                  {t('suggest.unnamedHint')}
                </p>
              )}
              {group.name && onPick && (
                <Button className="mt-2" onClick={() => onPick(group.name as string)}>
                  {t('suggest.use')}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <div className="mt-3 flex flex-wrap items-end gap-3">
        <Field label={t('suggest.howMany')} hint={t('suggest.howManyHint')}>
          <input
            type="number"
            min={2}
            max={8}
            value={groups}
            onChange={(e) => setGroups(e.target.value)}
            className={`${input} tabular max-w-24`}
          />
        </Field>
        <Button tone="primary" busy={busy} onClick={look}>
          {notebook.asked_on ? t('suggest.lookAgain') : t('suggest.look')}
        </Button>
        {asked && !busy && (
          <span className="pb-2 text-sm text-muted">{t('suggest.looking')}</span>
        )}
      </div>
      <ErrorLine message={error} />
    </div>
  )
}
