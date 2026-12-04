'use client'

import { useRouter } from 'next/navigation'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Button, Field, ErrorLine, input, useAction } from '@/components/Actions'
import {State,PageHeader,Empty } from '@/components/Frame'
import { actions, product } from '@/lib/api'
import { useData } from '@/lib/data'
import { Suggestions } from '@/components/Suggestions'
import { t } from '@/i18n'

export default function NewSubject() {
  const router = useRouter()
  const { data: children, error: loadError, loading } = useData(() => product.children())
  const { busy, error, run } = useAction()

  const { data: existing } = useData(() => product.subjects())
  const [student, setStudent] = useState('')
  const [name, setName] = useState('')
  const [weeks, setWeeks] = useState('8')
  const [materialOf, setMaterialOf] = useState('')

  useEffect(() => {
    if (children?.length && !student) setStudent(children[0].id)
  }, [children, student])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    let created: string | null = null
    const ok = await run(async () => {
      const a = await actions.createSubject({
        student,
        name: name.trim(),
        weeks: Number(weeks),
        material_of: materialOf || undefined,
      })
      created = a.id
    })
    // It goes straight to the newly created subject: the next step — adding
    // the material — is there, and returning to the list would mean hunting for
    // it.
    if (ok && created) router.push(`/subjects/${encodeURIComponent(created)}`)
  }

  return (
    <>
      <PageHeader
        heading={t('subjectNew.title')}
        description={t('subjectNew.subtitle')}
        back={{ href: '/subjects', text: t('nav.subjects') }}
      />

      <State
        loading={loading}
        error={loadError}
        empty={
          !loading && !loadError && children?.length === 0 ? (
            <Empty heading={t('subjectNew.needChildTitle')}>
              {t('subjectNew.needChildText')}{' '}
              <Link href="/children/new" className="text-forest underline underline-offset-4">
                {t('subjectNew.needChildLink')}
              </Link>
              .
            </Empty>
          ) : null
        }
      >
        {children && children.length > 0 && (
          <div className="space-y-8">
            {/* Above the name box on purpose: this exists so that what gets
                typed there has something behind it. */}
            <Suggestions onPick={setName} />

            <form onSubmit={submit} className="max-w-xl space-y-6">
            <Field label={t('subjectNew.who')}>
              <select
                value={student}
                onChange={(e) => setStudent(e.target.value)}
                className={input}
              >
                {children.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name} · {t('common.years', { age: h.age })}
                  </option>
                ))}
              </select>
            </Field>

            <Field
              label={t('subjectNew.name')}
              hint={t('subjectNew.nameHint')}
            >
              <input
                required
                maxLength={140}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={input}
                placeholder={t('subjectNew.namePlaceholder')}
              />
            </Field>

            {/* What document 09 marks as the feature families with several
                children value most: the same channel and the same books, each
                sibling at their own level. Without it, giving it to the second
                one means downloading the whole thing again. */}
            {existing && existing.length > 0 && (
              <Field
                label={t('subjectNew.materialFrom')}
                hint={t('subjectNew.materialFromHint')}
              >
                <select
                  value={materialOf}
                  onChange={(e) => setMaterialOf(e.target.value)}
                  className={input}
                >
                  <option value="">{t('subjectNew.materialFromNone')}</option>
                  {existing.map((a) => (
                    <option key={a.id} value={a.id}>
                      {t('subjectNew.materialFromOther', {
                        subject: a.name,
                        count: a.materials,
                        child: a.student.name,
                      })}
                    </option>
                  ))}
                </select>
              </Field>
            )}

            <Field
              label={t('subjectNew.weeks')}
              hint={t('subjectNew.weeksHint')}
            >
              <input
                required
                type="number"
                min={1}
                max={52}
                value={weeks}
                onChange={(e) => setWeeks(e.target.value)}
                className={`${input} tabular max-w-28`}
              />
            </Field>

            <ErrorLine message={error} />

              <Button type="submit" tone="primary" busy={busy}>
                {t('subjectNew.submit')}
              </Button>
            </form>
          </div>
        )}
      </State>
    </>
  )
}
