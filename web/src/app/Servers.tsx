import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ConnectionForm } from './ConnectionForm'
import { errorText } from './errors'
import { ExportForm, ImportForm } from './Transfer'
import type { ConnectionFields, ConnectionInfo } from './control'

type Ask = <T = unknown>(op: string, fields?: Record<string, unknown>) => Promise<T>

const button = 'rounded border border-line px-3 py-1 hover:border-accent'

/** The saved servers: add, edit, remove, and connect to one. */
export function Servers({ ask }: { ask: Ask }) {
  const { t, i18n } = useTranslation()
  const [servers, setServers] = useState<ConnectionInfo[]>([])
  const [editing, setEditing] = useState<ConnectionInfo | 'new' | null>(null)
  const [exporting, setExporting] = useState<ConnectionInfo | null>(null)
  const [importing, setImporting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(
    () =>
      ask<ConnectionInfo[]>('connections').then(setServers, (failure: Error) =>
        setError(failure.message),
      ),
    [ask],
  )
  useEffect(() => {
    void reload()
  }, [reload])

  async function save(fields: ConnectionFields) {
    await ask('save', { connection: fields })
    setEditing(null)
    await reload()
  }

  async function importServer(text: string, password: string) {
    await ask('import', { text, password })
    setImporting(false)
    await reload()
  }

  async function remove(server: ConnectionInfo) {
    if (!window.confirm(t('servers.deleteQuestion', { name: server.name }))) return
    await ask('delete', { connection: server.id })
    await reload()
  }

  function connect(server: ConnectionInfo) {
    setError(null)
    ask('connect', { connection: server.id }).catch((failure: Error) => setError(failure.message))
  }

  function validity({ expires, expired }: ConnectionInfo) {
    if (expired) return t('servers.expired')
    if (expires === null) return t('servers.imported')
    const when = new Date(expires).toLocaleString(i18n.language, {
      dateStyle: 'short',
      timeStyle: 'short',
    })
    return t('servers.expires', { when })
  }

  return (
    <section aria-label={t('servers.title')} className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">{t('servers.title')}</h2>
        {editing === null && !importing && (
          <span className="flex gap-2">
            <button type="button" onClick={() => setImporting(true)} className={button}>
              {t('servers.import')}
            </button>
            <button type="button" onClick={() => setEditing('new')} className={button}>
              {t('servers.add')}
            </button>
          </span>
        )}
      </div>
      {error && <p className="text-amber-400">{errorText(t, error)}</p>}
      {editing !== null && (
        <ConnectionForm
          editing={editing === 'new' ? null : editing}
          onSave={save}
          onCancel={() => setEditing(null)}
        />
      )}
      {importing && <ImportForm onImport={importServer} onClose={() => setImporting(false)} />}
      {exporting && (
        <ExportForm
          key={exporting.id}
          server={exporting}
          onExport={(password, hours) =>
            ask<string>('export', { connection: exporting.id, password, hours })
          }
          onClose={() => setExporting(null)}
        />
      )}
      {servers.length === 0 && editing === null && (
        <p className="text-slate-400">{t('servers.none')}</p>
      )}
      <ul className="flex flex-col gap-2">
        {servers.map((server) => (
          <li
            key={server.id}
            className="flex flex-wrap items-center gap-2 rounded border border-line p-2 text-sm"
          >
            <span className="font-medium text-slate-100">{server.name}</span>
            <span className="text-xs uppercase text-slate-400">{server.kind}</span>
            <span className="text-slate-400">{server.address}</span>
            {server.imported && (
              <span className={server.expired ? 'text-amber-400' : 'text-slate-400'}>
                {validity(server)}
              </span>
            )}
            <span className="ml-auto flex gap-2">
              <button
                type="button"
                onClick={() => connect(server)}
                className="rounded border border-accent px-3 py-1 text-accent"
              >
                {t('servers.connect')}
              </button>
              {!server.imported && (
                <>
                  <button type="button" onClick={() => setEditing(server)} className={button}>
                    {t('servers.edit')}
                  </button>
                  <button type="button" onClick={() => setExporting(server)} className={button}>
                    {t('servers.export')}
                  </button>
                </>
              )}
              <button type="button" onClick={() => void remove(server)} className={button}>
                {t('servers.delete')}
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
