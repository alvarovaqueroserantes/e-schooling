'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { api, ApiError } from '@/lib/api'
import { t } from '@/i18n'

/**
 * Signing in and signing up.
 *
 * One form with two modes, because at this scale a separate screen for signing
 * up only adds a click. The second mode exists only where the installation
 * allows sign-up: on the internet it does not, and accounts are made by whoever
 * runs it.
 *
 * Details that matter and are usually forgotten: the fields carry `autocomplete`
 * so the password manager can do its job, the error sits next to the field and is
 * announced with `aria-live`, and on failure focus returns to the first field
 * with a problem instead of leaving the user hunting for it.
 */
export default function SignIn() {
  const router = useRouter()
  const [mode, setMode] = useState<'signIn' | 'register'>('signIn')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Unknown until the BFF says, and nothing about sign-up is shown until then:
  // offering "Create one" for a moment and taking it away reads as a glitch.
  const [signupOpen, setSignupOpen] = useState<boolean | null>(null)
  const emailRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    // A BFF that does not answer leaves it unknown: signing in will say why.
    api
      .config()
      .then((config) => setSignupOpen(config.signup_open))
      .catch(() => {})
  }, [])

  const registering = mode === 'register' && signupOpen === true

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(null)
    const data = new FormData(e.currentTarget)
    const email = String(data.get('email') ?? '').trim()
    const password = String(data.get('password') ?? '')

    if (registering && password.length < 8) {
      setError(t('signIn.tooShort'))
      return
    }

    setSubmitting(true)
    try {
      if (registering) {
        await api.register(email, password)
        // Signing up does not sign in, so that its answer is the same whether
        // or not the email was taken. Signing in with the password just chosen
        // is what tells them apart, and only to someone who knows it.
        await api.signIn(email, password).catch((err: unknown) => {
          throw err instanceof ApiError && err.status === 401
            ? new ApiError(401, t('signIn.registerFailed'))
            : err
        })
      } else {
        await api.signIn(email, password)
      }
      router.push('/today')
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t('signIn.retry'),
      )
      emailRef.current?.focus()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line">
        <div className="mx-auto max-w-5xl px-6 py-5">
          <Link href="/" className="font-serif text-xl text-forest-deep">
            {t('app.name')}
          </Link>
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-6 py-16">
        <div className="w-full max-w-sm">
          <h1 className="text-3xl">{t(registering ? 'signIn.createTitle' : 'signIn.title')}</h1>
          <p className="mt-3 leading-relaxed text-muted">
            {t(registering ? 'signIn.createWelcome' : 'signIn.welcome')}
          </p>

          <form onSubmit={submit} className="mt-8 space-y-5" noValidate>
            <div>
              <label htmlFor="email" className="block text-sm font-medium">
                {t('signIn.email')}
              </label>
              <input
                ref={emailRef}
                id="email"
                name="email"
                type="email"
                required
                autoComplete="email"
                spellCheck={false}
                autoFocus
                className="mt-2 w-full rounded-soft border border-line bg-surface px-3 py-2.5 outline-none focus-visible:border-forest"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium">
                {t('signIn.password')}
              </label>
              <input
                id="password"
                name="password"
                type="password"
                required
                minLength={registering ? 8 : undefined}
                autoComplete={registering ? 'new-password' : 'current-password'}
                className="mt-2 w-full rounded-soft border border-line bg-surface px-3 py-2.5 outline-none focus-visible:border-forest"
              />
              {registering && (
                <p className="mt-2 text-sm text-muted">{t('signIn.passwordHint')}</p>
              )}
            </div>

            {/* aria-live: the error appears after submitting, so it has to be
                announced to anyone not looking at the screen. */}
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
              {submitting
                ? t('common.loading')
                : t(registering ? 'signIn.submitCreate' : 'signIn.submit')}
            </button>
          </form>

          {/* Only when signing in: when signing up there is no password to
              remember yet, and the link would only get in the way. */}
          {!registering && (
            <p className="mt-6 text-sm text-muted">
              <Link
                href="/forgot"
                className="rounded-soft font-medium text-forest underline-offset-4 hover:underline"
              >
                {t('signIn.forgot')}
              </Link>
            </p>
          )}

          {signupOpen === true && (
            <p className="mt-6 text-sm text-muted">
              {t(registering ? 'signIn.alreadyQuestion' : 'signIn.firstTimeQuestion')}{' '}
              <button
                type="button"
                onClick={() => {
                  setMode(registering ? 'signIn' : 'register')
                  setError(null)
                }}
                className="rounded-soft font-medium text-forest underline-offset-4 hover:underline"
              >
                {t(registering ? 'signIn.goSignIn' : 'signIn.goCreate')}
              </button>
            </p>
          )}
          {signupOpen === false && (
            <p className="mt-6 text-sm text-muted">{t('signIn.closedHint')}</p>
          )}
        </div>
      </main>
    </div>
  )
}
