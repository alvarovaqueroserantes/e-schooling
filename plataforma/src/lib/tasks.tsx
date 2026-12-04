'use client'

import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { actions, type Task } from './api'

type State = {
  tasks: Task[]
  active: Task[]
  /** Goes up each time a task finishes. Screens use it to reload themselves. */
  version: number
  refresh: () => void
}

const TasksContext = createContext<State>({
  tasks: [],
  active: [],
  version: 0,
  refresh: () => {},
})

export const useTasks = () => useContext(TasksContext)

// `stopping` is active: it is still running, it just has an ending coming.
const IS_ACTIVE = (t: Task) =>
  t.state === 'running' || t.state === 'queued' || t.state === 'stopping'

/**
 * Watches the long-running work and tells the screens when it finishes.
 *
 * Sequencing takes nine minutes and preparing a week several more. During that
 * time the adult may navigate to another screen, and on coming back wants to
 * find the work done without reloading by hand. That is why this lives in the
 * frame and not on each screen.
 *
 * The rhythm changes with whether there is work: every three seconds while
 * something is running, every thirty when not. Polling every three seconds
 * forever would be spending battery to learn nothing.
 */
export function TasksProvider({ children }: { children: React.ReactNode }) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [version, setVersion] = useState(0)
  const activeBefore = useRef(0)

  const refresh = useCallback(async () => {
    const list = await actions.tasks().catch(() => null)
    if (!list) return
    setTasks(list)
    const active = list.filter(IS_ACTIVE).length
    // Fewer active than before = something finished: the screens have new data.
    if (active < activeBefore.current) setVersion((v) => v + 1)
    activeBefore.current = active
  }, [])

  const anyActive = tasks.some(IS_ACTIVE)

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, anyActive ? 3000 : 30000)
    return () => clearInterval(id)
  }, [refresh, anyActive])

  return (
    <TasksContext.Provider
      value={{ tasks, active: tasks.filter(IS_ACTIVE), version, refresh }}
    >
      {children}
    </TasksContext.Provider>
  )
}
