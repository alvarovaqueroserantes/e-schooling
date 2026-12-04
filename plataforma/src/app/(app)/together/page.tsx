'use client'

import { useState } from 'react'
import { Button, ErrorLine, Field, input, useAction } from '@/components/Actions'
import { Empty, PageHeader, State } from '@/components/Frame'
import {
  actions,
  product,
  type FamilyLesson,
  type SharedMaterial,
} from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

/**
 * One sitting, several children.
 *
 * ADR 006 already lets siblings share material, but as two subjects with two
 * syllabuses — which is right for what it does and is not what a family does
 * with history: everyone sits down around the same thing and what changes is
 * what you expect back.
 *
 * The page only offers material the chosen children actually share. Offering
 * anything else would be offering a session that cannot happen.
 */
export default function Together() {
  const { version, refresh } = useTasks()
  const { data, error, loading } = useData(() => product.together(), [version])
  const lessons = useData(() => product.familyLessons(), [version])

  return (
    <>
      <PageHeader heading={t('together.title')} description={t('together.subtitle')} />

      <State
        loading={loading}
        error={error}
        empty={
          !loading && !error && data?.shared.length === 0 ? (
            <Empty heading={t('together.emptyTitle')}>{t('together.emptyText')}</Empty>
          ) : null
        }
      >
        <div className="space-y-10">
          {data?.shared.map((group) => (
            <Sitting
              key={group.notebook}
              group={group}
              onStart={() => {
                refresh()
                lessons.reload()
              }}
            />
          ))}

          <section aria-labelledby="prepared">
            <h2 id="prepared" className="text-xl">
              {t('together.lessons')}
            </h2>
            {lessons.data && lessons.data.length > 0 ? (
              <ul className="mt-4 space-y-3">
                {lessons.data.map((lesson) => (
                  <li key={lesson.id}>
                    <Prepared lesson={lesson} onRecord={lessons.reload} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-muted">{t('together.noLessons')}</p>
            )}
          </section>
        </div>
      </State>
    </>
  )
}

function Sitting({
  group,
  onStart,
}: {
  group: SharedMaterial
  onStart: () => void
}) {
  const [chosen, setChosen] = useState<string[]>(group.children.map((c) => c.id))
  const [source, setSource] = useState('')
  const [objective, setObjective] = useState('')
  const [started, setStarted] = useState(false)
  const { busy, error, run } = useAction()
  const materials = useData(() => product.sharedMaterials(group.notebook), [
    group.notebook,
  ])

  const toggle = (id: string) =>
    setChosen((on) => (on.includes(id) ? on.filter((c) => c !== id) : [...on, id]))

  async function create() {
    const ok = await run(() =>
      actions.createFamilyLesson({
        source,
        children: chosen,
        objective: objective.trim() || undefined,
      }),
    )
    if (ok) {
      setStarted(true)
      setObjective('')
      onStart()
    }
  }

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{group.name}</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        {t('together.sharedWith', {
          children: group.children.map((c) => `${c.name} (${c.age})`).join(' · '),
          materials: group.materials,
          name: group.name ?? '',
        })}
      </p>

      <div className="mt-5 space-y-4">
        <div>
          <span className="block text-sm text-muted">{t('together.who')}</span>
          <div className="mt-2 flex flex-wrap gap-2">
            {group.children.map((child) => {
              const on = chosen.includes(child.id)
              return (
                <button
                  key={child.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(child.id)}
                  className={`rounded-soft border px-3 py-1.5 text-sm transition-colors ${
                    on
                      ? 'border-forest bg-forest text-paper'
                      : 'border-line bg-surface text-muted hover:bg-tint'
                  }`}
                >
                  {child.name} ({child.age})
                </button>
              )
            })}
          </div>
        </div>

        <Field label={t('together.pick')}>
          <select
            className={input}
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="">—</option>
            {materials.data?.map((m) => (
              <option key={m.id} value={m.id}>
                {m.title}
              </option>
            ))}
          </select>
        </Field>

        <Field label={t('together.objective')}>
          <input
            className={input}
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            maxLength={300}
          />
        </Field>

        <div className="flex items-center gap-3">
          <Button
            tone="primary"
            busy={busy}
            disabled={!source || chosen.length < 2}
            onClick={create}
          >
            {t('together.create')}
          </Button>
          {chosen.length < 2 && (
            <span className="text-sm text-clay">{t('together.childless')}</span>
          )}
          {started && !busy && (
            <span className="text-sm text-muted">{t('together.creating')}</span>
          )}
        </div>
        <ErrorLine message={error} />
      </div>
    </section>
  )
}

/** A sitting already prepared: read the guide, and say you did it. */
function Prepared({
  lesson,
  onRecord,
}: {
  lesson: FamilyLesson
  onRecord: () => void
}) {
  const [open, setOpen] = useState(false)
  const [minutes, setMinutes] = useState('')
  const [on, setOn] = useState('')
  const [note, setNote] = useState('')
  const [recorded, setRecorded] = useState<number | null>(null)
  const { busy, error, run } = useAction()
  const detail = useData(
    () => (open ? product.familyLesson(lesson.id) : Promise.resolve(null)),
    [open, lesson.id],
  )

  async function record() {
    const ok = await run(async () => {
      const out = await actions.recordFamilyLesson(lesson.id, {
        minutes: minutes ? Number(minutes) : undefined,
        happened_on: on || undefined,
        note: note.trim() || undefined,
      })
      setRecorded(out.sessions.length)
    })
    if (ok) onRecord()
  }

  return (
    <div className="rounded-card border border-line bg-surface p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-lg">{lesson.material}</h3>
          <p className="mt-1 text-sm text-muted">
            {lesson.children.map((c) => `${c.name} (${c.age})`).join(' · ')}
          </p>
        </div>
        <span
          className={`rounded-soft px-2 py-0.5 text-xs ${
            lesson.taught ? 'bg-tint text-forest-deep' : 'border border-clay/40 text-clay'
          }`}
        >
          {lesson.taught ? t('together.taughtMark') : t('together.notTaughtMark')}
        </span>
      </div>

      <Button className="mt-3" onClick={() => setOpen((o) => !o)}>
        {open ? t('together.close') : t('together.open')}
      </Button>

      {open && (
        <div className="mt-4 border-t border-line pt-4">
          {detail.data?.guide ? (
            <article className="prose-guide whitespace-pre-wrap leading-relaxed">
              {detail.data.guide.content}
            </article>
          ) : (
            <p className="text-sm text-muted">{t('together.guideMissing')}</p>
          )}

          <div className="mt-5 grid gap-3 sm:grid-cols-[1fr_1fr_2fr_auto] sm:items-end">
            <Field label={t('together.minutes')}>
              <input
                className={input}
                type="number"
                min={1}
                max={600}
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
              />
            </Field>
            <Field label={t('together.on')}>
              <input
                className={input}
                type="date"
                value={on}
                onChange={(e) => setOn(e.target.value)}
              />
            </Field>
            <Field label={t('together.note')}>
              <input
                className={input}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={500}
              />
            </Field>
            <Button tone="primary" busy={busy} onClick={record}>
              {t('together.record')}
            </Button>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-muted">
            {t('together.recordHint')}
          </p>
          {recorded !== null && (
            <p className="mt-2 text-sm text-muted">
              {t('together.recorded', { n: recorded })}
            </p>
          )}
          <ErrorLine message={error} />
        </div>
      )}
    </div>
  )
}
