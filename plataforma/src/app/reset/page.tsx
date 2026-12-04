'use client'

import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { actions, ApiError } from '@/lib/api'
import { t } from '@/i18n'

/**
 * Setting a new password, with the one-time link.
 *
 * Whether the link works is asked **before** the form is shown. Someone who
 * arrives with an expired one has to find out before thinking up a password,
 * not after typing it twice.
 *
 * And the warning that this closes every open session comes before pressing
 * the button, not when you go back to your phone and find yourself signed out.
 */
function Form() {
  const router = useRouter()
  const token = useSearchParams().get('t') ?? ''
  const [valid, setValid] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [done, setDone] = useState(false)

  useEffect(() => {
    if (!token) {
      setValid(false)
      return
    }
    actions
      .resetValid(token)
      .then((r) => setValid(r.valid))
      .catch(() => setValid(false))
  }, [token])

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(null)
    const data = new FormData(e.currentTarget)
    const password = String(data.get('password') ?? '')
    if (password !== String(data.get('repeat') ?? '')) {
      setError(t('reset.mismatch'))
      return
    }
    if (password.length < 8) {
      setError(t('signIn.tooShort'))
      return
    }
    setSubmitting(true)
    try {
      await actions.resetPassword(token, password)
      setDone(true)
      setTimeout(() => router.push('/sign-in'), 2500)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t('signIn.retry'))
    } finally {
      setSubmitting(false)
    }
  }

  if (valid === null) return <p className="text-muted">{t('common.loading')}</p>
  if (done) {
    return (
      <>
        <h1 className="text-3xl">{t('reset.doneTitle')}</h1>
        <p className="mt-3 leading-relaxed text-muted">{t('reset.doneText')}</p>
      </>
    )
  }
  if (!valid) {
    return (
      <>
        <h1 className="text-3xl">{t('reset.expiredTitle')}</h1>
        <p className="mt-3 leading-relaxed text-muted">{t('reset.expiredText')}</p>
        <p className="mt-6 text-sm text-muted">
          <Link href="/forgot" className="font-medium text-forest underline-offset-4 hover:underline">
            {t('reset.howAgain')}
          </Link>
        </p>
      </>
    )
  }

  return (
    <>
      <h1 className="text-3xl">{t('reset.title')}</h1>
      <p className="mt-3 leading-relaxed text-muted">{t('reset.closesSessions')}</p>

      <form onSubmit={submit} className="mt-8 space-y-5" noValidate>
        <div>
          <label htmlFor="password" className="block text-sm font-medium">
            {t('reset.newPassword')}
          </label>
          <input
            id="password"
            name="password"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            autoFocus
            className="mt-2 w-full rounded-soft border border-line bg-surface px-3 py-2.5 outline-none focus-visible:border-forest"
          />
          <p className="mt-2 text-sm text-muted">{t('signIn.passwordHint')}</p>
        </div>

        <div>
          <label htmlFor="repeat" className="block text-sm font-medium">
            {t('reset.repeat')}
          </label>
          <input
            id="repeat"
            name="repeat"
            type="password"
            required
            autoComplete="new-password"
            className="mt-2 w-full rounded-soft border border-line bg-surface px-3 py-2.5 outline-none focus-visible:border-forest"
          />
        </div>

        <div aria-live="polite">
          {error && (
            <p className="rounded-soft border border-danger/30 bg-danger/5 px-3 py-2.5 text-sm text-danger">
              {error}
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-card bg-forest px-6 py-3 font-medium text-white transition-colors hover:bg-forest-deep disabled:opacity-60"
        >
          {submitting ? t('common.loading') : t('reset.submit')}
        </button>
      </form>
    </>
  )
}

export default function Reset() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <header className="border-b border-line px-6 py-5">
        <Link href="/" className="text-lg font-medium">
          {t('app.name')}
        </Link>
      </header>
      <main className="flex flex-1 items-center justify-center px-6 py-16">
        {/* `useSearchParams` requires a Suspense boundary in the static build. */}
        <div className="w-full max-w-sm">
          <Suspense fallback={<p className="text-muted">{t('common.loading')}</p>}>
            <Form />
          </Suspense>
        </div>
      </main>
    </div>
  )
}
