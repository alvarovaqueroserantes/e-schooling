import Link from 'next/link'
import { t } from '@/i18n'

/**
 * The public landing page.
 *
 * The copy follows document 01's positioning, including the uncomfortable part:
 * we are not the first to use AI for homeschooling, that ground is taken. What
 * we found in no competitor is the combination of freely chosen sources + full
 * sequencing + the data staying at home. Promising magic would be easier and
 * less true.
 *
 * The tone follows from a decision already in the code: the AI proposes, the
 * adult decides. That is why the subject is always "you".
 *
 * It is a Server Component, which is why `t()` is a function and not a hook: a
 * hook would force it to become a client component for nothing.
 */

const STEPS = ['1', '2', '3'] as const
const DIFFERENCES = ['1', '2', '3'] as const

export default function Landing() {
  return (
    <div className="min-h-dvh">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-5">
          <span className="font-serif text-xl text-forest-deep">{t('app.name')}</span>
          <Link
            href="/sign-in"
            className="rounded-soft px-4 py-2 text-sm font-medium text-forest transition-colors hover:bg-tint"
          >
            {t('landing.signIn')}
          </Link>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-5xl px-6 pt-20 pb-24">
          <h1 className="max-w-3xl text-5xl leading-[1.1] sm:text-6xl">
            {t('landing.heroTitle')}
          </h1>
          <p className="mt-7 max-w-2xl text-lg leading-relaxed text-muted">
            {t('landing.heroText')}
          </p>
          <div className="mt-10 flex flex-wrap items-center gap-4">
            <Link
              href="/sign-in"
              className="rounded-card bg-forest px-6 py-3 font-medium text-white transition-colors hover:bg-forest-deep"
            >
              {t('landing.signIn')}
            </Link>
            <a
              href="#how-it-works"
              className="rounded-card px-4 py-3 text-muted transition-colors hover:text-ink"
            >
              {t('landing.seeHow')}
            </a>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="border-y border-line bg-surface">
          <div className="mx-auto max-w-5xl px-6 py-20">
            <h2 className="text-3xl">{t('landing.stepsTitle')}</h2>
            <ol className="mt-12 grid gap-10 sm:grid-cols-3">
              {STEPS.map((n) => (
                <li key={n}>
                  <span className="tabular text-sm text-muted">0{n}</span>
                  <h3 className="mt-3 text-xl">
                    {t(`landing.step${n}Title` as 'landing.step1Title')}
                  </h3>
                  <p className="mt-3 leading-relaxed text-muted">
                    {t(`landing.step${n}Text` as 'landing.step1Text')}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Citations */}
        <section className="mx-auto max-w-5xl px-6 py-20">
          <div className="grid items-start gap-12 md:grid-cols-2">
            <div>
              <h2 className="text-3xl">{t('landing.citesTitle')}</h2>
              <p className="mt-5 leading-relaxed text-muted">{t('landing.citesText1')}</p>
              <p className="mt-4 leading-relaxed text-muted">{t('landing.citesText2')}</p>
            </div>
            <figure className="rounded-card border border-line bg-surface p-6">
              <p className="leading-relaxed">{t('landing.citesExample')}</p>
              <blockquote className="mt-4 border-l-2 border-forest bg-tint px-4 py-3 text-sm leading-relaxed text-muted">
                “{t('landing.citesQuote')}”
                <span className="tabular ml-2 whitespace-nowrap text-forest">0:50</span>
              </blockquote>
              <figcaption className="mt-3 text-xs text-muted">
                {t('landing.citesCaption')}
              </figcaption>
            </figure>
          </div>
        </section>

        {/* Differences — the honest part */}
        <section className="border-y border-line bg-surface">
          <div className="mx-auto max-w-5xl px-6 py-20">
            <h2 className="max-w-2xl text-3xl">{t('landing.honestTitle')}</h2>
            <p className="mt-5 max-w-2xl leading-relaxed text-muted">
              {t('landing.honestText')}
            </p>
            <div className="mt-12 grid gap-10 sm:grid-cols-3">
              {DIFFERENCES.map((n) => (
                <div key={n}>
                  <h3 className="text-xl">
                    {t(`landing.diff${n}Title` as 'landing.diff1Title')}
                  </h3>
                  <p className="mt-3 leading-relaxed text-muted">
                    {t(`landing.diff${n}Text` as 'landing.diff1Text')}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* What it does not do */}
        <section className="mx-auto max-w-5xl px-6 py-20">
          <h2 className="text-3xl">{t('landing.notTitle')}</h2>
          <ul className="mt-8 max-w-2xl space-y-4 text-muted">
            {DIFFERENCES.map((n) => (
              <li key={n} className="leading-relaxed">
                <strong className="text-ink">
                  {t(`landing.not${n}Strong` as 'landing.not1Strong')}
                </strong>{' '}
                {t(`landing.not${n}Text` as 'landing.not1Text')}
              </li>
            ))}
          </ul>
        </section>

        {/* Closing */}
        <section className="border-t border-line bg-tint">
          <div className="mx-auto max-w-5xl px-6 py-20 text-center">
            <h2 className="text-3xl">{t('landing.closeTitle')}</h2>
            <p className="mx-auto mt-5 max-w-xl leading-relaxed text-muted">
              {t('landing.closeText')}
            </p>
            <Link
              href="/sign-in"
              className="mt-9 inline-block rounded-card bg-forest px-7 py-3 font-medium text-white transition-colors hover:bg-forest-deep"
            >
              {t('landing.signIn')}
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-6 py-8 text-sm text-muted">
          <span className="font-serif text-forest-deep">{t('app.name')}</span>
          <span>{t('landing.builtOn')}</span>
        </div>
      </footer>
    </div>
  )
}
