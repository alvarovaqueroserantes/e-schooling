'use client'

import { useState } from 'react'
import { actions, type Session } from '@/lib/api'
import { Button, ErrorLine, input, useAction } from '@/components/Actions'
import { t } from '@/i18n'

/**
 * What actually happened, as opposed to what was prepared.
 *
 * The product could say when a guide was written and nothing about whether
 * anybody taught it — the activity record even printed the generation date under
 * a column headed "Date". This is the other half: the child marks a week done
 * from their own link, and the adult fills in what the software never saw.
 *
 * The minutes field is empty until somebody types in it, and stays empty. The
 * teaching guide carries its own per-step estimates and adding them up would
 * fill this in nicely, but a number nobody entered is a guess, and this record
 * is one a family may have to show to an evaluator.
 */
export function Sessions({
  subjectId,
  number,
  sessions,
  childName,
  onChange,
}: {
  subjectId: string
  number: number
  sessions: Session[]
  childName: string
  onChange: () => void
}) {
  const [open, setOpen] = useState(false)

  return (
    <section className="mb-10 rounded-card border border-line bg-surface p-6">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">
        {t('session.title')}
      </h2>

      {sessions.length === 0 ? (
        <p className="mt-3 max-w-prose leading-relaxed text-muted">{t('session.none')}</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {sessions.map((s) => (
            <Row key={s.id} session={s} childName={childName} onChange={onChange} />
          ))}
        </ul>
      )}

      {open ? (
        <Form
          subjectId={subjectId}
          number={number}
          onDone={() => {
            setOpen(false)
            onChange()
          }}
        />
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="mt-4 rounded-soft border border-line px-4 py-2 text-sm text-muted transition-colors hover:border-forest/40 hover:bg-tint"
        >
          {t('session.log')}
        </button>
      )}
    </section>
  )
}

/** One session. Who recorded it is shown, because the two are not equally sure. */
function Row({
  session,
  childName,
  onChange,
}: {
  session: Session
  childName: string
  onChange: () => void
}) {
  const { busy, error, run } = useAction()
  return (
    <li className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-line/60 pb-2 text-sm last:border-0">
      <span className="font-medium">{session.happened_on.slice(0, 10)}</span>
      <span className="text-muted">
        {session.minutes
          ? t('session.minutes', { n: session.minutes })
          : t('session.noMinutes')}
      </span>
      <span className="text-xs text-muted">
        ·{' '}
        {session.logged_by === 'child'
          ? t('session.byChild', { name: childName })
          : t('session.byAdult')}
      </span>
      {session.note && <span className="w-full text-muted">{session.note}</span>}
      {/* Deleting is how a mistake gets undone. A record carrying a session
          that did not happen is worse than one with a gap in it. */}
      <button
        type="button"
        onClick={async () => {
          if (await run(() => actions.forgetSession(session.id))) onChange()
        }}
        disabled={busy}
        aria-busy={busy}
        className="ml-auto text-xs text-clay underline underline-offset-4 disabled:opacity-60"
      >
        {t('session.remove')}
      </button>
      <ErrorLine message={error} />
    </li>
  )
}

function Form({
  subjectId,
  number,
  onDone,
}: {
  subjectId: string
  number: number
  onDone: () => void
}) {
  const today = new Date().toISOString().slice(0, 10)
  const [minutes, setMinutes] = useState('')
  const [when, setWhen] = useState(today)
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()

  async function save() {
    const ok = await run(() =>
      actions.logSession(subjectId, number, {
        minutes: minutes ? Number(minutes) : undefined,
        happened_on: when || undefined,
        note: note || undefined,
      }),
    )
    if (ok) onDone()
  }

  return (
    <div className="mt-4 border-t border-line pt-4">
      <div className="flex flex-wrap gap-4">
        <label className="text-sm">
          <span className="block text-muted">{t('session.dateLabel')}</span>
          <input
            type="date"
            value={when}
            onChange={(e) => setWhen(e.target.value)}
            className={input}
          />
        </label>
        <label className="text-sm">
          <span className="block text-muted">{t('session.minutesLabel')}</span>
          <input
            type="number"
            min={1}
            max={600}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            className={`${input} w-28`}
          />
        </label>
      </div>
      <label className="mt-3 block text-sm">
        <span className="block text-muted">{t('session.noteLabel')}</span>
        <input
          type="text"
          value={note}
          maxLength={500}
          placeholder={t('session.notePlaceholder')}
          onChange={(e) => setNote(e.target.value)}
          className={input}
        />
      </label>
      {/* Said where the number is typed, not buried in a help page: it is the
          reason the field can be left empty. */}
      <p className="mt-3 max-w-prose text-xs leading-relaxed text-muted">
        {t('session.whyMinutes')}
      </p>
      <ErrorLine message={error} />
      <Button onClick={save} busy={busy}>
        {t('session.save')}
      </Button>
    </div>
  )
}
