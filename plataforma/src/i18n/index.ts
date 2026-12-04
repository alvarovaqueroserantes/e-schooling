/**
 * Interface copy.
 *
 * No library, on purpose. `next-intl` is the standard, but it brings middleware
 * and per-locale routes to a product that ships in one language; a typed
 * dictionary is thirty lines, and moving to the library later is mechanical.
 *
 * `t()` is a plain function and not a hook: the landing page is a Server
 * Component, and a hook would force it to become a client component for nothing.
 *
 * The product is English-native. There is one dictionary and no locale
 * negotiation — including what the child reads, which the BFF serves in English
 * too. `t()` stays in place because it is where the copy lives: every string the
 * adult reads has a key, so changing the wording never means hunting through
 * components.
 */

import { en } from './en'

/** The document language. Used for `<html lang>`. */
export const LOCALE = 'en'

export type Key = keyof typeof en

/**
 * The text for a key, with its placeholders filled in.
 *
 *     t('week.of', { done: 2, total: 8 })   →  "2 of 8"
 */
export function t(key: Key, vars?: Record<string, string | number>): string {
  const text: string = en[key]
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (raw, name) =>
    name in vars ? String(vars[name]) : raw,
  )
}
