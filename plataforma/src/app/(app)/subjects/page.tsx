'use client'

import Link from 'next/link'
import {State,PageHeader,Empty } from '@/components/Frame'
import { product } from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

export default function Subjects() {
  const { version } = useTasks()
  const { data, error, loading } = useData(() => product.subjects(), [version])

  return (
    <>
      <PageHeader
        heading={t('subjects.title')}
        description={t('subjects.subtitle')}
      />

      <Link
        href="/subjects/new"
        className="mb-8 inline-block rounded-soft bg-forest px-4 py-2 text-sm text-paper transition-colors hover:bg-forest-deep"
      >
        {t('subjects.new')}
      </Link>

      <State
        loading={loading}
        error={error}
        empty={
          !loading && !error && data?.length === 0 ? (
            <Empty heading={t('subjects.emptyTitle')}>
              {t('subjects.emptyText')}
            </Empty>
          ) : null
        }
      >
        <ul className="space-y-4">
          {data?.map((a) => (
            <li key={a.id}>
              <Link
                href={`/subjects/${encodeURIComponent(a.id)}`}
                className="block rounded-card border border-line bg-surface p-6 transition-colors hover:border-forest/40 hover:bg-tint"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
                  <h2 className="text-xl">{a.name}</h2>
                  <span className="text-sm text-muted">{a.student.name}</span>
                </div>
                <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 text-sm">
                  <Stat label={t('subjects.materials')} value={a.materials} />
                  <Stat label={t('subjects.weeks')} value={a.weeks} />
                  <Stat label={t('subjects.approved')} value={a.approved_count} />
                  <Stat label={t('subjects.withGuide')} value={a.with_guide} />
                  <Stat label={t('subjects.readyForChild')} value={a.ready} />
                </dl>
                {a.first_pending && (
                  <p className="mt-4 text-sm leading-relaxed text-clay">
                    {t('subjects.pendingWeek', {
                      n: a.first_pending.number,
                      objective: a.first_pending.objective,
                    })}
                  </p>
                )}
              </Link>
            </li>
          ))}
        </ul>
      </State>
    </>
  )
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd className="tabular mt-0.5 text-lg text-forest-deep">{value}</dd>
    </div>
  )
}
