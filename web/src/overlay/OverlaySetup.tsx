import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { AppLink } from '../app/control'
import type { Language } from '../i18n'
import type { OpenSocket } from '../live/useStream'
import { LinkBox } from './LinkBox'
import { Field, KillFields, LanguageField, MapFields, NumberField } from './OverlayFields'
import { overlayLink, parseStream, type Stream } from './link'
import { killOptions, killQuery, mapOptions, mapQuery, type OverlayKind } from './options'
import { Preview } from './Preview'

/** The usual size of a browser source for each overlay. */
const SIZES = { kills: { width: 600, height: 300 }, map: { width: 600, height: 600 } }

interface Props {
  /** The desktop app, if this is its window: its stream is the usual one then. */
  app: AppLink | null
  open?: OpenSocket
}

/** Builds the link of an overlay for OBS, with a preview of the page behind it. */
export function OverlaySetup({ app, open }: Props) {
  const { t, i18n } = useTranslation()
  const [kind, setKind] = useState<OverlayKind>('kills')
  const [kills, setKills] = useState(() => killOptions(''))
  const [map, setMap] = useState(() => mapOptions(''))
  const [sizes, setSizes] = useState(SIZES)
  const [language, setLanguage] = useState<Language | null>(null)
  const [address, setAddress] = useState('')
  const [real, setReal] = useState(false)

  const lang = language ?? (i18n.language as Language)
  const query = kind === 'kills' ? killQuery({ ...kills, lang }) : mapQuery({ ...map, lang })
  const own = app !== null && !address.trim()
  const stream: Stream | null = own ? { address: null, token: app.token } : parseStream(address)
  const page = `${location.origin}${location.pathname}`
  const link = stream && overlayLink(page, kind, query, stream)
  const size = sizes[kind]
  const resize = (change: Partial<typeof size>) =>
    setSizes({ ...sizes, [kind]: { ...size, ...change } })

  return (
    <div className="mx-auto flex h-full max-w-6xl gap-6 text-sm">
      <form
        aria-label={t('setup.title')}
        onSubmit={(event) => event.preventDefault()}
        className="flex w-72 shrink-0 flex-col gap-2 overflow-auto pr-2"
      >
        <div role="group" aria-label={t('setup.kind')} className="flex gap-1">
          {(['kills', 'map'] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={kind === value}
              onClick={() => setKind(value)}
              className="flex-1 rounded border border-line px-3 py-1 hover:border-accent aria-pressed:border-accent aria-pressed:text-accent"
            >
              {t(`setup.${value}`)}
            </button>
          ))}
        </div>
        <AddressField app={app !== null} onChange={setAddress} />
        <NumberField
          key={`width-${kind}`}
          label={t('setup.width')}
          value={size.width}
          min={100}
          max={3840}
          onChange={(width) => resize({ width })}
        />
        <NumberField
          key={`height-${kind}`}
          label={t('setup.height')}
          value={size.height}
          min={100}
          max={2160}
          onChange={(height) => resize({ height })}
        />
        {kind === 'kills' ? (
          <KillFields options={kills} onChange={setKills} />
        ) : (
          <MapFields options={map} onChange={setMap} />
        )}
        <LanguageField value={lang} onChange={setLanguage} />
      </form>

      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={real && link !== null}
            disabled={link === null}
            onChange={(event) => setReal(event.target.checked)}
            className="accent-accent"
          />
          {t('setup.real')}
        </label>
        <Preview src={real && link ? link : overlayLink(page, kind, query, 'sample')} {...size} />
        {link ? (
          <LinkBox link={link} kind={kind} own={own} open={open} />
        ) : (
          <p className="text-amber-400">
            {t(address.trim() ? 'setup.badAddress' : 'setup.needAddress')}
          </p>
        )}
        <p className="text-slate-400">{t('setup.obs', size)}</p>
        {own && <p className="text-slate-400">{t('setup.untilRestart')}</p>}
        {!own && (
          <p className="text-slate-400">{t('setup.allowOrigin', { origin: location.origin })}</p>
        )}
      </div>
    </div>
  )
}

/** Taken on leaving the field or on Enter, not with every letter typed. */
function AddressField({ app, onChange }: { app: boolean; onChange: (address: string) => void }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState('')
  return (
    <Field label={t('setup.stream')}>
      <input
        type="password"
        autoComplete="off"
        value={draft}
        placeholder={app ? t('setup.thisApp') : 'ws://127.0.0.1:7790/stream'}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={() => onChange(draft)}
        onKeyDown={(event) => event.key === 'Enter' && onChange(draft)}
        className="min-w-0 flex-1 rounded border border-line bg-ink px-2 py-1"
      />
    </Field>
  )
}
