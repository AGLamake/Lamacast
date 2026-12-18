import type { RecordingReader } from '../recording'
import { renderLog } from './textlog'

/** The file name of a log: the recording's name with `.log.txt` in place of its extension. */
export function logName(recording: string): string {
  return `${recording.replace(/\.[^./\\]+$/, '')}.log.txt`
}

/** Build the text log in the browser and hand it to the user as a download. */
export async function downloadLog(reader: RecordingReader, recording: string): Promise<void> {
  const lines = await renderLog(reader, -new Date().getTimezoneOffset())
  const url = URL.createObjectURL(new Blob([`${lines.join('\n')}\n`], { type: 'text/plain' }))
  const link = document.createElement('a')
  link.href = url
  link.download = logName(recording)
  link.click()
  URL.revokeObjectURL(url)
}
