import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { errorText } from './errors'
import type { ConnectionInfo } from './control'

const LIFETIMES = { day: 24, week: 7 * 24, month: 30 * 24, always: null } as const
type Lifetime = keyof typeof LIFETIMES

/** An export is a few hundred characters, and the core hangs up on very long messages. */
const MAX_TEXT = 3000

const input = 'rounded border border-line bg-transparent px-2 py-1 text-slate-100'
const button = 'rounded border border-line px-3 py-1 hover:border-accent'

interface PanelProps {
  title: string
  action: string
  onSubmit: () => Promise<void>
  onClose: () => void
  children: ReactNode
}

/** A form that shows why its action failed and does not run it twice at once. */
function Panel({ title, action, onSubmit, onClose, children }: PanelProps) {
  const { t } = useTranslation()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await onSubmit()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure))
    }
    setBusy(false)
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      aria-label={title}
      className="flex flex-col gap-2 rounded border border-line p-3 text-sm"
    >
      <h3 className="font-medium">{title}</h3>
      {children}
      {error && <p className="text-amber-400">{errorText(t, error)}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="rounded border border-accent px-3 py-1 text-accent disabled:opacity-50"
        >
          {action}
        </button>
        <button type="button" onClick={onClose} className={button}>
          {t('servers.close')}
        </button>
      </div>
    </form>
  )
}

function PasswordField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const { t } = useTranslation()
  return (
    <label className="flex flex-col gap-1">
      {t('servers.exportPassword')}
      <input
        className={input}
        type="password"
        autoComplete="off"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  )
}

interface ExportProps {
  server: ConnectionInfo
  onExport: (password: string, hours: number | null) => Promise<string>
  onClose: () => void
}

/** Seals a server with a password into a line of text to send to someone. */
export function ExportForm({ server, onExport, onClose }: ExportProps) {
  const { t } = useTranslation()
  const [password, setPassword] = useState('')
  const [lifetime, setLifetime] = useState<Lifetime>('week')
  const [text, setText] = useState('')
  const [copied, setCopied] = useState(false)
  const output = useRef<HTMLTextAreaElement>(null)

  /** The text goes with the password and lifetime it was made with. */
  function forget() {
    setText('')
    setCopied(false)
  }

  async function create() {
    forget()
    setText(await onExport(password, LIFETIMES[lifetime]))
  }

  async function copy() {
    output.current?.select()
    await navigator.clipboard.writeText(text)
    setCopied(true)
  }

  return (
    <Panel
      title={`${t('servers.export')}: ${server.name}`}
      action={t('servers.makeExport')}
      onSubmit={create}
      onClose={onClose}
    >
      <PasswordField
        value={password}
        onChange={(value) => {
          setPassword(value)
          forget()
        }}
      />
      <p className="text-slate-400">{t('servers.exportHint')}</p>
      <label className="flex flex-col gap-1">
        {t('servers.lifetime')}
        <select
          className="rounded border border-line bg-panel px-2 py-1"
          value={lifetime}
          onChange={(event) => {
            setLifetime(event.target.value as Lifetime)
            forget()
          }}
        >
          {(Object.keys(LIFETIMES) as Lifetime[]).map((name) => (
            <option key={name} value={name}>
              {t(`servers.lifetimes.${name}`)}
            </option>
          ))}
        </select>
      </label>
      {text && (
        <div className="flex items-start gap-2">
          <textarea
            ref={output}
            readOnly
            rows={4}
            aria-label={t('servers.importText')}
            className={`${input} flex-1 break-all font-mono text-xs`}
            value={text}
            onFocus={(event) => event.target.select()}
          />
          {/* Without access to the clipboard the text is left selected for Ctrl+C. */}
          <button type="button" onClick={() => void copy().catch(() => {})} className={button}>
            {t(copied ? 'servers.copied' : 'servers.copy')}
          </button>
        </div>
      )}
    </Panel>
  )
}

interface ImportProps {
  onImport: (text: string, password: string) => Promise<void>
  onClose: () => void
}

/** Opens the text another Lamacast exported and saves the server in it. */
export function ImportForm({ onImport, onClose }: ImportProps) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [password, setPassword] = useState('')

  return (
    <Panel
      title={t('servers.import')}
      action={t('servers.import')}
      onSubmit={() => onImport(text, password)}
      onClose={onClose}
    >
      <label className="flex flex-col gap-1">
        {t('servers.importText')}
        <textarea
          rows={4}
          maxLength={MAX_TEXT}
          spellCheck={false}
          placeholder="lcx1.…"
          className={`${input} break-all font-mono text-xs`}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <PasswordField value={password} onChange={setPassword} />
    </Panel>
  )
}
