'use client'

import { Frame } from '@/components/Frame'
import { TasksProvider } from '@/lib/tasks'

/**
 * The frame of the adult's screens, with task tracking above it.
 *
 * The order matters and took a while to understand: the provider has to wrap the
 * screens, not live inside the component they render. When it was inside
 * `Frame`, a screen calling `useTasks()` read the default context — empty —
 * because the provider sat below it in the tree. Everything compiled and nothing
 * failed: the progress bar simply never appeared.
 *
 * It is a route group — the parentheses in the folder name — so it adds nothing
 * to the URLs: `/today` is still `/today`.
 */
export default function ProductLayout({ children }: { children: React.ReactNode }) {
  return (
    <TasksProvider>
      <Frame>{children}</Frame>
    </TasksProvider>
  )
}
