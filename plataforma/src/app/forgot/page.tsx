import Link from 'next/link'
import { t } from '@/i18n'

/**
 * I have forgotten my password.
 *
 * There is no form, and that is the decision. No email is sent — that part is
 * still with the lawyer — and nothing pretends otherwise: the page says what to
 * do and why it is enough. Whoever is locked out owns this machine, and running
 * something on your own computer proves it is you better than receiving a
 * message in an inbox that might be open in three other places.
 *
 * An email field here would be worse than useless: it would look as if
 * something were on its way.
 */
export default function Forgot() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <header className="border-b border-line px-6 py-5">
        <Link href="/" className="text-lg font-medium">
          {t('app.name')}
        </Link>
      </header>

      <main className="flex flex-1 items-center justify-center px-6 py-16">
        <div className="w-full max-w-lg">
          <h1 className="text-3xl">{t('forgot.title')}</h1>
          <p className="mt-3 leading-relaxed text-muted">{t('forgot.noEmail')}</p>

          <ol className="mt-8 space-y-5">
            <li className="leading-relaxed">
              <span className="text-sm text-muted">{t('forgot.step1')}</span>
              <pre className="tabular mt-2 overflow-x-auto rounded-soft border border-line bg-surface px-3 py-2.5 text-sm">
{`uv run python e-schooling/tools/account.py \\
  --email you@example.com --reset`}
              </pre>
            </li>
            <li className="leading-relaxed">
              <span className="text-sm text-muted">{t('forgot.step2')}</span>
            </li>
          </ol>

          <p className="mt-8 rounded-soft border border-line bg-surface px-3 py-2.5 text-sm leading-relaxed text-muted">
            {t('forgot.warning')}
          </p>

          <p className="mt-6 text-sm text-muted">
            <Link href="/sign-in" className="font-medium text-forest underline-offset-4 hover:underline">
              {t('forgot.back')}
            </Link>
          </p>
        </div>
      </main>
    </div>
  )
}
