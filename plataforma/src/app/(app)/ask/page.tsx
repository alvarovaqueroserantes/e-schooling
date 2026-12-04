'use client'

import { useState } from 'react'
import { Button, ErrorLine, input, useAction } from '@/components/Actions'
import { PageHeader, Empty } from '@/components/Frame'
import {
  questions,
  product,
  type CitedSource,
  type Part,
  type Answer,
} from '@/lib/api'
import { useData } from '@/lib/data'
import { t } from '@/i18n'

/**
 * Asking about the material.
 *
 * What sets it apart from asking anything else is that here every claim carries
 * the minute of the video it comes from, and it opens. If the material does not
 * answer, it says so instead of padding with whatever the model knows on its
 * own.
 */
export default function Ask() {
  const { data: subjects } = useData(() => product.subjects())
  const { busy, error, run } = useAction()
  const [text, setText] = useState('')
  const [where, setWhere] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const question = text.trim()
    if (!question) return
    await run(async () => {
      setAnswer(await questions.ask(question, where || undefined))
    })
  }

  return (
    <>
      <PageHeader
        heading={t('ask.title')}
        description={t('ask.subtitle')}
      />

      <form onSubmit={submit} className="max-w-2xl space-y-4">
        <label className="block">
          <span className="sr-only">{t('ask.yourQuestion')}</span>
          <textarea
            rows={2}
            required
            maxLength={500}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className={`${input} mt-0 text-lg`}
            placeholder={t('ask.placeholder')}
          />
        </label>

        <div className="flex flex-wrap items-center gap-3">
          {subjects && subjects.length > 1 && (
            <label className="text-sm text-muted">
              <span className="sr-only">{t('ask.whereToSearch')}</span>
              <select
                value={where}
                onChange={(e) => setWhere(e.target.value)}
                className="rounded-soft border border-line bg-surface px-3 py-2 text-sm"
              >
                <option value="">{t('ask.allMaterial')}</option>
                {subjects.map((a) => (
                  <option key={a.id} value={a.id}>
                    {t('ask.onlyIn', { subject: a.name })}
                  </option>
                ))}
              </select>
            </label>
          )}
          <Button type="submit" tone="primary" busy={busy}>
            {t('ask.submit')}
          </Button>
          {busy && (
            <span aria-live="polite" className="text-sm text-muted">
              {t('ask.working')}
            </span>
          )}
        </div>

        <ErrorLine message={error} />
      </form>

      {answer && <AnswerView answer={answer} />}

      {!answer && !busy && (
        <div className="mt-10 max-w-2xl">
          <Empty heading={t('ask.emptyTitle')}>
            {t('ask.emptyText')}
          </Empty>
        </div>
      )}
    </>
  )
}

function AnswerView({ answer }: { answer: Answer }) {
  const byNumber = new Map(answer.sources.map((f) => [f.n, f]))

  return (
    <section className="mt-10 max-w-2xl" aria-live="polite">
      <h2 className="sr-only">{t('ask.answer')}</h2>

      {answer.blocks.map((b, i) => (
        <p key={i} className="my-4 text-lg leading-relaxed">
          {b.parts.map((part, j) => (
            <Piece key={j} part={part} source={part.t === 'source' ? byNumber.get(part.n) : undefined} />
          ))}
        </p>
      ))}

      {/* A model inventing a citation is not hypothetical: the whole of
          phase 2 of this project is about that. When it happens, it is said. */}
      {answer.invented.length > 0 && (
        <p className="mt-6 rounded-card border border-clay/40 bg-surface p-4 text-sm leading-relaxed text-clay">
          {t(answer.invented.length === 1 ? 'ask.madeUpOne' : 'ask.madeUpMany', {
            refs: answer.invented.map((n) => `[${n}]`).join(' '),
          })}
        </p>
      )}

      {answer.sources.length > 0 && (
        <>
          <h3 className="mt-10 text-xl">{t('ask.sourcesTitle')}</h3>
          <ol className="mt-4 space-y-4">
            {answer.sources.map((f) => (
              <li key={f.n} id={`source-${f.n}`} className="flex gap-3">
                <span className="tabular mt-0.5 shrink-0 text-sm text-forest/60">[{f.n}]</span>
                <div className="min-w-0">
                  <p className="leading-relaxed text-muted">“{f.text}”</p>
                  <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                    {f.link ? (
                      <a
                        href={f.link}
                        target="_blank"
                        rel="noreferrer"
                        className="text-forest underline decoration-forest/30 underline-offset-4 transition-colors hover:decoration-forest"
                      >
                        {f.heading}
                        {f.mark && <span className="tabular"> · {f.mark}</span>}
                      </a>
                    ) : (
                      <span className="text-muted">{f.heading}</span>
                    )}
                    <span className="tabular text-muted">
                      {t('ask.similarity', { score: f.similarity.toFixed(2) })}
                    </span>
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </>
      )}

      <p className="mt-8 text-sm leading-relaxed text-muted">
        {t('ask.searchedWith', {
          terms: answer.search_terms.map((term) => `“${term}”`).join(', '),
        })}
      </p>
    </section>
  )
}

/**
 * The citation, as a footnote marker and not as a pill.
 *
 * Tried both ways: a filled pill in the middle of a paragraph leaves a gap
 * before the punctuation that follows — "...of the king  1 ." — and breaks the
 * reading. The superscript is the convention anyone recognises from a book, and
 * it does not disturb the rhythm of the sentence.
 */
function Piece({ part, source }: { part: Part; source?: CitedSource }) {
  if (part.t === 'text') return <>{part.v}</>
  return (
    <sup>
      <a
        href={`#source-${part.n}`}
        className="tabular rounded-soft px-0.5 text-xs text-forest underline decoration-forest/40 underline-offset-2 transition-colors hover:bg-tint hover:decoration-forest"
        title={
          source
            ? `${source.heading ?? ''}${source.mark ? ` · ${source.mark}` : ''}`
            : undefined
        }
      >
        <span className="sr-only">{t('ask.sourceRef')}</span>
        {part.n}
      </a>
    </sup>
  )
}
