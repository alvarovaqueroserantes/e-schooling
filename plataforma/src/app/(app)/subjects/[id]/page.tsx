'use client'

import { Rhythm } from '@/components/Calendar'
import { CourseMap } from '@/components/CourseMap'
import { LearningGoal } from '@/components/LearningGoal'
import { Quality } from '@/components/Quality'
import { Timeline } from '@/components/Timeline'
import { use, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { Button, Field, Confirm, ErrorLine, input, useAction } from '@/components/Actions'
import {State,PageHeader,Empty } from '@/components/Frame'
import {
  actions,
  api,
  idFromPath,
  product,
  type SourceFitObjective,
  type WeekSummary,
  type Subject as SubjectDetail,
  type Week,
} from '@/lib/api'
import { useData } from '@/lib/data'
import { useTasks } from '@/lib/tasks'
import {
  RECORDING,
  limitFor,
  megabytes,
  tooLarge,
  type Upload,
  type UploadLimits,
} from '@/lib/uploads'
import { t } from '@/i18n'

/**
 * The syllabus week by week: the heart of the product.
 *
 * It is also where the whole journey lives — adding material, proposing the
 * syllabus, approving, preparing — because all four are the same conversation
 * about the same subject. Splitting them across screens would mean going back
 * and forth to work out where things stand.
 */
export default function Subject({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const subjectId = idFromPath(id)
  const { version, refresh } = useTasks()
  const [openMaterialSignal, setOpenMaterialSignal] = useState(0)
  const { data, error, loading, reload } = useData(
    () => product.subject(subjectId),
    [subjectId, version],
  )

  // Two ways of learning something changed, because there are two kinds of
  // action: the long ones announce themselves when they finish (`version`), and
  // the immediate ones — approving — announce nothing, so the reload is manual.
  const onAnyChange = () => {
    refresh()
    reload()
  }

  return (
    <>
      {data && (
        <PageHeader
          heading={data.name}
          description={
            t('subject.summary', {
              child: data.student.name,
              materials: data.materials,
              weeks: data.weeks,
              approved: data.approved_count,
              ready: data.ready,
            }) +
            (data.shared_with.length > 0
              ? t('subject.shares', {
                  others: data.shared_with
                    .map((o) => t('subject.sharesOne', { subject: o.name, child: o.student }))
                    .join(' · '),
                })
              : '')
          }
          back={{ href: '/subjects', text: t('nav.subjects') }}
        />
      )}

      <State loading={loading} error={error}>
        {data && (
          <div className="space-y-10">
            <AddMaterial
              subjectId={subjectId}
              materials={data.materials}
              folder={data.folder}
              watching={data.watching}
              scanned={data.folder_scanned}
              openSignal={openMaterialSignal}
              onStart={onAnyChange}
            />

            <Rhythm
              subjectId={subjectId}
              schedule={data.schedule}
              onSave={onAnyChange}
            />

            <div id="learning-goal">
              <LearningGoal subjectId={subjectId} version={version} onStart={onAnyChange} />
            </div>

            {data.materials > 0 && (
              <Sequence
                subjectId={subjectId}
                hasSyllabus={data.syllabus.length > 0}
                weeks={data.weeks_planned ?? data.weeks}
                onStart={onAnyChange}
              />
            )}

            {data.source_fit_checked_at && (
              <SourceFitReport
                report={data.source_fit_report}
                gaps={data.source_fit_gaps}
                reading={data.source_fit_reading}
                onAddMaterial={() => {
                  setOpenMaterialSignal((n) => n + 1)
                  document.getElementById('add-material')?.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start',
                  })
                }}
              />
            )}

            <CourseMap subjectId={subjectId} weeks={data.syllabus.length} />

            {data.syllabus.length > 0 && <Timeline subjectId={subjectId} />}

            {data.syllabus.length > 0 && <Quality subjectId={subjectId} />}

            {data.syllabus.length === 0 ? (
              data.materials === 0 ? (
                <Empty heading={t('subject.startWithMaterialTitle')}>
                  {t('subject.startWithMaterialText')}
                </Empty>
              ) : null
            ) : (
              <Syllabus
                subjectId={subjectId}
                subject={data}
                onChange={onAnyChange}
              />
            )}
          </div>
        )}
      </State>
    </>
  )
}

