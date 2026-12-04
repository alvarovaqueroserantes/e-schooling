import type { Metadata } from 'next'
import { Source_Serif_4, Public_Sans } from 'next/font/google'
import './globals.css'
import { LOCALE, t } from '@/i18n'

// A humanist serif for headings, a neutral sans for body text. The contrast
// between them is what moves the product away from the inherited frontend, which
// uses two sans faces (Instrument Sans + Bricolage Grotesque) and therefore
// reads as a tool.
const display = Source_Serif_4({
  subsets: ['latin'],
  variable: '--font-display',
  display: 'swap',
})

const body = Public_Sans({
  subsets: ['latin'],
  variable: '--font-body',
  display: 'swap',
})

export const metadata: Metadata = {
  title: `${t('app.name')} — ${t('app.tagline')}`,
  description: t('app.description'),
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang={LOCALE} className={`${display.variable} ${body.variable}`}>
      <body>{children}</body>
    </html>
  )
}
