'use client'

import Link from 'next/link'
import { useState } from 'react'
import { Button, Confirm, ErrorLine, useAction } from '@/components/Actions'
import { State, PageHeader, Empty } from '@/components/Frame'
import { actions, product, type Child } from '@/lib/api'
import { useData } from '@/lib/data'
import { t } from '@/i18n'

export default function Children() {
  const { data, error, loading, reload } = useData(() => product.children())

  return (
    <>
      <PageHeader
        heading={t('children.title')}
        description={t('children.subtitle')}
      />

      <Link
        href="/children/new"
        className="mb-8 inline-block rounded-soft bg-forest px-4 py-2 text-sm text-paper transition-colors hover:bg-forest-deep"
      >
        {t('children.add')}
      </Link>

      <State
        loading={loading}
        error={error}
        empty={
          !loading && !error && data?.length === 0 ? (
            <Empty heading={t('children.emptyTitle')}>
              {t('children.emptyText')}
            </Empty>
          ) : null
        }
      >
        <ul className="space-y-5">
          {data?.map((child) => (
            <li key={child.id}>
              <ChildCard child={child} onChange={reload} />
            </li>
          ))}
        </ul>
      </State>
    </>
  )
}

function ChildCard({ child, onChange }: { child: Child; onChange: () => void }) {
  return (
    <article className="rounded-card border border-line bg-surface p-6">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="text-2xl">{child.name}</h2>
        <span className="tabular text-sm text-muted">
          {t('common.years', { age: child.age })}
          {child.language ? ` · ${child.language}` : ''}
        </span>
      </div>

      {child.description && (
        <p className="mt-3 max-w-2xl leading-relaxed text-muted">{child.description}</p>
      )}

      {child.interests.length > 0 && (
        <ul className="mt-4 flex flex-wrap gap-2">
          {child.interests.map((i) => (
            <li key={i} className="rounded-soft bg-tint px-2.5 py-1 text-sm text-forest-deep">
              {i}
            </li>
          ))}
        </ul>
      )}

      <Access child={child} onChange={onChange} />
      <DeleteChild child={child} onChange={onChange} />
    </article>
  )
}

/**
 * The link the child comes in with.
 *
 * What it is gets said out loud — a secret address, not a password — because
 * using it well depends on that. It has been documented that way from the start,
 * and hiding it in the interface would contradict it.
 */
function Access({ child, onChange }: { child: Child; onChange: () => void }) {
  const [copied, setCopied] = useState(false)
  const [rotating, setRotating] = useState(false)
  const { busy, error, run } = useAction()

  async function copy() {
    if (!child.link) return
    await navigator.clipboard.writeText(child.link)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  async function generate() {
    const ok = await run(() => actions.grantAccess(child.id))
    setRotating(false)
    if (ok) onChange()
  }

  async function revoke() {
    const ok = await run(() => actions.revokeAccess(child.id))
    if (ok) onChange()
  }

  if (!child.has_access || !child.link) {
    return (
      <div className="mt-5 border-t border-line pt-5">
        <p className="text-sm leading-relaxed text-muted">
          {t('children.noLink')}
        </p>
        <ErrorLine message={error} />
        <Button className="mt-3" onClick={generate} busy={busy}>
          {t('children.createLink')}
        </Button>
      </div>
    )
  }

  return (
    <div className="mt-5 border-t border-line pt-5">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">
        {t('children.linkTitle')}
      </h3>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <code className="min-w-0 flex-1 truncate rounded-soft bg-tint px-3 py-2 text-sm text-forest-deep">
          {child.link}
        </code>
        <Button onClick={copy}>{t(copied ? 'common.copied' : 'common.copy')}</Button>
      </div>
      <p aria-live="polite" className="sr-only">
        {copied ? t('common.copiedAnnounce') : ''}
      </p>
      <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted">
        {t('children.linkExplain')}
      </p>

      <ErrorLine message={error} />

      <div className="mt-3 flex flex-wrap gap-3">
        <Button tone="quiet" onClick={() => setRotating(true)} busy={busy && rotating}>
          {t('children.rotate')}
        </Button>
        <Button tone="quiet" onClick={revoke} busy={busy && !rotating}>
          {t('children.revoke')}
        </Button>
      </div>

      {/* Rotating invalidates the old one instantly: if your child has it
          open on an iPad, it stops working. Warned before, not after. */}
      <Confirm
        isOpen={rotating}
        heading={t('children.rotateTitle')}
        accept={t('children.rotateAccept')}
        onAccept={generate}
        onCancel={() => setRotating(false)}
        busy={busy}
      >
        {t('children.rotateText')}
      </Confirm>
    </div>
  )
}

/**
 * Deleting a child.
 *
 * Document 05 asks to be able to delete what was generated, and for it to be one
 * action and not a list of steps: a delete that needs you to remember seven
 * places leaves traces in six. What goes and what stays is said before asking,
 * with numbers.
 */
function DeleteChild({ child, onChange }: { child: Child; onChange: () => void }) {
  const [isOpen, setIsOpen] = useState(false)
  const [withMaterial, setWithMaterial] = useState(false)
  const { busy, error, run } = useAction()
  const materials = child.materials ?? 0
  const subjects = child.subjects ?? 0

  async function remove() {
    const ok = await run(() => actions.deleteChild(child.id, withMaterial))
    setIsOpen(false)
    setWithMaterial(false)
    if (ok) onChange()
  }

  return (
    <div className="mt-5 border-t border-line pt-5">
      <ErrorLine message={error} />
      <button
        type="button"
        onClick={() => setIsOpen(true)}
        className="rounded-soft px-3 py-1.5 text-sm text-danger transition-colors hover:bg-danger/10"
      >
        {t('children.delete', { name: child.name })}
      </button>

      <Confirm
        isOpen={isOpen}
        heading={t('children.deleteTitle', { name: child.name })}
        accept={t('children.deleteAccept')}
        onAccept={remove}
        onCancel={() => setIsOpen(false)}
        busy={busy}
      >
        <p>
          {t('children.deleteText', {
            subjects:
              subjects === 1
                ? t('children.deleteOneSubject')
                : t('children.deleteNSubjects', { count: subjects }),
          })}
        </p>

        {/* Both paths cost something, so the family decides: keeping the
            material leaves a notebook the product no longer knows how to teach,
            and deleting it throws away hours of downloading that do not come
            back. What is not acceptable is deciding for them without saying
            so. */}
        {materials > 0 && (
          <label className="mt-4 flex gap-3 rounded-card border border-line p-3">
            <input
              type="checkbox"
              checked={withMaterial}
              onChange={(e) => setWithMaterial(e.target.checked)}
              className="mt-1 shrink-0 accent-[var(--danger)]"
            />
            <span className="text-sm leading-relaxed">
              {t('children.deleteMaterialLabel', { count: materials })}
              <span className="mt-1 block text-muted">
                {t('children.deleteMaterialHint')}
              </span>
            </span>
          </label>
        )}
      </Confirm>
    </div>
  )
}
