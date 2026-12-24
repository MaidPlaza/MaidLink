import React, { useEffect, useRef, useState } from 'react'
import { api } from '@/lib/api'
import {
  useAddons, setAddonEnabled, refreshAddons, useAllowDangerous, setDangerousAllowed,
} from '@/lib/addons'
import { useSettingsSnapshot } from '@/lib/settings'
import { Row, SettingControl } from './SettingRow'
import Toggle from './Toggle'

function AddonLog({ id }) {
  const [open, setOpen] = useState(false)
  const [lines, setLines] = useState(null)
  const [error, setError] = useState('')

  async function load() {
    try {
      const r = await api.addonLog(id, 200)
      if (r.ok) { setLines(r.lines || []); setError('') }
      else setError(r.error || 'Журнал не открылся')
    } catch (e) {
      setError(e?.message || 'Журнал не открылся')
    }
  }

  function toggle() {
    const next = !open
    setOpen(next)
    if (next) load()
  }

  return (
    <div className="settings-addons-log">
      <div className="settings-addons-log-head">
        <button className="settings-addons-log-toggle" onClick={toggle}>
          {open ? 'Скрыть журнал' : 'Журнал'}
        </button>
        {open && <button className="settings-addons-log-toggle" onClick={load}>Обновить</button>}
      </div>
      {open && (
        error
          ? <div className="settings-addons-reason">{error}</div>
          : <pre className="settings-addons-log-text">
              {lines === null ? '…' : (lines.length ? lines.join('\n') : 'Пока пусто.')}
            </pre>
      )}
    </div>
  )
}

