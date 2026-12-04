'use client'

import { useEffect, useState } from 'react'
import { Blocks } from '@/components/Blocks'
import {State,PageHeader,Empty } from '@/components/Frame'
import { product } from '@/lib/api'
import { useData } from '@/lib/data'
import { t } from '@/i18n'

/**
 * The activity record: what was taught, when and with what.
 *
 * In several US states presenting it is compulsory, and families agree it is the
 * most hated part. Here it costs nothing because this data already exists: every
 * week of the syllabus stores its objective, its source and the date its
 * material was prepared. Keeping the record is a by-product of using the
 * platform, not a separate task.
 */
export default function Records() {
  const { data: children, error, loading } = useData(() => product.children())
  const [chosen, setChosen] = useState<string | null>(null)

  useEffect(() => {
    if (children?.length && !chosen) setChosen(children[0].id)
  }, [children, chosen])

  return (
    <>
      <PageHeader
        heading={t('records.title')}
        description={t('records.subtitle')}
      />

      <State
        loading={loading}
        error={error}
        empty={
          !loading && !error && children?.length === 0 ? (
            <Empty heading={t('records.emptyTitle')}>
              {t('records.emptyText')}
            </Empty>
          ) : null
        }
      >
        {children && children.length > 0 && (
          <>
            {children.length > 1 && (
              <div role="group" aria-label={t('records.pickChild')} className="mb-8 flex flex-wrap gap-2">
                {children.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    aria-pressed={chosen === h.id}
                    onClick={() => setChosen(h.id)}
                    className={`rounded-soft border px-4 py-2 text-sm transition-colors ${
                      chosen === h.id
                        ? 'border-forest bg-tint text-forest-deep'
                        : 'border-line text-muted hover:border-forest/40 hover:bg-tint'
                    }`}
                  >
                    {h.name}
                  </button>
                ))}
              </div>
            )}
            {chosen && <Report studentId={chosen} />}
          </>
        )}
      </State>
    </>
  )
}

function Report({ studentId }: { studentId: string }) {
  const { data, error, loading } = useData(
    () => product.records(studentId),
    [studentId],
  )

  function download() {
    if (!data) return
    const url = URL.createObjectURL(new Blob([data.markdown], { type: 'text/markdown' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `records-${studentId.split(':').pop()}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <State loading={loading} error={error}>
      {data && (
        <>
          <button
            type="button"
            onClick={download}
            className="mb-8 rounded-soft border border-line px-4 py-2 text-sm transition-colors hover:border-forest/40 hover:bg-tint"
          >
            {t('records.download')}
          </button>
          <article className="max-w-3xl">
            <Blocks blocks={data.blocks} />
          </article>
        </>
      )}
    </State>
  )
}
