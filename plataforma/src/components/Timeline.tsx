'use client'

import { useState } from 'react'
import { Button, ErrorLine, useAction } from '@/components/Actions'
import { actions, product } from '@/lib/api'
import { useTasks } from '@/lib/tasks'
import { t } from '@/i18n'

/**
 * The subject's dated events.
 *
 * Gathering is a task because it reads every source; opening is a fetch because
 * the page is served built. Nothing here is dated by the model — the copy says
 * so, because a printed timeline reads as authority and this one is only
 * authoritative about the dates.
 */
export function Timeline({ subjectId }: { subjectId: string }) {
  const { refresh } = useTasks()
  const [asked, setAsked] = useState(false)
  const { busy, error, run } = useAction()

  async function build() {
    if (await run(() => actions.buildTimeline(subjectId))) {
      setAsked(true)
      refresh()
    }
  }

  async function open() {
    await run(async () => {
      const url = await product.timeline(subjectId)
      window.open(url, '_blank', 'noreferrer')
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    })
  }

  return (
    <section className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('timeline.title')}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">
        {t('timeline.text')}
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button tone="primary" busy={busy} onClick={build}>
          {t('timeline.build')}
        </Button>
        {/* Open, not preview: it is a page to print, and one that has never
            been gathered answers 404 rather than showing an empty frame. */}
        <Button busy={busy} onClick={open}>
          {t('timeline.open')}
        </Button>
        {asked && !busy && (
          <span className="text-sm text-muted">{t('timeline.building')}</span>
        )}
      </div>
      <ErrorLine message={error} />
    </section>
  )
}
