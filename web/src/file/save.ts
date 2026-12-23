/** A big file may still be on its way to the disk when the click returns. */
const KEEP_MS = 60_000

/** The name of a recording without its extension. */
export function bareName(recording: string): string {
  return recording.replace(/\.[^./\\]+$/, '')
}

/** Hand a file made in the browser to the user as a download. */
export function saveFile(content: Blob, name: string): void {
  const url = URL.createObjectURL(content)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), KEEP_MS)
}
