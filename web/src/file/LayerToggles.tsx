import { useTranslation } from 'react-i18next'
import type { Visible } from '../map/scene'

const ORDER: (keyof Visible)[] = [
  'territory',
  'points',
  'players',
  'garrisons',
  'outposts',
  'vehicles',
]

interface Props {
  visible: Visible
  onChange: (visible: Visible) => void
}

/** A checkbox for each thing the map draws, so any of them can be hidden. */
export function LayerToggles({ visible, onChange }: Props) {
  const { t } = useTranslation()
  return (
    <fieldset className="absolute left-3 top-3 flex flex-col gap-1 rounded border border-line bg-ink/80 px-3 py-2 text-sm">
      <legend className="sr-only">{t('layers.title')}</legend>
      {ORDER.map((name) => (
        <label key={name} className="flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={visible[name]}
            onChange={(event) => onChange({ ...visible, [name]: event.target.checked })}
            className="accent-accent"
          />
          {t(`layers.${name}`)}
        </label>
      ))}
    </fieldset>
  )
}