/**
 * The plan, grouped into the units it was designed in.
 *
 * A plan made before units existed has none, and comes out as the flat list it
 * always was — which is most of them, and none of them may break.
 */
function Syllabus({
  subjectId,
  subject,
  onChange,
}: {
  subjectId: string
  subject: SubjectDetail
  onChange: () => void
}) {
  const rows = (weeks: WeekSummary[]) => (
    <ol className="space-y-3">
      {weeks.map((week) => (
        <li key={week.number}>
          <Row
            subjectId={subjectId}
            week={week}
            assessment={subject.student.assessment}
            onChange={onChange}
          />
        </li>
      ))}
    </ol>
  )

  if (subject.units.length === 0) return rows(subject.syllabus)

  const loose = subject.syllabus.filter((w) => !w.unit)
  return (
    <div className="space-y-8">
      {subject.units.map((unit) => {
        const inside = subject.syllabus.filter(
          (w) => w.unit?.position === unit.position,
        )
        if (inside.length === 0) return null
        return (
          <section key={unit.position} aria-labelledby={`unit-${unit.position}`}>
            <h2 id={`unit-${unit.position}`} className="text-xl">
              <span className="tabular text-muted">{unit.position}.</span>{' '}
              {unit.title}
            </h2>
            {unit.idea && (
              <p className="mt-1 max-w-2xl leading-relaxed text-muted">{unit.idea}</p>
            )}
            <div className="mt-4">{rows(inside)}</div>
          </section>
        )
      })}
      {loose.length > 0 && (
        <section aria-labelledby="loose">
          {/* A week no unit claimed still has to be reviewable. Hiding it would
              lose it from the only screen that can approve it. */}
          <h2 id="loose" className="text-xl">
            {t('subject.looseWeeks')}
          </h2>
          <div className="mt-4">{rows(loose)}</div>
        </section>
      )}
    </div>
  )
}

