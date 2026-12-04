'use client'

import { useEffect, useRef, useState } from 'react'
import { t } from '@/i18n'

type Tone = 'primary' | 'soft' | 'quiet'

const TONES: Record<Tone, string> = {
  primary:
    'bg-forest text-paper hover:bg-forest-deep disabled:bg-forest/40 disabled:text-paper/70',
  soft:
    'border border-line bg-surface hover:border-forest/40 hover:bg-tint disabled:text-muted/50',
  quiet: 'text-forest hover:bg-tint disabled:text-muted/50',
}

export function Button({
  tone = 'soft',
  busy = false,
  children,
  className = '',
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { tone?: Tone; busy?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || busy}
      // `aria-busy` instead of changing the text to "Loading…": screen reader
      // users are told all the same and the button does not change size when
      // pressed.
      aria-busy={busy || undefined}
      className={`rounded-soft px-4 py-2 text-sm transition-colors disabled:cursor-not-allowed ${TONES[tone]} ${className}`}
    >
      {children}
    </button>
  )
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: React.ReactNode
}) {
  return (
    <label className="block">
      <span className="block text-sm text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-xs leading-relaxed text-muted">{hint}</span>}
    </label>
  )
}

export const input =
  'mt-1.5 w-full rounded-soft border border-line bg-surface px-3 py-2 leading-relaxed placeholder:text-muted/60'

/**
 * Confirmation for what cannot be undone.
 *
 * Approving a week is, in practice, irreversible: once it is approved its
 * material is generated and the child sees it on their link. Unapproving it
 * later does not erase what they already read.
 *
 * A native `<dialog>` is used and not a div: it brings focus trapping, closing
 * with Escape and an inert background without writing any of that by hand, which
 * is exactly where home-made dialogs fail.
 */
export function Confirm({
  isOpen,
  heading,
  children,
  accept,
  onAccept,
  onCancel,
  busy = false,
}: {
  isOpen: boolean
  heading: string
  children: React.ReactNode
  accept: string
  onAccept: () => void
  onCancel: () => void
  busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (isOpen && !d.open) d.showModal()
    if (!isOpen && d.open) d.close()
  }, [isOpen])

  return (
    <dialog
      ref={ref}
      onClose={onCancel}
      className="max-w-md rounded-card border border-line bg-surface p-6 text-ink backdrop:bg-ink/25 open:mx-auto open:my-auto"
    >
      <h2 className="text-xl">{heading}</h2>
      <div className="mt-3 leading-relaxed text-muted">{children}</div>
      <div className="mt-6 flex justify-end gap-3">
        <Button tone="quiet" onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button tone="primary" onClick={onAccept} busy={busy}>
          {accept}
        </Button>
      </div>
    </dialog>
  )
}

/** An action's failure, said where it happened and not in a corner. */
export function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="alert" className="mt-3 text-sm leading-relaxed text-danger">
      {message}
    </p>
  )
}

/** An action's state: busy, error, and the trigger. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(fn: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setError(null)
    try {
      await fn()
      return true
    } catch (e) {
      setError(e instanceof Error ? e.message : t('common.somethingWrong'))
      return false
    } finally {
      setBusy(false)
    }
  }

  return { busy, error, run, clear: () => setError(null) }
}
