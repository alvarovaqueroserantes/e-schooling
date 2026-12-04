/**
 * How big a file may be, asked before it is sent.
 *
 * Behind the Cloudflare edge a body over 100 MB is cut by closing the
 * connection, with no answer the product could explain, so the size has to be
 * checked here, in the browser, where the message can still name the file and
 * the limit. The BFF checks again and remains the one that decides.
 */

import type { AuthConfig } from './api'

const MB = 1024 * 1024

/**
 * The files the BFF transcribes rather than reads, by their suffix.
 *
 * Kept in step with `transcribe.HEARABLE` in the BFF, which is what actually
 * decides. This copy only picks which warning to show and which limit a file is
 * checked against before sending; if the two ever drift, the server still
 * answers with the limit that applies.
 */
export const RECORDING = /\.(mp3|m4a|m4b|wav|flac|ogg|opus|aac|aiff|mp4|mov|m4v|mkv|webm)$/i

export type UploadLimits = Pick<AuthConfig, 'max_document_mb' | 'max_recording_mb'>

/** The most this file may weigh here, in MB. */
export function limitFor(file: File, limits: UploadLimits): number {
  return RECORDING.test(file.name) ? limits.max_recording_mb : limits.max_document_mb
}

/** Whether it is over its limit. Unknown limits refuse nothing: the server still checks. */
export function tooLarge(file: File, limits: UploadLimits | null): boolean {
  return limits !== null && file.size > limitFor(file, limits) * MB
}

/** A size in whole megabytes, rounded up, so 95.2 never reads as within 95. */
export function megabytes(bytes: number): number {
  return Math.ceil(bytes / MB)
}

/** One file on its way: what the list under the form shows for it. */
export type Upload = {
  file: File
  state: 'waiting' | 'sending' | 'sent' | 'failed' | 'tooLarge'
  /** From 0 to 100 while sending. */
  percent: number
  /** Why it was not sent, in the server's own words when it gave any. */
  reason: string | null
}
