'use client'

import { product } from '@/lib/api'
import { useData } from '@/lib/data'
import { t } from '@/i18n'

/**
 * How the material is holding up.
 *
 * Every check behind this is a failure this codebase has actually had — a guide
 * that stopped citing when a rename ate a regex, an answer key written above the
 * heading where the guard's cut does not reach, a quiz that silently stopped
 * being shuffled. Each of those took reading several weeks by hand to notice.
 *
 * So the list is meant to be **short and usually empty**. A panel that always
 * has something in it is one nobody reads, and then the week that mattered goes
 * past with the rest.
 */
export function Quality({ subjectId }: { subjectId?: string }) {
  const { data } = useData(() => product.quality(subjectId), [subjectId])
  if (!data) return null

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('quality.title')}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('quality.text')}
      </p>
      <p className="mt-3 tabular text-sm text-muted">
        {t('quality.counts', {
          ideas: data.ideas,
          anchored: data.anchored,
          unsupported: data.unsupported,
          disputed: data.disputed,
        })}
      </p>
      {data.spanish > 0 && (
        <p className="mt-2 text-sm leading-relaxed text-clay">
          {t('quality.spanish', { n: data.spanish })}
        </p>
      )}

      {data.to_look_at.length === 0 ? (
        <p className="mt-3 text-sm text-muted">{t('quality.clean')}</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {data.to_look_at.map((week) => (
            <li
              key={`${week.subject}-${week.week}`}
              className="rounded-soft border border-clay/40 px-4 py-3"
            >
              <p className="text-sm text-clay">
                {t('quality.weekLabel', {
                  n: week.week,
                  subject: week.subject ?? '',
                })}
              </p>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted">
                {week.complaints.map((why) => (
                  <li key={why}>{why}</li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
