'use client'

import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { Button, Field, ErrorLine, input, useAction } from '@/components/Actions'
import {PageHeader } from '@/components/Frame'
import { actions } from '@/lib/api'
import { t } from '@/i18n'

export default function NewChild() {
  const router = useRouter()
  const { busy, error, run } = useAction()
  const [name, setName] = useState('')
  const [age, setAge] = useState('9')
  const [description, setDescription] = useState('')
  const [interests, setInterests] = useState('')
  const [assessment, setAssessment] =
    useState<'quiz' | 'narration' | 'both'>('quiz')

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const ok = await run(() =>
      actions.createChild({
        name: name.trim(),
        age: Number(age),
        description: description.trim() || undefined,
        interests: interests
          .split(',')
          .map((i) => i.trim())
          .filter(Boolean),
        assessment,
      }),
    )
    if (ok) router.push('/children')
  }

  return (
    <>
      <PageHeader
        heading={t('childNew.title')}
        description={t('childNew.subtitle')}
        back={{ href: '/children', text: t('nav.children') }}
      />

      <form onSubmit={submit} className="max-w-xl space-y-6">
        <Field label={t('childNew.name')}>
          <input
            required
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className={input}
            placeholder={t('childNew.namePlaceholder')}
          />
        </Field>

        <Field
          label={t('childNew.age')}
          hint={t('childNew.ageHint')}
        >
          <input
            required
            type="number"
            min={2}
            max={21}
            value={age}
            onChange={(e) => setAge(e.target.value)}
            className={`${input} tabular max-w-28`}
          />
        </Field>

        <Field
          label={t('childNew.description')}
          hint={t('childNew.descriptionHint')}
        >
          <textarea
            rows={3}
            maxLength={1000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className={input}
            placeholder={t('childNew.descriptionPlaceholder')}
          />
        </Field>

        <Field label={t('childNew.interests')} hint={t('childNew.interestsHint')}>
          <input
            value={interests}
            onChange={(e) => setInterests(e.target.value)}
            className={input}
            placeholder={t('childNew.interestsPlaceholder')}
          />
        </Field>

        <Field
          label={t('child.assessmentLabel')}
          hint={t('child.assessmentHint')}
        >
          <select
            value={assessment}
            onChange={(e) =>
              setAssessment(e.target.value as 'quiz' | 'narration' | 'both')
            }
            className={input}
          >
            <option value="quiz">{t('child.assessmentQuiz')}</option>
            <option value="narration">{t('child.assessmentNarration')}</option>
            <option value="both">{t('child.assessmentBoth')}</option>
          </select>
        </Field>

        {/* Said before pressing, not after: anyone trusting their child's
            data to something has the right to know what is done with it at
            that moment. */}
        <p className="rounded-card border border-line bg-surface p-4 text-sm leading-relaxed text-muted">
          {t('childNew.privacy')}
        </p>

        <ErrorLine message={error} />

        <div className="flex gap-3">
          <Button type="submit" tone="primary" busy={busy}>
            {t('common.save')}
          </Button>
        </div>
      </form>
    </>
  )
}
