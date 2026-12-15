import React, { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import Dropdown from './Dropdown'
import { useCloudForm, NEW, OTHER, LONG_LIST } from '../cloud/useCloudForm'

const VISION_OPTIONS = [
  { value: '', label: 'По профилю' },
  { value: 'on', label: 'Понимает' },
  { value: 'off', label: 'Не понимает' },
]

export default function CloudModelSettings({ onChanged, syncKey = '' }) {
  const [info, setInfo] = useState(null)
  const [editing, setEditing] = useState(false)
  const [confirmForget, setConfirmForget] = useState(false)
  const [note, setNote] = useState('')
  const f = useCloudForm(info, { active: editing })

  const refresh = async () => {
    try { setInfo(await api.cloudInfo()) } catch {}
  }
  useEffect(() => { refresh() }, [syncKey])

  if (!Array.isArray(info?.endpoints)) return null

  const connect = async () => {
    const r = await f.submit()
    if (!r) return
    setEditing(false)
    setConfirmForget(false)
    setNote(r.warning
      || `Подключено: ${r.label || f.effectiveModel}. Применится на следующем сообщении.`)
    await refresh()
    if (onChanged) onChanged()
  }

  const forget = async () => {
    const ok = await f.forget()
    setConfirmForget(false)
    if (ok) await refresh()
  }

  const state = info.active
    ? `${info.model || info.model_id}${info.key_ok === false ? ' · нет ключа' : ''}`
    : 'не подключена'
  const err = f.error

  const endpointOptions = [
    ...f.endpoints.map((e) => ({ value: e.base, label: e.ready ? e.label : `${e.label} · нет ключа` })),
    { value: NEW, label: 'Новый адрес…' },
  ]
  const names = f.selected && !f.shown.includes(f.selected) ? [f.selected, ...f.shown] : f.shown
  const modelOptions = [
    ...(!f.manual && !f.selected && f.models
      ? [{ value: '', label: `выберите из ${f.models.length}` }] : []),
    ...names.map((id) => ({ value: id, label: f.recommended[id] ? `${id} · советуем` : id })),
    { value: OTHER, label: 'Другое название…' },
  ]
  const advice = f.recommended[f.selected]
  const profileOptions = [
    { value: '', label: 'По названию модели' },
    ...f.profiles,
  ]
  const keyHint = f.keyStored ? 'сохранён — можно не вводить'
    : f.keyNeeded ? 'ключ для этого адреса' : 'этому адресу не нужен'

  return (
    <div>
      <div className={`settings-protection-row${editing ? '' : ' is-last'}`}>
        <span className="settings-protection-row-label">Облачная модель: {state}</span>
        {editing ? (
          <button className="settings-protection-button is-cancel" disabled={f.busy}
                  onClick={() => { setEditing(false); setConfirmForget(false) }}>
            Отмена
          </button>
        ) : (
          <button className="settings-protection-button"
                  onClick={() => { setNote(''); setEditing(true) }}>
            {info.active ? 'Изменить' : 'Подключить'}
          </button>
        )}
      </div>

      {editing && (
        <>
          {f.endpoints.length > 0 && (
            <div className="settings-protection-row">
              <span className="settings-protection-row-label">Адрес</span>
              <span className="settings-protection-actions">
                <Dropdown value={f.endpointId} options={endpointOptions}
                          onChange={(v) => { setConfirmForget(false); f.chooseEndpoint(v) }}
                          className="model-details-dropdown" />
                {f.endpoint && !f.endpoint.current && !confirmForget && (
                  <button className="settings-protection-button is-cancel" disabled={f.busy}
                          onClick={() => setConfirmForget(true)}>
                    Удалить
                  </button>
                )}
              </span>
            </div>
          )}
          {confirmForget && f.endpoint && (
            <div className="settings-protection-row">
              <span className="model-settings-note">
                Адрес {f.endpoint.label} и его ключ будут удалены из приложения.
              </span>
              <span className="settings-protection-actions">
                <button className="settings-protection-button" disabled={f.busy} onClick={forget}>
                  Удалить
                </button>
                <button className="settings-protection-button is-cancel" disabled={f.busy}
                        onClick={() => setConfirmForget(false)}>
                  Оставить
                </button>
              </span>
            </div>
          )}
          {f.endpointId === NEW && (
            <div className="settings-protection-row">
              <span className="settings-protection-row-label">Адрес API</span>
              <input className="settings-protection-input settings-cloud-wide" type="text"
                     autoComplete="off" spellCheck={false}
                     placeholder="https://api.example.com/v1"
                     value={f.base} disabled={f.busy}
                     onChange={(e) => f.setBase(e.target.value)} />
            </div>
          )}
          <div className="settings-protection-row">
            <span className="settings-protection-row-label">Ключ API</span>
            <input className="settings-protection-input settings-cloud-wide" type="password"
                   autoComplete="off" spellCheck={false}
                   placeholder={keyHint}
                   value={f.key} disabled={f.busy}
                   onChange={(e) => f.setKey(e.target.value)}
                   onKeyDown={(e) => {
                     if (e.key !== 'Enter') return
                     if (f.canSubmit) connect()
                     else if (!f.models && f.canList) f.loadList()
                   }} />
          </div>
          <div className="settings-protection-row">
            <span className="settings-protection-row-label">Модель</span>
            {f.models ? (
              <Dropdown value={f.manual ? OTHER : f.selected} options={modelOptions}
                        onChange={(id) => { if (id) f.pickModel(id) }}
                        className="model-details-dropdown" />
            ) : (
              <button className="settings-protection-button is-cancel"
                      disabled={!f.canList || f.busy} onClick={f.loadList}>
                {f.listBusy ? 'Запрашиваю список…' : 'Показать модели'}
              </button>
            )}
          </div>
          {f.models && f.models.length > LONG_LIST && (
            <div className="settings-protection-row">
              <span className="settings-protection-row-label">
                Поиск в списке ({f.shown.length} из {f.models.length})
              </span>
              <input className="settings-protection-input settings-cloud-wide" type="text"
                     autoComplete="off" spellCheck={false}
                     placeholder="часть названия"
                     value={f.query} disabled={f.busy}
                     onChange={(e) => f.setQuery(e.target.value)} />
            </div>
          )}
          {f.manual && (
            <div className="settings-protection-row">
              <span className="settings-protection-row-label">Название модели</span>
              <input className="settings-protection-input settings-cloud-wide" type="text"
                     autoComplete="off" spellCheck={false}
                     placeholder="как у провайдера"
                     value={f.model} disabled={f.busy}
                     onChange={(e) => f.typeModel(e.target.value)} />
            </div>
          )}
          {!f.models && f.listNote && (
            <div className="settings-protection-row">
              <span className="model-settings-note">{f.listNote}</span>
            </div>
          )}
          <div className="settings-protection-row">
            <span className="settings-protection-row-label">Профиль</span>
            <Dropdown value={f.profile} options={profileOptions}
                      onChange={f.setProfile} className="model-details-dropdown" />
          </div>
          <div className="settings-protection-row">
            <span className="settings-protection-row-label">Картинки</span>
            <Dropdown value={f.vision} options={VISION_OPTIONS}
                      onChange={f.setVision} className="model-details-dropdown" />
          </div>
          <div className="settings-protection-row is-last">
            <span className="model-settings-note">
              {advice ? `${advice.hint} ` : ''}
              Переписка, память персонажа и картинки из чата будут уходить провайдеру
              по этому адресу; оплата — по его тарифам.
            </span>
            <button className="settings-protection-button" onClick={connect}
                    disabled={!f.canSubmit}>
              {f.busy ? 'Проверяю…' : 'Подключить'}
            </button>
          </div>
          {err && <div className="settings-protection-error">{err.text}</div>}
        </>
      )}
      {!editing && note && <div className="model-settings-note">{note}</div>}
      {!editing && !note && info.active && (
        <div className="model-settings-note">
          Чтобы вернуться к модели на этом компьютере, выберите пресет выше.
        </div>
      )}
    </div>
  )
}
