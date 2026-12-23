import { useTranslation } from 'react-i18next'
import { DEFAULT_DISPLAY, type Display } from '../map/display'
import type { Visible } from '../map/scene'

const LAYERS: (keyof Visible)[] = [
  'territory',
  'points',
  'players',
  'garrisons',
  'outposts',
  'vehicles',
]

interface Props {
  display: Display
  onChange: (display: Display) => void
}

/** What the map draws and in which colours; both are remembered. */
export function DisplaySettings({ display, onChange }: Props) {
  const { t } = useTranslation()
  const { visible, colors } = display
  return (
    <div className="absolute left-3 top-3 flex flex-col gap-1 rounded border border-line bg-ink/80 px-3 py-2 text-sm">
      <fieldset className="flex flex-col gap-1">
        <legend className="sr-only">{t('layers.title')}</legend>
        {LAYERS.map((name) => (
          <label key={name} className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={visible[name]}
              onChange={(event) =>
                onChange({ ...display, visible: { ...visible, [name]: event.target.checked } })
              }
              className="accent-accent"
            />
            {t(`layers.${name}`)}
          </label>
        ))}
      </fieldset>
      <details>
        <summary className="cursor-pointer text-slate-400">{t('display.colors')}</summary>
        <div className="mt-1 flex flex-col gap-1">
          {(['allies', 'axis'] as const).map((side) => (
            <label key={side} className="flex cursor-pointer items-center gap-2">
              <input
                type="color"
                value={colors[side]}
                onChange={(event) =>
                  onChange({ ...display, colors: { ...colors, [side]: event.target.value } })
                }
                className="h-5 w-7 cursor-pointer bg-transparent"
              />
              {t(`board.${side}`)}
            </label>
          ))}
          <button
            type="button"
            onClick={() => onChange(DEFAULT_DISPLAY)}
            className="rounded border border-line px-2 py-0.5 hover:border-accent"
          >
            {t('display.reset')}
          </button>
        </div>
      </details>
    </div>
  )
}