function AddMaterial({
  subjectId,
  materials,
  folder: watched,
  watching,
  scanned,
  openSignal,
  onStart,
}: {
  subjectId: string
  materials: number
  folder: string | null
  watching: boolean
  scanned: string | null
  openSignal: number
  onStart: () => void
}) {
  const [isOpen, setIsOpen] = useState(materials === 0)
  const [text, setText] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const fileInput = useRef<HTMLInputElement>(null)
  const [bookTitle, setBookTitle] = useState('')
  const [bookAuthor, setBookAuthor] = useState('')
  const [bookEdition, setBookEdition] = useState('')
  const [bookNotes, setBookNotes] = useState('')
  const [bookNotesUploaded, setBookNotesUploaded] = useState(false)
  const [folder, setFolder] = useState('')
  const [watch, setWatch] = useState(true)
  // Asked for once the panel is open, and only then: a family with no folder
  // configured should not pay for a request that always answers “none”.
  const [shelf, setShelf] = useState<{ root: string | null; folders: string[]; missing?: boolean }>()
  // How big a file may be here. Unknown until asked, and unknown refuses
  // nothing: the server checks every file again anyway.
  const [limits, setLimits] = useState<UploadLimits | null>(null)
  // One row per file once "Add" is pressed: its progress, then its answer.
  const [uploads, setUploads] = useState<Upload[]>([])
  const { busy, error, run } = useAction()
  const { refresh } = useTasks()

  useEffect(() => {
    if (!isOpen || shelf) return
    actions.folders().then(setShelf).catch(() => setShelf({ root: null, folders: [] }))
  }, [isOpen, shelf])

  useEffect(() => {
    if (!isOpen || limits) return
    api.config().then(setLimits).catch(() => {})
  }, [isOpen, limits])

  useEffect(() => {
    if (openSignal > 0) setIsOpen(true)
  }, [openSignal])

  // Said as soon as the files are chosen, not after pressing "Add": a file over
  // its limit is never sent, and the family should know why before waiting.
  const oversized = files.filter((file) => tooLarge(file, limits))
  const sendable = files.length - oversized.length
  const hasBookNotesDraft = Boolean(
    bookTitle.trim() || bookAuthor.trim() || bookEdition.trim() || bookNotes.trim(),
  )

  const urls = text
    .split(/[\s,]+/)
    .map((u) => u.trim())
    .filter(Boolean)
  // Only to size the wait shown below. Which loader each link goes to is
  // decided on the server, where the same question is asked of the whole
  // address rather than of the eleven characters that look like an id.
  const videos = urls.filter((u) => /(?:v=|youtu\.be\/|\/shorts\/|\/embed\/)[A-Za-z0-9_-]{11}/.test(u))

  /**
   * One request per file, one after another.
   *
   * Each gets its own progress and its own answer, and a file the connection
   * cannot carry never takes the others down with it. What was sent is not
   * chosen any more, so pressing "Add" again retries only what is left.
   */
  async function sendFiles(selected: File[] = files) {
    const list: Upload[] = selected.map((file) => ({
      file,
      state: tooLarge(file, limits) ? 'tooLarge' : 'waiting',
      percent: 0,
      reason: null,
    }))
    const change = (index: number, update: Partial<Upload>) => {
      list[index] = { ...list[index], ...update }
      setUploads([...list])
    }
    setUploads([...list])

    for (const [index, item] of list.entries()) {
      if (item.state === 'tooLarge') continue
      change(index, { state: 'sending' })
      try {
        await actions.addDocument(subjectId, item.file, (sent) =>
          change(index, { percent: Math.round(sent * 100) }),
        )
        change(index, { state: 'sent', percent: 100 })
        if (item.file.name.startsWith('Family notes - ')) setBookNotesUploaded(true)
      } catch (e) {
        change(index, {
          state: 'failed',
          reason: e instanceof Error ? e.message : t('common.somethingWrong'),
        })
      }
    }

    const left = list.filter((item) => item.state !== 'sent')
    if (left.length < list.length) refresh()
    if (left.length > 0) {
      setFiles(left.map((item) => item.file).filter((file) => files.includes(file)))
      throw new Error(t('subject.uploadsIncomplete'))
    }
  }

  async function submit() {
    // Separate calls and not one: a link and a file fail differently and are
    // read by different loaders, so folding them together would only produce
    // an error message that has to hedge about which of the two went wrong.
    const ok = await run(async () => {
      if (urls.length) await actions.addMaterial(subjectId, urls)
      const familyNotes = hasBookNotesDraft && !bookNotesUploaded
        ? bookNotesFile({ title: bookTitle, author: bookAuthor, edition: bookEdition, notes: bookNotes })
        : null
      const documents = [...files, ...(familyNotes ? [familyNotes] : [])]
      if (documents.length) await sendFiles(documents)
      // A separate call for the same reason the other two are separate: a
      // folder fails in its own way — it can be unmounted, or full of files
      // that live in the cloud — and folding it in would produce an error
      // message that has to hedge about which of the three happened.
      if (folder !== '') await actions.addFolder(subjectId, folder, false, watch)
    })
    if (ok) {
      setText('')
      setFiles([])
      setBookTitle('')
      setBookAuthor('')
      setBookEdition('')
      setBookNotes('')
      setBookNotesUploaded(false)
      setUploads([])
      setFolder('')
      setIsOpen(false)
      onStart()
    }
  }

  if (!isOpen) {
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-4">
          <span className="tabular text-sm text-muted">
            {t('subject.materialsHere', { count: materials })}
          </span>
          <Button onClick={() => setIsOpen(true)}>{t('subject.addMore')}</Button>
        </div>
        {watched && (
          // Said where the material count is, because that is the number it
          // explains: a subject whose count grows on its own should say what
          // is making it grow.
          <p className="text-sm leading-relaxed text-muted">
            {t(watching ? 'subject.watchingOn' : 'subject.watchingOff', {
              folder: watched,
            })}{' '}
            {scanned
              ? t('subject.watchedLast', { when: scanned.slice(0, 16).replace('T', ' ') })
              : t('subject.watchedNever')}{' '}
            <button
              type="button"
              onClick={() =>
                actions.watchFolder(subjectId, !watching).then(onStart)
              }
              className="underline underline-offset-2 hover:text-ink"
            >
              {t(watching ? 'subject.watchStop' : 'subject.watchStart')}
            </button>
          </p>
        )}
      </div>
    )
  }

  return (
    <section id="add-material" className="rounded-card border border-line bg-surface p-6">
      <h2 className="text-xl">{t('subject.addTitle')}</h2>
      <div className="mt-4 max-w-2xl space-y-4">
        <Field
          label={t('subject.urlsLabel')}
          hint={t('subject.urlsHint')}
        >
          <textarea
            rows={5}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className={`${input} font-mono text-sm`}
            placeholder={'https://youtube.com/watch?v=…\nhttps://en.wikipedia.org/wiki/…'}
          />
        </Field>

        <div>
          <span id="subject-files-label" className="block text-sm text-muted">
            {t('subject.filesLabel')}
          </span>
          <div className="mt-1.5">
            <Button
              aria-describedby="subject-files-label subject-files-hint"
              onClick={() => fileInput.current?.click()}
            >
              {t('subject.chooseFiles')}
            </Button>
            <input
              ref={fileInput}
              type="file"
              multiple
              accept=".pdf,.docx,.epub,.md,.markdown,.txt,.mp3,.m4a,.m4b,.wav,.flac,.ogg,.opus,.aac,.aiff,.mp4,.mov,.m4v,.mkv,.webm,application/pdf,text/markdown,text/plain,application/epub+zip,application/vnd.openxmlformats-officedocument.wordprocessingml.document,audio/*,video/*"
              onChange={(e) => {
                setFiles(Array.from(e.target.files ?? []))
                setUploads([])
              }}
              tabIndex={-1}
              aria-hidden="true"
              className="sr-only"
            />
          </div>
          <span id="subject-files-hint" className="mt-1.5 block text-xs leading-relaxed text-muted">
            {t('subject.filesHint')}
          </span>
        </div>

        <details className="rounded-soft border border-line px-4 py-3">
          <summary className="cursor-pointer text-sm font-medium text-ink">
            {t('subject.bookNotesTitle')}
          </summary>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            {t('subject.bookNotesHint')}
          </p>
          <div className="mt-4 space-y-4">
            <Field label={t('subject.bookTitle')}>
              <input value={bookTitle} onChange={(e) => { setBookTitle(e.target.value); setBookNotesUploaded(false) }} className={input} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t('subject.bookAuthor')}>
                <input value={bookAuthor} onChange={(e) => { setBookAuthor(e.target.value); setBookNotesUploaded(false) }} className={input} />
              </Field>
              <Field label={t('subject.bookEdition')}>
                <input value={bookEdition} onChange={(e) => { setBookEdition(e.target.value); setBookNotesUploaded(false) }} className={input} />
              </Field>
            </div>
            <Field label={t('subject.bookNotes')} hint={t('subject.bookNotesRequired')}>
              <textarea
                rows={5}
                value={bookNotes}
                onChange={(e) => { setBookNotes(e.target.value); setBookNotesUploaded(false) }}
                className={`${input} text-sm`}
              />
            </Field>
          </div>
        </details>

        {shelf?.root && !shelf.missing && shelf.folders.length > 0 && (
          <Field label={t('subject.folderLabel')} hint={t('subject.folderHint')}>
            <select
              value={folder}
              onChange={(e) => setFolder(e.target.value)}
              className={input}
            >
              <option value="">{t('subject.folderNone')}</option>
              {shelf.folders.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
            {folder !== '' && (
              <label className="mt-3 flex items-start gap-2 text-sm leading-relaxed text-muted">
                <input
                  type="checkbox"
                  checked={watch}
                  onChange={(e) => setWatch(e.target.checked)}
                  className="mt-1"
                />
                <span>{t('subject.watchAsk')}</span>
              </label>
            )}
          </Field>
        )}

        {shelf?.missing && (
          <p className="text-sm leading-relaxed text-muted">
            {t('subject.folderMissing', { root: shelf.root ?? '' })}
          </p>
        )}

        {files.length > 0 && (
          <p className="text-sm leading-relaxed text-muted">
            {t(files.length === 1 ? 'subject.filesChosen' : 'subject.filesMany', {
              count: files.length,
              names: files.map((f) => f.name).join(', '),
            })}
            {' '}
            {t(
              files.some((f) => RECORDING.test(f.name))
                ? 'subject.filesAudioWait'
                : 'subject.filesScanWarning',
            )}
          </p>
        )}

        {limits && oversized.length > 0 && uploads.length === 0 && (
          <ul className="space-y-1 text-sm leading-relaxed text-danger">
            {oversized.map((file, i) => (
              <li key={`${file.name}-${i}`}>
                {t('subject.fileTooLarge', {
                  name: file.name,
                  size: megabytes(file.size),
                  limit: limitFor(file, limits),
                })}
              </li>
            ))}
          </ul>
        )}

        {uploads.length > 0 && (
          <ul className="space-y-2" aria-label={t('subject.uploadsLabel')}>
            {uploads.map((item, i) => (
              <li key={`${item.file.name}-${i}`} className="text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <span className="min-w-0 truncate" title={item.file.name}>
                    {item.file.name}
                  </span>
                  <span
                    className={
                      item.state === 'failed' || item.state === 'tooLarge'
                        ? 'text-danger'
                        : 'tabular text-muted'
                    }
                  >
                    {uploadState(item, limits)}
                  </span>
                </div>
                {item.state === 'sending' && (
                  <div
                    className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-line"
                    role="progressbar"
                    aria-valuenow={item.percent}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-label={item.file.name}
                  >
                    <div
                      className="h-full rounded-full bg-forest transition-[width] duration-300"
                      style={{ width: `${item.percent}%` }}
                    />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}

        {/* The cost is said before starting: 25 seconds per video, on
            purpose, because requesting them in a burst makes YouTube block the
            IP for hours. Knowing in advance stops it looking like a hang.
            Counted over the videos alone — a page takes a second or two, and
            billing the wait to the whole paste would overstate it by minutes. */}
        {videos.length > 0 && (
          <p className="text-sm leading-relaxed text-muted">
            {t('subject.urlsEstimate', {
              count: videos.length,
              minutes: Math.ceil((videos.length * 27) / 60),
            })}
          </p>
        )}

        <ErrorLine message={error} />

        <div className="flex gap-3">
          <Button
            tone="primary"
            onClick={submit}
            disabled={
              urls.length === 0 && sendable === 0 && folder === '' &&
              !(hasBookNotesDraft && !bookNotesUploaded)
            }
            busy={busy}
          >
            {t('subject.add')}
          </Button>
          {materials > 0 && (
            <Button tone="quiet" onClick={() => setIsOpen(false)}>
              {t('common.cancel')}
            </Button>
          )}
        </div>
      </div>
    </section>
  )
}

/** What one file's row says: waiting, how far along, or what became of it. */
function uploadState(item: Upload, limits: UploadLimits | null): string {
  switch (item.state) {
    case 'waiting':
      return t('subject.uploadWaiting')
    case 'sending':
      return t('subject.uploadSending', { percent: item.percent })
    case 'sent':
      return t('subject.uploadSent')
    case 'failed':
      return t('subject.uploadFailed', { reason: item.reason ?? t('common.somethingWrong') })
    case 'tooLarge':
      return t('subject.uploadTooLarge', {
        limit: limits ? limitFor(item.file, limits) : megabytes(item.file.size),
      })
  }
}

function SourceFitReport({
  report,
  gaps,
  reading,
  onAddMaterial,
}: {
  report: SourceFitObjective[]
  gaps: string[]
  reading: string[]
  onAddMaterial: () => void
}) {
  return (
    <section className="rounded-card border border-line bg-surface p-6" aria-labelledby="source-fit-title">
      <h2 id="source-fit-title" className="text-xl">{t('sourceFit.title')}</h2>
      <p className="mt-2 max-w-3xl text-sm leading-relaxed text-muted">
        {t('sourceFit.intro')}
      </p>

      {report.length > 0 && (
        <ol className="mt-5 space-y-4">
          {report.map((item) => (
            <li key={item.id} className="rounded-soft border border-line p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-medium leading-relaxed">{item.objective}</h3>
                <span className="rounded-soft bg-tint px-2 py-0.5 text-xs text-forest-deep">
                  {t(item.status === 'supported'
                    ? 'sourceFit.status.supported'
                    : item.status === 'partial'
                      ? 'sourceFit.status.partial'
                      : 'sourceFit.status.unsupported')}
                </span>
              </div>
              {item.source_title && (
                <p className="mt-2 text-sm text-muted">
                  {t('sourceFit.source', { title: item.source_title })}
                </p>
              )}
              {item.quote && (
                <blockquote className="mt-2 border-l-2 border-forest/30 pl-3 text-sm leading-relaxed">
                  “{item.quote}” <span className="text-muted">[{item.mark}]</span>
                </blockquote>
              )}
              <p className="mt-2 text-sm leading-relaxed text-muted">{item.explanation}</p>
            </li>
          ))}
        </ol>
      )}

      {gaps.length > 0 && (
        <div className="mt-5 rounded-soft border border-clay/30 px-4 py-3">
          <h3 className="font-medium">{t('sourceFit.gapsTitle')}</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted">
            {gaps.map((gap, index) => <li key={`${index}-${gap}`}>{gap}</li>)}
          </ul>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            {t('sourceFit.gapsNext')}
          </p>
          <div className="mt-3 flex flex-wrap gap-3">
            <Button tone="soft" onClick={onAddMaterial}>{t('sourceFit.addMaterial')}</Button>
            <a className="rounded-soft px-3 py-2 text-sm text-forest underline underline-offset-4" href="#learning-goal">
              {t('sourceFit.adjustGoal')}
            </a>
          </div>
        </div>
      )}

      {reading.length > 0 && (
        <details className="mt-5">
          <summary className="cursor-pointer text-sm font-medium">{t('sourceFit.readingTitle')}</summary>
          <p className="mt-2 text-sm leading-relaxed text-muted">{t('sourceFit.readingHint')}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted">
            {reading.map((signal, index) => <li key={`${index}-${signal}`}>{signal}</li>)}
          </ul>
        </details>
      )}
    </section>
  )
}

function bookNotesFile(draft: {
  title: string
  author: string
  edition: string
  notes: string
}): File {
  const title = draft.title.trim().replace(/\s+/g, ' ')
  const notes = draft.notes.trim()
  if (!title || !notes) {
    throw new Error(t('subject.bookNotesValidation'))
  }
  const plain = (value: string) => value.trim().replace(/[\r\n]+/g, ' ') || 'Unknown'
  const slug = title
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/gi, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 72) || 'book'
  const content = [
    `# Family-authored notes about “${title}”`,
    '',
    'This source contains notes written by the family about the book. It is not the full book text. Answers and citations from this source must refer only to these notes.',
    '',
    `**Book title:** ${title}`,
    '',
    `**Author:** ${plain(draft.author)}`,
    '',
    `**Edition:** ${plain(draft.edition)}`,
    '',
    '## Family notes',
    '',
    notes,
    '',
  ].join('\n')
  return new File([content], `Family notes - ${slug}.md`, { type: 'text/markdown' })
}

function Sequence({
  subjectId,
  hasSyllabus,
  weeks,
  onStart,
}: {
  subjectId: string
  hasSyllabus: boolean
  weeks: number
  onStart: () => void
}) {
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()

  async function start() {
    const ok = await run(() => actions.sequence(subjectId))
    setConfirming(false)
    if (ok) onStart()
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-4">
        <Button
          tone={hasSyllabus ? 'soft' : 'primary'}
          onClick={() => (hasSyllabus ? setConfirming(true) : start())}
          busy={busy && !confirming}
        >
          {t(hasSyllabus ? 'subject.resequence' : 'subject.sequence')}
        </Button>
        {!hasSyllabus && (
          <span className="text-sm leading-relaxed text-muted">
            {t('subject.sequenceHint', { weeks: weeks })}
          </span>
        )}
      </div>

      <ErrorLine message={error} />

      {/* Redoing the syllabus deletes the existing weeks, and with them
          the approval state. That is not done without asking. */}
      <Confirm
        isOpen={confirming}
        heading={t('subject.resequenceTitle')}
        accept={t('subject.resequenceAccept')}
        onAccept={start}
        onCancel={() => setConfirming(false)}
        busy={busy}
      >
        {t('subject.resequenceText')}
      </Confirm>
    </div>
  )
}

/**
 * What this child needs before a week is ready.
 *
 * Asked of how they are assessed, not of a fixed pair. A child on narration has
 * no quiz and never will, and the hard-coded `has.quiz` this replaces read their
 * whole course as unprepared — the Prepare button never went away and the badge
 * never turned.
 */
function isReady(week: WeekSummary, assessment: Week['student']['assessment']) {
  const needed: (keyof WeekSummary['has'])[] =
    assessment === 'narration'
      ? ['narration']
      : assessment === 'both'
        ? ['quiz', 'narration']
        : ['quiz']
  return week.has.guide && week.has.story && needed.every((k) => week.has[k])
}

function Row({
  subjectId,
  week,
  assessment,
  onChange,
}: {
  subjectId: string
  week: WeekSummary
  assessment: Week['student']['assessment']
  onChange: () => void
}) {
  const ready = isReady(week, assessment)
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()

  async function approve() {
    const ok = await run(() => actions.approve(subjectId, week.number, true))
    setConfirming(false)
    if (ok) onChange()
  }

  async function prepare() {
    const ok = await run(() => actions.generateWeek(subjectId, week.number))
    if (ok) onChange()
  }

  return (
    <div className="rounded-card border border-line bg-surface p-5">
      <div className="flex gap-5">
        <span
          aria-hidden="true"
          className="tabular mt-0.5 w-8 shrink-0 font-serif text-2xl text-forest/50"
        >
          {week.number}
        </span>

        <div className="min-w-0 flex-1">
          <Link
            href={`/subjects/${encodeURIComponent(subjectId)}/week/${week.number}`}
            className="block rounded-soft leading-relaxed transition-colors hover:text-forest"
          >
            <span className="sr-only">{t('subject.weekLabel', { n: week.number })} </span>
            {week.objective}
          </Link>

          {week.material.heading && (
            <p className="mt-2 truncate text-sm text-muted" title={week.material.heading}>
              {t('subject.material', { title: week.material.heading })}
            </p>
          )}

          {week.source_fit?.quote && (
            <blockquote className="mt-3 border-l-2 border-forest/30 pl-3 text-sm leading-relaxed text-muted">
              “{week.source_fit.quote}” <span>[{week.source_fit.mark}]</span>
            </blockquote>
          )}

          {week.review && (
            <p className="mt-3 text-sm leading-relaxed text-muted">
              {week.review.due
                ? t('spacedRecall.due')
                : t('spacedRecall.next', { date: reviewDate(week.review.next_due_at) })}
            </p>
          )}

          {/* What this week rests on. Said in the muted voice on purpose: it is
              information, not a warning. The plan is a suggestion and the family
              may take it in whatever order they like — nothing here refuses. */}
          {week.builds_on.length > 0 && (
            <p className="mt-2 text-sm leading-relaxed text-muted">
              {week.waiting_on.length > 0
                ? t('subject.waitingOn', { weeks: week.waiting_on.join(', ') })
                : t('subject.buildsOn', { weeks: week.builds_on.join(', ') })}
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Badge
              on={week.approved}
              yes={t('subject.approvedMark')}
              no={t('subject.notApprovedMark')}
            />
            <Badge
              on={ready}
              yes={t('subject.readyMark')}
              no={t('subject.notReadyMark')}
            />

            {!week.approved && (
              <Button tone="primary" onClick={() => setConfirming(true)} busy={busy}>
                {t('subject.approve')}
              </Button>
            )}
            {week.approved && !ready && (
              <Button tone="primary" onClick={prepare} busy={busy}>
                {t('subject.prepare')}
              </Button>
            )}
          </div>

          <ErrorLine message={error} />
        </div>
      </div>

      {/* Approving is irreversible in practice: as soon as the week is
          approved its material is generated and the child sees it on their
          link. Unapproving it later does not erase what they read. */}
      <Confirm
        isOpen={confirming}
        heading={t('subject.approveTitle', { n: week.number })}
        accept={t('subject.approve')}
        onAccept={approve}
        onCancel={() => setConfirming(false)}
        busy={busy}
      >
        <p>{week.objective}</p>
        <p className="mt-3">{t('subject.approveText')}</p>
      </Confirm>
    </div>
  )
}

/**
 * A state badge.
 *
 * State is never communicated by colour alone: anyone who cannot tell green from
 * clay has to be able to read it, and in "Not approved" the word is what
 * matters.
 */
function Badge({ on, yes, no }: { on: boolean; yes: string; no: string }) {
  return (
    <span
      className={`rounded-soft px-2 py-0.5 text-xs ${
        on ? 'bg-tint text-forest-deep' : 'border border-clay/40 text-clay'
      }`}
    >
      {on ? yes : no}
    </span>
  )
}

function reviewDate(value: string): string {
  return new Date(value).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}