function ConsentCard({ addon, permissions, onAccept, onCancel }) {
  const [ack, setAck] = useState(false)
  const danger = permissions.filter((p) => p.danger)
  const ref = useRef(null)
  useEffect(() => { ref.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [])
  return (
    <div className="settings-addons-consent" ref={ref}>
      <div>«{addon.name || addon.id}» просит разрешения:</div>
      <ul className="settings-addons-consent-list">
        {permissions.map((p) => (
          <li key={p.id} className={p.danger ? 'is-danger' : (p.loud ? 'is-loud' : '')}>
            {p.label}
            {p.detail && <span className="settings-addons-consent-detail"> — {p.detail}</span>}
          </li>
        ))}
      </ul>
      {danger.length > 0 && (
        <div className="settings-addons-danger-risks">
          {danger.map((p) => (
            <React.Fragment key={p.id}>
              <div className="settings-addons-danger-title">
                {danger.length > 1
                  ? `«${p.label}» — чем вы рискуете:`
                  : 'Это опасное разрешение. Чем вы рискуете:'}
              </div>
              <ul className="settings-addons-consent-list">
                {(p.risks || []).map((r, i) => <li key={i}>{r}</li>)}
              </ul>
              {p.note && <div className="settings-addons-danger-note">{p.note}</div>}
            </React.Fragment>
          ))}
          <label className="settings-addons-danger-ack">
            <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />
            Я понимаю эти риски
          </label>
        </div>
      )}
      <div className="settings-addons-consent-actions">
        <button className="settings-addons-consent-cancel" onClick={onCancel}>Отмена</button>
        <button className="settings-addons-consent-accept" disabled={danger.length > 0 && !ack}
          onClick={() => onAccept(danger.length > 0 && ack)}>Разрешить и включить</button>
      </div>
    </div>
  )
}

function DangerPolicy({ allow, onChange }) {
  return (
    <div className="settings-addons-danger-policy">
      <div className="settings-addons-item-head">
        <span className="settings-addons-label">Разрешить опасные разрешения</span>
        <Toggle value={allow} onChange={onChange} />
      </div>
      <div className="settings-addons-desc">
        Такие аддоны читают и меняют ответы персонажа своим кодом и могут сами вызывать
        его инструменты. Включайте, только если доверяете автору аддона. Выключение сразу
        останавливает все такие аддоны.
      </div>
    </div>
  )
}

function AddonOptions({ id }) {
  const items = useSettingsSnapshot().filter((d) => d.addon === id && !d.hidden)
  if (!items.length) return null
  return (
    <div className="settings-addons-options">
      {items.map((d, i) => {
        if (d.type === 'custom' && d.component) {
          const Comp = d.component
          return <Comp key={d.id} open />
        }
        return (
          <Row key={d.id} label={d.label} last={i === items.length - 1}>
            <SettingControl descriptor={d} />
          </Row>
        )
      })}
    </div>
  )
}

export default function AddonsSettings() {
  const addons = useAddons()
  const allowDangerous = useAllowDangerous()
  const [dropOver, setDropOver] = useState(false)
  const [path, setPath] = useState('')
  const [note, setNote] = useState('')
  const [noteOk, setNoteOk] = useState(false)
  const [consent, setConsent] = useState(null)
  const [failed, setFailed] = useState({})
  useEffect(() => { refreshAddons(1) }, [])

  function setFail(id, text) {
    setFailed((prev) => {
      const next = { ...prev }
      if (text) next[id] = text
      else delete next[id]
      return next
    })
  }

  async function toggle(addon, on) {
    setFail(addon.id, '')
    if (consent?.id === addon.id && !on) setConsent(null)
    const r = await setAddonEnabled(addon.id, on)
    if (r.ok) return
    if (r.needsConsent) setConsent({ id: addon.id, permissions: r.permissions })
    else setFail(addon.id, r.error)
  }

  async function accept(risksAck) {
    if (!consent) return
    const { id, permissions } = consent
    setConsent(null)
    const r = await setAddonEnabled(id, true, permissions.map((p) => p.id), risksAck)
    if (!r.ok) setFail(id, r.needsConsent ? 'разрешения изменились — включите ещё раз' : r.error)
  }

  async function setPolicy(on) {
    if (!on && consent && addons.find((a) => a.id === consent.id)?.danger) setConsent(null)
    for (const a of addons) if (a.danger) setFail(a.id, '')
    await setDangerousAllowed(on)
  }

  async function pickPackage() {
    setNoteOk(false)
    if (path.trim()) { install(path.trim()); return }
    if (!window.maidlink?.pickFile) { setNote('Впишите путь к .zip-пакету в поле.'); return }
    const p = await window.maidlink.pickFile('addon')
    if (p) install(p)
  }

  async function install(p) {
    if (!p) return
    setNote(''); setNoteOk(false)
    let r
    try { r = await api.installAddon(p) } catch { setNote('не удалось связаться с бэкендом'); return }
    if (!r.ok) { setNote(r.error || 'не удалось установить аддон'); return }
    setPath('')
    setNoteOk(true)
    const name = r.addon?.name || r.addon?.id
    if (r.needs_consent && r.addon?.id) {
      setNote(`Установлен: ${name}. Посмотрите, что он просит, и включите.`)
      setConsent({ id: r.addon.id, permissions: r.permissions || [] })
    } else {
      setNote(r.replaced ? `Обновлён: ${name}.` : `Установлен: ${name}. Включите его в списке ниже.`)
    }
    refreshAddons()
  }

  function onDrop(e) {
    e.preventDefault()
    setDropOver(false)
    const f = e.dataTransfer?.files?.[0]
    if (!f) return
    const n = f.name.toLowerCase()
    if (!n.endsWith('.zip') && !n.endsWith('.maidaddon')) {
      setNoteOk(false); setNote('Нужен .zip-пакет аддона'); return
    }
    const p = window.maidlink?.getPathForFile?.(f)
    if (p) install(p)
    else { setNoteOk(false); setNote('Перетаскивание доступно в приложении; в браузере укажите путь.') }
  }

  const showPolicy = allowDangerous || addons.some((a) => a.danger)
  const enabledCount = addons.filter((a) => a.enabled).length
  return (
    <div
      className="settings-addons"
      onDragOver={(e) => { e.preventDefault(); setDropOver(true) }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDropOver(false) }}
      onDrop={onDrop}
    >
      <div className={`settings-addons-drop${dropOver ? ' is-over' : ''}`}>
        <div className="settings-addons-drop-text">Перетащите сюда <b>.zip</b>-пакет аддона или выберите файл</div>
        <div className="settings-addons-path">
          <input value={path} onChange={(e) => setPath(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && path.trim()) pickPackage() }}
            placeholder="…или путь к пакету" className="settings-addons-input" />
          <button onClick={pickPackage} className="settings-addons-button">
            {path.trim() ? 'Установить' : 'Выбрать файл'}
          </button>
        </div>
        {note && <div className={`settings-addons-note${noteOk ? ' is-ok' : ''}`}>{note}</div>}
      </div>

      {showPolicy && <DangerPolicy allow={allowDangerous} onChange={setPolicy} />}

      <div className="settings-addons-summary">
        {addons.length
          ? `Установлено: ${addons.length}, включено: ${enabledCount}. Аддон действует сразу после включения.`
          : 'Аддонов пока нет — установите пакет.'}
      </div>

      {addons.map((a) => (
        <div key={a.id} className={`settings-addons-item${a.enabled ? ' is-enabled' : ''}`}>
          <div className="settings-addons-item-head">
            <span className="settings-addons-label">
              {a.name || a.id}
              {a.danger && <span className="settings-addons-danger-badge">опасное</span>}
            </span>
            <Toggle value={!!a.enabled} onChange={(v) => toggle(a, v)} />
          </div>
          {a.description && <div className="settings-addons-desc">{a.description}</div>}
          {a.disabled_reason && !a.enabled && (
            <div className="settings-addons-reason">Выключен приложением. {a.disabled_reason}</div>
          )}
          {!!a.errors?.length && (
            <div className="settings-addons-reason">Ошибки в аддоне: {a.errors.join('; ')}</div>
          )}
          {a.danger_reason && !a.enabled && !failed[a.id] && (a.switched_on || !allowDangerous) && (
            <div className="settings-addons-reason">{a.danger_reason}</div>
          )}
          {failed[a.id] && <div className="settings-addons-reason">{failed[a.id]}</div>}
          {!a.enabled && a.needs_consent && a.switched_on && !a.danger_reason && consent?.id !== a.id && (
            <div className="settings-addons-desc">
              Обновление просит новые разрешения — включите аддон, чтобы их посмотреть.
            </div>
          )}
          {consent?.id === a.id && (
            <ConsentCard addon={a} permissions={consent.permissions}
              onAccept={accept} onCancel={() => setConsent(null)} />
          )}
          {a.enabled && <AddonOptions id={a.id} />}
          {a.has_code && <AddonLog id={a.id} />}
        </div>
      ))}
    </div>
  )
}
