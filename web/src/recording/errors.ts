export class RecordingError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'RecordingError'
  }
}

/** The file was written by a newer Lamacast than this one. */
export class RecordingVersionError extends RecordingError {
  constructor(message: string) {
    super(message)
    this.name = 'RecordingVersionError'
  }
}
