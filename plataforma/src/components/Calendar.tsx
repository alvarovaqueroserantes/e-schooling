'use client'

import { useState } from 'react'
import { Button, ErrorLine, Field, input, useAction } from '@/components/Actions'
import { actions, product, type Schedule, type TeachingBreak } from '@/lib/api'
import { useData } from '@/lib/data'
import { t, type Key } from '@/i18n'

const WEEK = [1, 2, 3, 4, 5, 6, 7] as const

/**
 * Which days a subject is worked.
 *
 * Nothing selected is a real answer and not an empty form: it means "whenever
 * we open it", which is what every subject did before the calendar existed.
 * Making it mandatory would tell families who work to no fixed rhythm — a good
 * number of them — that they are using it wrong.
 */
export function Rhythm({
  subjectId,
  schedule,
  onSave,
}: {
  subjectId: string
  schedule: Schedule
  onSave: () => void
}) {
  const [days, setDays] = useState<number[]>(schedule.days)
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()

  const toggle = (day: number) => {
    setSaved(false)
    setDays((chosen) =>
      chosen.includes(day) ? chosen.filter((d) => d !== day) : [...chosen, day].sort(),
    )
  }

  async function save() {
    const ok = await run(() => actions.setRhythm(subjectId, { days }))
    if (ok) {
      setSaved(true)
      onSave()
    }
  }

  const changed =
    days.length !== schedule.days.length ||
    days.some((d, i) => d !== schedule.days[i])

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('calendar.title')}</h2>
      <div className="mt-4">
        <span className="block text-sm text-muted">{t('calendar.daysLabel')}</span>
        <div className="mt-2 flex flex-wrap gap-2">
          {WEEK.map((day) => {
            const on = days.includes(day)
            return (
              <button
                key={day}
                type="button"
                // A toggle and not a checkbox list: seven of those is a wall of
                // boxes for something read at a glance.
                aria-pressed={on}
                onClick={() => toggle(day)}
                className={`rounded-soft border px-3 py-1.5 text-sm transition-colors ${
                  on
                    ? 'border-forest bg-forest text-paper'
                    : 'border-line bg-surface text-muted hover:bg-tint'
                }`}
              >
                {t(`weekday.${day}` as Key)}
              </button>
            )
          })}
        </div>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          {t('calendar.daysHint')}
        </p>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button tone="primary" busy={busy} disabled={!changed} onClick={save}>
          {t('calendar.save')}
        </Button>
        {saved && !changed && (
          <span className="text-sm text-muted">{t('calendar.saved')}</span>
        )}
      </div>
      <ErrorLine message={error} />
    </section>
  )
}

/**
 * The family's breaks.
 *
 * They hang off the adult and not off a subject because a family does not go on
 * holiday from maths: when they stop, they stop for everything. Sharing them is
 * also what makes three siblings' projections agree with each other.
 */
export function Breaks({ onChange }: { onChange?: () => void }) {
  const [version, setVersion] = useState(0)
  const { data, reload } = useData(() => product.breaks(), [version])
  const [name, setName] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const { busy, error, run } = useAction()

  const changed = () => {
    reload()
    setVersion((v) => v + 1)
    onChange?.()
  }

  async function add() {
    const ok = await run(() =>
      actions.addBreak({ name: name.trim(), starts_on: from, ends_on: to }),
    )
    if (ok) {
      setName('')
      setFrom('')
      setTo('')
      changed()
    }
  }

  async function forget(item: TeachingBreak) {
    if (await run(() => actions.forgetBreak(item.id))) changed()
  }

  const complete = name.trim() !== '' && from !== '' && to !== ''

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('calendar.breaksTitle')}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('calendar.breaksText')}
      </p>

      {data && data.length > 0 ? (
        <ul className="mt-4 divide-y divide-line rounded-card border border-line">
          {data.map((item) => (
            <li key={item.id} className="flex items-center gap-4 px-4 py-3">
              <span className="flex-1 leading-relaxed">{item.name}</span>
              <span className="tabular text-sm text-muted">
                {item.starts_on} — {item.ends_on}
              </span>
              <Button busy={busy} onClick={() => forget(item)}>
                {t('calendar.forget')}
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-sm text-muted">{t('calendar.noBreaks')}</p>
      )}

      <div className="mt-5 grid gap-3 sm:grid-cols-[2fr_1fr_1fr_auto] sm:items-end">
        <Field label={t('calendar.breakName')}>
          <input
            className={input}
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
          />
        </Field>
        <Field label={t('calendar.breakFrom')}>
          <input
            type="date"
            className={input}
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
        </Field>
        <Field label={t('calendar.breakTo')}>
          <input
            type="date"
            className={input}
            value={to}
            // Cannot end before it starts. The server refuses it too; this only
            // saves the round trip.
            min={from || undefined}
            onChange={(e) => setTo(e.target.value)}
          />
        </Field>
        <Button tone="primary" busy={busy} disabled={!complete} onClick={add}>
          {t('calendar.addBreak')}
        </Button>
      </div>
      <ErrorLine message={error} />
    </section>
  )
}
