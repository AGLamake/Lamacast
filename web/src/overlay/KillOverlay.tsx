import { useEffect, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { findWeapon } from '../catalog'
import { weaponName } from '../catalog/names'
import { type OpenSocket, useStream } from '../live/useStream'
import { type KillLine, type Who, killsOf, lastBefore, lineKeys } from '../panels/feed'
import { weaponIcon } from '../panels/weaponIcons'
import type { KillOptions } from './options'

const RETRY_MS = 3000

interface Props {
  url: URL
  options: KillOptions
  open?: OpenSocket
}

/**
 * The kill feed alone on a transparent page, for a browser source in OBS. Nobody is there to press
 * a button, so it connects again by itself and says nothing when there is no stream.
 */
export function KillOverlay({ url, options, open }: Props) {
  const { i18n } = useTranslation()
  const { state, retry } = useStream(url, open)
  const { status, latest, events } = state
  const { lang, lines, seconds, size, align } = options

  useEffect(() => {
    if (lang) void i18n.changeLanguage(lang)
  }, [i18n, lang])

  useEffect(() => {
    document.body.style.backgroundColor = 'transparent'
  }, [])

  useEffect(() => {
    if (status !== 'lost' && status !== 'ended') return
    const timer = setTimeout(retry, RETRY_MS)
    return () => clearTimeout(timer)
  }, [status, retry])

  const kills = useMemo(() => killsOf(events), [events])
  const now = latest?.t ?? 0
  const shown = lastBefore(kills, now, lines).filter(
    (kill) => seconds === 0 || now - kill.t < seconds * 1000,
  )
  const keys = lineKeys(shown)

  return (
    <ul
      className={`flex h-screen flex-col gap-[0.25em] overflow-hidden p-2 font-semibold text-white ${
        align === 'right' ? 'items-end' : 'items-start'
      }`}
      style={{ fontSize: size, textShadow: '0 0 0.2em #000, 0 0 0.1em #000' }}
    >
      {shown.map((kill, index) => (
        <Kill key={keys[index]} kill={kill} options={options} />
      ))}
    </ul>
  )
}

function Kill({ kill, options }: { kill: KillLine; options: KillOptions }) {
  const color = ({ side }: Who) => (side === 'none' ? undefined : options[side])
  return (
    <li
      className="flex max-w-full items-center gap-[0.5em] whitespace-nowrap rounded px-[0.5em] py-[0.15em]"
      style={{ background: `rgb(18 22 28 / ${options.plate}%)` }}
    >
      <span style={{ color: color(kill.killer) }}>{kill.killer.name}</span>
      <Weapon id={kill.weapon} shown={options.weapon} />
      <span style={{ color: color(kill.victim) }}>{kill.victim.name}</span>
    </li>
  )
}

/** The picture, the name or both; the name stands in for a picture we do not have. */
function Weapon({ id, shown }: { id: string; shown: KillOptions['weapon'] }) {
  const { i18n } = useTranslation()
  const weapon = findWeapon(id)
  const icon =
    shown === 'name' ? null : weaponIcon(id, weapon.name, weapon.known ? weapon.kind : '')
  const name = weaponName(id, i18n.language)
  return (
    <>
      {icon && (
        <img
          src={icon}
          alt={shown === 'both' ? '' : name}
          className="h-[1.1em] w-auto drop-shadow-[0_0_1px_#000]"
        />
      )}
      {(shown !== 'icon' || !icon) && <span className="text-[0.8em]">{name}</span>}
    </>
  )
}
