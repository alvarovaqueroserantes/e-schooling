'use client'

import { useEffect, useState } from 'react'
import { Button, ErrorLine, Field, input, useAction } from '@/components/Actions'
import { actions, product, type LearningBrief } from '@/lib/api'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

/**
 * The consultant step before the syllabus (ADR 038).
 *
 * Three moments, read from what the brief already holds: no goal yet → state
 * goal and reason; questions without a brief → answer them; a brief → review
 * and edit it. The two model calls run as tasks, so the step shows that one is
 * in flight and reloads when the task list says it finished.
 */
export function LearningGoal({
  subjectId,
  version,
  onStart,
}: {
  subjectId: string
  version: number
  onStart: () => void
}) {
  const { active } = useTasks()
  const [brief, setBrief] = useState<LearningBrief | null>(null)
  const [restarting, setRestarting] = useState(false)

  useEffect(() => {
    let alive = true
    product
      .brief(subjectId)
      .then((b) => alive && setBrief(b))
      .catch(() => alive && setBrief(null))
    return () => {
      alive = false
    }
  }, [subjectId, version])

  const working = active.find((task) => task.kind === 'brief-questions' || task.kind === 'brief')

  const started = () => {
    setRestarting(false)
    onStart()
  }

  let body: React.ReactNode
  if (working) {
    body = (
      <p className="mt-4 text-sm text-muted" aria-live="polite">
        {t(working.kind === 'brief' ? 'brief.writing' : 'brief.asking')}
      </p>
    )
  } else if (!brief || !brief.goal || restarting) {
    body = <GoalForm subjectId={subjectId} initial={brief} onStart={started} />
  } else if (!brief.brief) {
    body = (
      <Questions
        subjectId={subjectId}
        brief={brief}
        onStart={started}
        onRestart={() => setRestarting(true)}
      />
    )
  } else {
    body = (
      <Review
        subjectId={subjectId}
        brief={brief}
        onSaved={setBrief}
        onRestart={() => setRestarting(true)}
      />
    )
  }

  return (
    <section id="learning-goal" className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('brief.title')}</h2>
      {(!brief || !brief.goal) && (
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">{t('brief.intro')}</p>
      )}
      {body}
    </section>
  )
}

function GoalForm({
  subjectId,
  initial,
  onStart,
}: {
  subjectId: string
  initial: LearningBrief | null
  onStart: () => void
}) {
  const [goal, setGoal] = useState(initial?.goal ?? '')
  const [reason, setReason] = useState(initial?.reason ?? '')
  const { busy, error, run } = useAction()

  async function ask() {
    if (await run(() => actions.askConsultant(subjectId, goal.trim(), reason.trim()))) onStart()
  }

  return (
    <div className="mt-4 max-w-2xl space-y-4">
      <Field label={t('brief.goalLabel')} hint={t('brief.goalHint')}>
        <textarea
          rows={2}
          maxLength={600}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          className={input}
        />
      </Field>
      <Field label={t('brief.reasonLabel')} hint={t('brief.reasonHint')}>
        <textarea
          rows={2}
          maxLength={600}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className={input}
        />
      </Field>
      <div className="flex flex-wrap items-center gap-4">
        <Button tone="primary" onClick={ask} busy={busy} disabled={!goal.trim()}>
          {t('brief.ask')}
        </Button>
        <span className="text-sm leading-relaxed text-muted">{t('brief.optional')}</span>
      </div>
      <ErrorLine message={error} />
    </div>
  )
}

function Questions({
  subjectId,
  brief,
  onStart,
  onRestart,
}: {
  subjectId: string
  brief: LearningBrief
  onStart: () => void
  onRestart: () => void
}) {
  const [answers, setAnswers] = useState<string[]>(() =>
    brief.questions.map((_, i) => brief.answers[i] ?? ''),
  )
  const { busy, error, run } = useAction()

  async function write() {
    if (await run(() => actions.answerConsultant(subjectId, answers.map((a) => a.trim()))))
      onStart()
  }

  return (
    <div className="mt-4 max-w-2xl space-y-4">
      <p className="text-sm text-muted">{t('brief.goalWas', { goal: brief.goal })}</p>
      <h3 className="text-lg">{t('brief.questionsTitle')}</h3>
      {brief.questions.length === 0 && (
        <p className="text-sm leading-relaxed text-muted">{t('brief.noQuestions')}</p>
      )}
      {brief.questions.map((question, i) => (
        <Field key={i} label={question}>
          <input
            type="text"
            maxLength={600}
            value={answers[i] ?? ''}
            placeholder={t('brief.answerPlaceholder')}
            onChange={(e) =>
              setAnswers((all) => all.map((a, j) => (j === i ? e.target.value : a)))
            }
            className={input}
          />
        </Field>
      ))}
      <div className="flex flex-wrap items-center gap-4">
        <Button tone="primary" onClick={write} busy={busy}>
          {t('brief.write')}
        </Button>
        <Button tone="quiet" onClick={onRestart}>
          {t('brief.restart')}
        </Button>
      </div>
      <ErrorLine message={error} />
    </div>
  )
}

function Review({
  subjectId,
  brief,
  onSaved,
  onRestart,
}: {
  subjectId: string
  brief: LearningBrief
  onSaved: (b: LearningBrief) => void
  onRestart: () => void
}) {
  const [text, setText] = useState(brief.brief)
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()

  async function save() {
    setSaved(false)
    let next: LearningBrief | null = null
    const ok = await run(async () => {
      next = await actions.editBrief(subjectId, text)
    })
    if (ok && next) {
      onSaved(next)
      setSaved(true)
    }
  }

  return (
    <div className="mt-4 max-w-2xl space-y-4">
      <Field label={t('brief.reviewTitle')} hint={t('brief.reviewHint')}>
        <textarea
          rows={6}
          maxLength={2000}
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            setSaved(false)
          }}
          className={input}
        />
      </Field>
      <div className="flex flex-wrap items-center gap-4">
        <Button onClick={save} busy={busy} disabled={text === brief.brief}>
          {t('common.save')}
        </Button>
        <Button tone="quiet" onClick={onRestart}>
          {t('brief.restart')}
        </Button>
        {saved && (
          <span className="text-sm text-muted" role="status">
            {t('brief.saved')}
          </span>
        )}
      </div>
      <ErrorLine message={error} />
    </div>
  )
}
