'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { ApiError } from './api'
import { t } from '@/i18n'

/**
 * Loads a screen's data, with the three states that are always needed.
 *
 * It lives here instead of being repeated on every page for a concrete reason:
 * the session expires after thirty days and can be revoked from another device,
 * so *any* screen can get a 401 at any moment. Handled screen by screen, sooner
 * or later one gets forgotten and shows an error message where it should be
 * asking you to sign in again.
 */
export function useData<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const router = useRouter()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  // Actions that are not long tasks — approving a week, say — finish instantly
  // and nothing announces them. Without this, the change was saved in the
  // database and the screen went on showing the previous state.
  const [reloads, setReloads] = useState(0)
  // The function changes identity on every render; keeping it in a ref stops
  // the effect firing in a loop without having to memoise it on every page.
  const fn = useRef(load)
  fn.current = load

  useEffect(() => {
    let alive = true
    setLoading(true)
    fn.current()
      .then((d) => {
        if (!alive) return
        setData(d)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!alive) return
        if (e instanceof ApiError && e.status === 401) {
          router.replace('/sign-in')
          return
        }
        setError(e instanceof Error ? e.message : t('common.somethingWrong'))
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, reloads])

  return {
    data,
    error,
    loading,
    reload: useCallback(() => setReloads((n) => n + 1), []),
  }
}
