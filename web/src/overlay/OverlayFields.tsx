import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LANGUAGES, type Language } from '../i18n'
import type { Colors, Visible } from '../map/scene'
import type { KillOptions, MapOptions } from './options'

const input = 'rounded border border-line bg-ink px-2 py-1'

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex items-center justify-between gap-3">
      <span>{label}</span>
      {children}
    </label>
  )
}

/** A number that is taken once it fits, so it can be typed digit by digit. */
export function NumberField(props: {
  label: string
  value: number
  min: number
  max: number
  onChange: (value: number) => void
}) {
  const { label, value, min, max, onChange } = props
  const [draft, setDraft] = useState<string | null>(null)
  return (
    <Field label={label}>
      <input
        type="number"
        min={min}
        max={max}
        value={draft ?? value}
        onChange={(event) => {
          setDraft(event.target.value)
          const next = Number(event.target.value || NaN)
          if (next >= min && next <= max) onChange(next)
        }}
        onBlur={() => setDraft(null)}
        className={`${input} w-24`}
      />
    </Field>
  )
}

function Select<T extends string>(props: {
  label: string
  value: T
  choices: readonly (readonly [T, string])[]
  onChange: (value: T) => void
}) {
  return (
    <Field label={props.label}>
      <select
        value={props.value}
        onChange={(event) => props.onChange(event.target.value as T)}
        className={input}
      >
        {props.choices.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </Field>
  )
}

function Slider(props: {
  label: string
  value: number
  min: number
  onChange: (value: number) => void
}) {
  return (
    <Field label={`${props.label}: ${props.value}%`}>
      <input
        type="range"
        aria-label={props.label}
        min={props.min}
        max={100}
        value={props.value}
        onChange={(event) => props.onChange(Number(event.target.value))}
        className="w-32 accent-accent"
      />
    </Field>
  )
}

function SideColors({ colors, onChange }: { colors: Colors; onChange: (colors: Colors) => void }) {
  const { t } = useTranslation()
  return (['allies', 'axis'] as const).map((side) => (
    <Field key={side} label={t(`board.${side}`)}>
      <input
        type="color"
        value={colors[side]}
        onChange={(event) => onChange({ ...colors, [side]: event.target.value })}
        className="h-6 w-10 cursor-pointer bg-transparent"
      />
    </Field>
  ))
}

export function LanguageField(props: { value: Language; onChange: (value: Language) => void }) {
  const { t } = useTranslation()
  return (
    <Select
      label={t('language.label')}
      value={props.value}
      choices={LANGUAGES.map((language) => [language, language.toUpperCase()] as const)}
      onChange={props.onChange}
    />
  )
}

export function KillFields(props: {
  options: KillOptions
  onChange: (options: KillOptions) => void
}) {
  const { t } = useTranslation()
  const { options, onChange } = props
  const set = (change: Partial<KillOptions>) => onChange({ ...options, ...change })
  return (
    <>
      <NumberField
        label={t('setup.lines')}
        value={options.lines}
        min={1}
        max={30}
        onChange={(lines) => set({ lines: Math.round(lines) })}
      />
      <NumberField
        label={t('setup.seconds')}
        value={options.seconds}
        min={0}
        max={600}
        onChange={(seconds) => set({ seconds })}
      />
      <NumberField
        label={t('setup.size')}
        value={options.size}
        min={8}
        max={100}
        onChange={(size) => set({ size })}
      />
      <Select
        label={t('setup.align')}
        value={options.align}
        choices={[
          ['left', t('setup.left')],
          ['right', t('setup.right')],
        ]}
        onChange={(align) => set({ align })}
      />
      <Select
        label={t('setup.weapon')}
        value={options.weapon}
        choices={[
          ['icon', t('setup.icon')],
          ['name', t('setup.name')],
          ['both', t('setup.both')],
        ]}
        onChange={(weapon) => set({ weapon })}
      />
      <Slider
        label={t('setup.plate')}
        value={options.plate}
        min={0}
        onChange={(plate) => set({ plate })}
      />
      <SideColors colors={options} onChange={set} />
    </>
  )
}

export function MapFields(props: { options: MapOptions; onChange: (options: MapOptions) => void }) {
  const { t } = useTranslation()
  const { options, onChange } = props
  const { visible } = options
  return (
    <>
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-slate-400">{t('layers.title')}</legend>
        {(Object.keys(visible) as (keyof Visible)[]).map((layer) => (
          <label key={layer} className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={visible[layer]}
              onChange={(event) =>
                onChange({ ...options, visible: { ...visible, [layer]: event.target.checked } })
              }
              className="accent-accent"
            />
            {t(`layers.${layer}`)}
          </label>
        ))}
      </fieldset>
      <Slider
        label={t('setup.opacity')}
        value={options.opacity}
        min={10}
        onChange={(opacity) => onChange({ ...options, opacity })}
      />
      <SideColors colors={options.colors} onChange={(colors) => onChange({ ...options, colors })} />
    </>
  )
}
