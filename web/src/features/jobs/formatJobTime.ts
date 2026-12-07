export function formatCreatedAt(iso: string): string {
  const timestamp = Date.parse(iso)
  if (Number.isNaN(timestamp)) {
    return iso
  }
  return new Date(timestamp).toLocaleString()
}

export function formatElapsed(
  createdIso: string,
  finishedIso: string | null | undefined,
  nowMs: number,
): string {
  const startMs = Date.parse(createdIso)
  if (Number.isNaN(startMs)) {
    return '—'
  }
  const endMs = finishedIso ? Date.parse(finishedIso) : nowMs
  if (Number.isNaN(endMs)) {
    return '—'
  }
  const totalSeconds = Math.max(0, Math.floor((endMs - startMs) / 1000))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  if (hours > 0) {
    return `${hours}h ${minutes}m ${seconds}s`
  }
  if (minutes > 0) {
    return `${minutes}m ${seconds}s`
  }
  return `${seconds}s`
}
