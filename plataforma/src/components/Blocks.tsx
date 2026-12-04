'use client'

import type { Block, Reliability } from '@/lib/api'
import { t, type Key } from '@/i18n'

/**
 * Renders what the server already classified.
 *
 * There is no Markdown renderer here, and that is on purpose: a language model
 * wrote this text, so turning it into HTML in the browser would hand it a way to
 * inject markup. The BFF delivers blocks with a kind, and React escapes the text
 * on its own.
 */
type Bullet = {
  text: string
  reliability: Reliability | null
  proofs: Extract<Block, { kind: 'quote' | 'unsupported' }>[]
}

export function Blocks({ blocks }: { blocks: Block[] }) {
  const out: React.ReactNode[] = []
  let bullets: Bullet[] = []

  // Headings cannot skip levels: a document whose highest heading is `###`
  // must not start at <h4>, because anyone navigating by headings hits a gap.
  // The highest level in the document is computed and everything is shifted so
  // that one becomes <h2> — <h1> belongs to the screen, not to the text.
  const levels = blocks.flatMap((b) => (b.kind === 'heading' ? [b.level] : []))
  const offset = levels.length ? Math.min(...levels) - 1 : 0

  const closeList = (key: string) => {
    if (bullets.length === 0) return
    out.push(
      <ul key={key} className="my-5 space-y-5">
        {bullets.map((p, i) => (
          <li key={i} className="ml-5 list-disc leading-relaxed marker:text-forest/40">
            <RichText text={p.text} />
            {p.reliability && <Badge reliability={p.reliability} />}
            {p.proofs.map((proof, j) =>
              proof.kind === 'quote' ? (
                <Quote key={j} quote={proof} />
              ) : (
                <Unsupported key={j} warning={proof} />
              ),
            )}
          </li>
        ))}
      </ul>,
    )
    bullets = []
  }

  blocks.forEach((b, i) => {
    // The quote following an idea belongs *to* that idea: it goes inside its
    // bullet and not loose behind it. Otherwise each quote breaks the list into
    // a one-item fragment and it stops reading as an enumeration.
    if ((b.kind === 'quote' || b.kind === 'unsupported') && bullets.length > 0) {
      bullets[bullets.length - 1].proofs.push(b)
      return
    }
    if (b.kind === 'bullet') {
      bullets.push({ text: b.text, reliability: b.reliability, proofs: [] })
      return
    }
    closeList(`list-${i}`)

    switch (b.kind) {
      case 'heading': {
        const level = Math.min(Math.max(b.level - offset, 1), 3)
        const Tag = (['h2', 'h3', 'h4'][level - 1] ?? 'h4') as 'h2' | 'h3' | 'h4'
        const size = ['text-2xl mt-10', 'text-xl mt-9', 'text-lg mt-8'][level - 1]
        out.push(
          <Tag key={i} className={`${size} first:mt-0`}>
            {b.text}
          </Tag>,
        )
        break
      }
      case 'paragraph':
        out.push(
          <p key={i} className="my-4 leading-relaxed">
            <RichText text={b.text} />
            {b.reliability && <Badge reliability={b.reliability} />}
          </p>,
        )
        break
      case 'quote':
        out.push(<Quote key={i} quote={b} />)
        break
      case 'unsupported':
        out.push(<Unsupported key={i} warning={b} />)
        break
      case 'table':
        out.push(<Table key={i} table={b} />)
        break
      case 'aside':
        out.push(
          <p key={i} className="my-4 border-l-2 border-line pl-4 leading-relaxed text-muted">
            <RichText text={b.text} />
          </p>,
        )
        break
    }
  })
  closeList('list-final')

  return <>{out}</>
}

/**
 * The warning that an idea is not in the material.
 *
 * It is rendered with the same weight as a quote, not hidden in small print:
 * this is the case where the model made something up, and it is exactly what the
 * adult needs to see before teaching the class.
 */
function Unsupported({ warning }: { warning: Extract<Block, { kind: 'unsupported' }> }) {
  return (
    <div className="my-3 rounded-card border border-clay/40 bg-surface p-4 text-sm leading-relaxed">
      <strong className="text-clay">{t('blocks.unsupportedStrong')}</strong>{' '}
      <span className="text-muted">
        {warning.text || t('blocks.unsupportedText')}{' '}
        {t('blocks.unsupportedScore', { score: warning.similarity.toFixed(2) })}
      </span>
    </div>
  )
}

/**
 * The anchored quote: the exact text of the source and the minute it is said.
 *
 * Being clickable is not decoration. The whole of phase 2 of this project went
 * into stopping the model inventing its citations; the conclusion was to take
 * that job away from it and have the code find the passage. Being able to open
 * the video at the exact second is what turns that decision into something the
 * reader can check, which was the point.
 */
