import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { errorText } from './errors'
import type { ConnectionFields, ConnectionInfo } from './control'

interface Props {
  editing: ConnectionInfo | null
  onSave: (fields: ConnectionFields) => Promise<void>
  onCancel: () => void
}

const input = 'rounded border border-line bg-transparent px-2 py-1 text-slate-100'

/** Adds a server or edits one; the password is never shown again once saved. */
export function ConnectionForm({ editing, onSave, onCancel }: Props) {
  const { t } = useTranslation()
  const [fields, setFields] = useState<ConnectionFields>({
    id: editing?.id,
    name: editing?.name ?? '',
    kind: editing?.kind ?? 'rcon',
    address: editing?.address ?? '',
    secret: '',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (change: Partial<ConnectionFields>) => setFields((old) => ({ ...old, ...change }))

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await onSave(fields)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure))
      setBusy(false)
    }
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      aria-label={t(editing ? 'servers.edit' : 'servers.add')}
      className="flex flex-col gap-2 rounded border border-line p-3 text-sm"
    >
      <label className="flex flex-col gap-1">
        {t('servers.name')}
        <input
          className={input}
          value={fields.name}
          onChange={(e) => set({ name: e.target.value })}
        />
      </label>
      <fieldset className="flex gap-4">
        <legend className="sr-only">{t('servers.kind')}</legend>
        {(['rcon', 'crcon'] as const).map((kind) => (
          <label key={kind} className="flex items-center gap-1">
            <input
              type="radio"
              name="kind"
              checked={fields.kind === kind}
              onChange={() => set({ kind })}
            />
            {t(`servers.${kind}`)}
          </label>
        ))}
      </fieldset>
      <label className="flex flex-col gap-1">
        {t('servers.address')}
        <input
          className={input}
          value={fields.address}
          placeholder={fields.kind === 'rcon' ? '203.0.113.5:7779' : 'https://crcon.example'}
          onChange={(e) => set({ address: e.target.value })}
        />
      </label>
      <label className="flex flex-col gap-1">
        {t(fields.kind === 'rcon' ? 'servers.password' : 'servers.token')}
        <input
          className={input}
          type="password"
          autoComplete="off"
          value={fields.secret}
          placeholder={editing ? t('servers.keepSecret') : ''}
          onChange={(e) => set({ secret: e.target.value })}
        />
      </label>
      {fields.kind === 'crcon' && <p className="text-slate-400">{t('servers.crconHint')}</p>}
      {error && <p className="text-amber-400">{errorText(t, error)}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="rounded border border-accent px-3 py-1 text-accent disabled:opacity-50"
        >
          {t('servers.save')}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('servers.cancel')}
        </button>
      </div>
    </form>
  )
}
