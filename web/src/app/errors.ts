import type { TFunction } from 'i18next'

/** What the core says, in English, and the text to show for it; `detail` is the part that varies. */
const KNOWN: [RegExp, string][] = [
  [/^cannot connect to the server: (?<detail>.+)$/, 'unreachable'],
  [/^the server rejected the RCON password$/, 'password'],
  [/^the server refused the request \(status (?<detail>\d+)\)$/, 'refused'],
  [/^cannot reach CRCON: (?<detail>.+)$/, 'crconUnreachable'],
  [/^CRCON rejected the token$/, 'token'],
  [/^the CRCON token lacks (?<detail>.+)$/, 'permissions'],
  [/^the CRCON token may not use (?<detail>.+)$/, 'endpoint'],
  [/^CRCON redirects elsewhere/, 'redirect'],
  [/^CRCON (?<detail>\S+) is too old/, 'crconOld'],
  [/^CRCON (?<detail>\S+) sends broken player data/, 'crconBroken'],
  [/^CRCON (refused|could not answer|sent) (?<detail>.+)$/, 'crconAnswer'],
  [/^the connection needs a name$/, 'name'],
  [/^the connection needs a password or token$/, 'secret'],
  [/^an RCON address is host:port$/, 'rconAddress'],
  [/^a CRCON address starts with/, 'crconAddress'],
  [/^this connection has expired/, 'expired'],
  [/^the password needs at least (?<detail>\d+) characters$/, 'shortPassword'],
  [/^this is not a connection exported from Lamacast$/, 'notExport'],
  [/^the exported text is damaged or incomplete$/, 'damagedExport'],
  [/^wrong password, or the exported text is damaged$/, 'wrongPassword'],
]

/** The core's error in the language of the interface; one not listed here is shown as it came. */
export function errorText(t: TFunction, message: string): string {
  for (const [pattern, key] of KNOWN) {
    const match = pattern.exec(message)
    if (match) return t(`errors.${key}`, { detail: match.groups?.detail })
  }
  return message
}