// What the link promises. A chapter never gets here — it has no link — but
// “open at the minute” over a page number was wrong from the moment PDFs
// arrived, and it is the tooltip a screen reader announces.
const OPENS_AT: Record<string, Key> = {
  time: 'blocks.openAtMinute',
  page: 'blocks.openAtPage',
  section: 'blocks.openAtPassage',
}

function Quote({
  quote,
}: {
  quote: Extract<Block, { kind: 'quote' }>
}) {
  const content = (
    <>
      <span className="leading-relaxed">“{quote.text}”</span>
      <span className="mt-2 flex items-center gap-2 text-sm">
        <span className="tabular rounded-soft bg-tint px-1.5 py-0.5 text-forest-deep">
          {quote.mark}
        </span>
        <span className="tabular text-muted">
          {t('blocks.similarity', { score: quote.similarity.toFixed(2) })}
        </span>
      </span>
    </>
  )

  return (
    <blockquote className="my-4 border-l-2 border-forest/30 pl-4">
      {quote.link ? (
        <a
          href={quote.link}
          target="_blank"
          rel="noreferrer"
          className="block rounded-soft text-muted transition-colors hover:text-ink"
          // A recording is the one source whose verb differs from its
          // position's: it shares `[12:34]` with a video and is played rather
          // than opened. Asked separately, and not by folding the source into
          // the map above, because “page” there would mean a PDF's page and a
          // web page at the same time.
          title={t(
            quote.source === 'recording'
              ? 'blocks.playFromHere'
              : (OPENS_AT[quote.position ?? 'time'] ?? 'blocks.openAtMinute'),
          )}
        >
          {content}
        </a>
      ) : (
        <span className="block text-muted">{content}</span>
      )}
    </blockquote>
  )
}

/**
 * The activity record's table.
 *
 * It is the document that in New York, Pennsylvania or Ohio has to be shown to
 * an evaluator, so it is rendered as a real table — with the header associated
 * to its cells — and not as a grid of divs: a screen reader has to be able to
 * walk it by column.
 */
function Table({ table }: { table: Extract<Block, { kind: 'table' }> }) {
  return (
    <div className="my-6 overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            {table.header.map((c, i) => (
              <th
                key={i}
                scope="col"
                className="border-b border-line px-3 py-2 text-left font-semibold text-forest-deep"
              >
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td
                  key={j}
                  className="tabular border-b border-line/60 px-3 py-2 align-top leading-relaxed"
                >
                  <RichText text={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The pedagogical model's reliability badge: verified or disputed. */
function Badge({ reliability }: { reliability: Reliability }) {
  const disputed = reliability.level === 'disputed'
  return (
    <span
      className={`ml-2 whitespace-nowrap rounded-soft px-1.5 py-0.5 align-middle text-xs ${
        disputed ? 'border border-clay/50 text-clay' : 'bg-tint text-forest-deep'
      }`}
      title={reliability.nuance ?? undefined}
    >
      {t(disputed ? 'blocks.disputed' : 'blocks.verifiable')}
    </span>
  )
}

/**
 * Bold and links, without rendering HTML.
 *
 * Guides use `**` for emphasis and the record writes its sources as Markdown
 * links; losing either would flatten the reading and strip the report of exactly
 * what makes it checkable. But this is still not a renderer: two known shapes are
 * split out, React escapes each piece, and the `href` is filtered by scheme so a
 * model cannot slip in `javascript:`.
 */
const LINK = /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g

function RichText({ text }: { text: string }) {
  const pieces: React.ReactNode[] = []
  let cursor = 0
  let key = 0

  for (const match of text.matchAll(LINK)) {
    const start = match.index ?? 0
    if (start > cursor) pieces.push(<Bold key={key++} text={text.slice(cursor, start)} />)
    pieces.push(
      <a
        key={key++}
        href={match[2]}
        target="_blank"
        rel="noreferrer"
        className="text-forest underline decoration-forest/30 underline-offset-4 transition-colors hover:decoration-forest"
      >
        {match[1]}
      </a>,
    )
    cursor = start + match[0].length
  }
  if (cursor < text.length) pieces.push(<Bold key={key++} text={text.slice(cursor)} />)
  return <>{pieces}</>
}

function Bold({ text }: { text: string }) {
  return (
    <>
      {text.split('**').map((chunk, i) =>
        i % 2 === 1 ? (
          <strong key={i} className="font-semibold text-forest-deep">
            {chunk}
          </strong>
        ) : (
          <span key={i}>{chunk}</span>
        ),
      )}
    </>
  )
}
