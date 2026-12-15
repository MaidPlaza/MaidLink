import React, { useState } from 'react'
import { NEW, OTHER, LONG_LIST } from './useCloudForm'

export default function SetupCloudForm({ f, disabled = false }) {
  const [confirmForget, setConfirmForget] = useState(false)
  const err = f.error
  const bad = (field) => (err?.field === field ? ' is-error' : '')
  const off = disabled || f.busy
  const linkClass = 'setup-wizard-link setup-wizard-link--button setup-wizard-cloud-more'
  const keyHint = f.keyStored ? 'Ключ уже сохранён — поле можно оставить пустым'
    : f.keyNeeded ? 'Ключ для этого адреса' : 'Этому адресу ключ не нужен'

  async function forget() {
    await f.forget()
    setConfirmForget(false)
  }

  return (
    <div className="setup-wizard-cloud">
      <div className="setup-wizard-field-label">Адрес API (совместимый с OpenAI)</div>
      {f.endpoints.length > 0 && (
        <div className="setup-wizard-choices setup-wizard-choices--column">
          {f.endpoints.map((e) => (
            <label key={e.base} className="setup-wizard-choice">
              <input type="radio" name="setup-cloud-endpoint" disabled={off}
                     checked={f.endpointId === e.base}
                     onChange={() => { setConfirmForget(false); f.chooseEndpoint(e.base) }} />
              <span><b>{e.label}</b>{e.ready ? '' : ' — нет ключа'}</span>
            </label>
          ))}
          <label className="setup-wizard-choice">
            <input type="radio" name="setup-cloud-endpoint" disabled={off}
                   checked={f.endpointId === NEW}
                   onChange={() => { setConfirmForget(false); f.chooseEndpoint(NEW) }} />
            <span>Новый адрес</span>
          </label>
        </div>
      )}
      {f.endpointId === NEW && (
        <input className={`setup-wizard-input${bad('base')}`} type="text"
               autoComplete="off" spellCheck={false} disabled={off}
               placeholder="https://api.example.com/v1"
               value={f.base} onChange={(e) => f.setBase(e.target.value)} />
      )}
      {f.endpoint && !f.endpoint.current && (confirmForget ? (
        <div className="setup-wizard-cloud-confirm">
          Адрес и его ключ будут удалены из приложения.{' '}
          <button type="button" className={linkClass} disabled={off} onClick={forget}>
            Удалить
          </button>{' '}
          <button type="button" className={linkClass} disabled={off}
                  onClick={() => setConfirmForget(false)}>
            Оставить
          </button>
        </div>
      ) : (
        <button type="button" className={linkClass} disabled={off}
                onClick={() => setConfirmForget(true)}>
          Удалить этот адрес
        </button>
      ))}

      <div className="setup-wizard-field-label">Ключ API</div>
      <input className={`setup-wizard-input${bad('key')}`} type="password"
             autoComplete="off" spellCheck={false} disabled={off}
             placeholder={keyHint}
             value={f.key} onChange={(e) => f.setKey(e.target.value)}
             onKeyDown={(e) => { if (e.key === 'Enter' && !f.models && f.canList) f.loadList() }} />

      <div className="setup-wizard-field-label">Модель</div>
      {f.models ? (
        <>
          {f.models.length > LONG_LIST && (
            <input className="setup-wizard-input" type="text"
                   autoComplete="off" spellCheck={false} disabled={off}
                   placeholder={`Поиск по названию — всего ${f.models.length}`}
                   value={f.query} onChange={(e) => f.setQuery(e.target.value)} />
          )}
          <div className="setup-wizard-cloud-list">
            {f.shown.map((id) => (
              <button type="button" key={id} disabled={off}
                      className={`setup-wizard-cloud-list-item${id === f.selected ? ' is-selected' : ''}`}
                      onClick={() => f.pickModel(id)}>
                {id}
                {f.recommended[id] && (
                  <span className="setup-wizard-cloud-list-hint">{f.recommended[id].hint}</span>
                )}
              </button>
            ))}
            {f.shown.length === 0 && (
              <div className="setup-wizard-cloud-list-empty">Таких названий в списке нет.</div>
            )}
          </div>
          {!f.manual && (
            <button type="button" className={linkClass} disabled={off}
                    onClick={() => f.pickModel(OTHER)}>
              Ввести название вручную
            </button>
          )}
        </>
      ) : (
        <>
          <button type="button" className={linkClass}
                  disabled={off || !f.canList} onClick={f.loadList}>
            {f.listBusy ? 'Запрашиваю список моделей…' : 'Показать модели по этому адресу'}
          </button>
          {f.listNote && <div className="setup-wizard-cloud-confirm">{f.listNote}</div>}
        </>
      )}
      {f.manual && (
        <input className={`setup-wizard-input setup-wizard-cloud-name${bad('model')}`} type="text"
               autoComplete="off" spellCheck={false} disabled={off}
               placeholder="Название модели — как у провайдера"
               value={f.model} onChange={(e) => f.typeModel(e.target.value)} />
      )}

      <p className="setup-wizard-text setup-wizard-cloud-note">
        Переписка, память персонажа и картинки из чата будут уходить провайдеру по
        этому адресу; оплата — по его тарифам. Ключ хранится в переменных окружения
        вашей учётной записи Windows: в настройки, сохранения персонажей и журналы
        он не попадает.
      </p>
      {err && <div className="setup-wizard-cloud-error">{err.text}</div>}
    </div>
  )
}
