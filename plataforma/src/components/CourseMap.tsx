'use client'

import { useEffect, useState } from 'react'
import { Button, ErrorLine } from '@/components/Actions'
import { product } from '@/lib/api'
import { t } from '@/i18n'

/**
 * The course on one page: units, weeks, what is approved, what builds on what.
 *
 * Folded away by default. The list underneath is what somebody uses to work —
 * approve a week, prepare it, open it — and the map is what they look at when
 * they want to see the shape of the term, which is a different moment and a
 * rarer one.
 *
 * It is an image on purpose (see `blobUrl`), which is also what makes the print
 * button a link rather than a canvas: the browser prints an SVG at whatever
 * resolution the printer has.
 */
export function CourseMap({ subjectId, weeks }: { subjectId: string; weeks: number }) {
  const [open, setOpen] = useState(false)
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let alive = true
    let made: string | null = null
    setError(null)
    product
      .subjectMap(subjectId)
      .then((u) => {
        made = u
        // The component may have gone before this landed, and an object URL
        // nobody revokes holds its blob in memory for the life of the document.
        if (alive) setUrl(u)
        else URL.revokeObjectURL(u)
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
      if (made) URL.revokeObjectURL(made)
      setUrl(null)
    }
  }, [open, subjectId])

  if (weeks === 0) return null

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-xl">{t('map.title')}</h2>
        <div className="flex items-center gap-3">
          {open && url && (
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="text-sm text-forest underline underline-offset-4"
            >
              {t('map.print')}
            </a>
          )}
          <Button onClick={() => setOpen((o) => !o)}>
            {open ? t('map.hide') : t('map.show')}
          </Button>
        </div>
      </div>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('map.text')}
      </p>
      {open && (
        <div className="mt-4 overflow-x-auto">
          {url ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img src={url} alt={t('map.alt')} className="w-full max-w-3xl" />
          ) : (
            !error && <p className="text-sm text-muted">{t('common.loading')}</p>
          )}
        </div>
      )}
      <ErrorLine message={error} />
    </section>
  )
}
