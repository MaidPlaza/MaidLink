import React, { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { useSetting } from '@/lib/settings'
import Dropdown from './Dropdown'
import ContextWindow from './ContextWindow'
import { REASONING_MODE_OPTIONS } from './modelOptions'
import { fmtK, fmtTok } from './modelFormat'
import { useCloudForm, NEW, OTHER, LONG_LIST } from '../cloud/useCloudForm'

const VISION_OPTIONS = [
  { value: '', label: 'Авто' },
  { value: 'on', label: 'Понимает' },
  { value: 'off', label: 'Не понимает' },
]

const EFFORT_OPTIONS = [
  { value: '', label: 'Низкий' },
  { value: 'medium', label: 'Средний' },
  { value: 'high', label: 'Высокий' },
]
const EFFORT_GROUPS = [
  { group: 'session', label: 'Ответ' },
  { group: 'reflection', label: 'Рефлексия' },
  { group: 'other', label: 'Остальное' },
]
const NO_EFFORT = { session: '', reflection: '', other: '' }

const THINK_OPTIONS = [
  { value: '', label: 'Как задумано' },
  { value: 'on', label: 'Всегда с рассуждениями' },
  { value: 'off', label: 'Всегда без рассуждений' },
]

const same = (a, b) => String(a || '').toLowerCase() === String(b || '').toLowerCase()

export function cloudConnection(info) {
  const connected = !!(info && info.base && info.model_id)
  const entry = connected ? (info.endpoints || []).find((e) => same(e.base, info.base)) : null
  return {
    connected,
    name: connected ? info.model_id : '',
    host: (entry && entry.label) || (info && info.provider) || '',
  }
}

function CloudWindow({ syncKey, onChanged }) {
  const [model, setModel] = useState(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')

  useEffect(() => {
    let cancelled = false
    api.models()
      .then((r) => {
        if (cancelled) return
        const cur = ((r && r.models) || []).find((m) => m.key === r.current && m.cloud)
        setModel(cur || null)
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [syncKey])

  async function commit(step) {
    if (busy || !model) return false
    setBusy(true)
    try {
      const r = await api.setModelCtx(step.ctx, model.key)
      if (r && r.ok) {
        setModel((m) => (m ? { ...m, ctx_current: r.ctx } : m))
        setNote(`Окно ${fmtK(r.ctx)} · память диалога ≈${fmtTok(r.hist)} ток. `
          + 'Применится на следующем сообщении.')
        if (onChanged) onChanged()
        return true
      }
      setNote(`Не удалось: ${(r && r.error) || 'ошибка'}`)
    } catch {
      setNote('Не удалось поменять окно контекста.')
    } finally {
      setBusy(false)
    }
    return false
  }

  if (!model || (model.ctx_steps || []).length < 2) return null
  return (
    <div className="model-group">
      <div className="model-group-title">Память диалога</div>
      <ContextWindow steps={model.ctx_steps} current={model.ctx_current}
        disabled={busy} onCommit={commit} />
      <div className="model-settings-note">
        {note || 'Сколько переписки модель видит при каждом ответе. Больше окно — дороже ответ.'}
      </div>
    </div>
  )
}

function CloudReasoning({ info, onChanged }) {
  const [mode, setMode] = useSetting('llm.reasoning_mode')
  const [think, setThink] = useState(info.service_thinking || '')
  const [effort, setEffort] = useState({ ...NO_EFFORT, ...(info.effort || {}) })
  const [error, setError] = useState('')

  const sig = [info.service_thinking || '',
    ...EFFORT_GROUPS.map((g) => (info.effort && info.effort[g.group]) || '')].join('|')
  useEffect(() => {
    setThink(info.service_thinking || '')
    setEffort({ ...NO_EFFORT, ...(info.effort || {}) })
  }, [sig])

  async function apply(patch, rollback) {
    setError('')
    const r = await api.cloudOptions(patch).catch(() => null)
    if (!r || !r.ok) {
      rollback()
      setError((r && r.error) || 'Не удалось сохранить — нет связи с приложением.')
      return
    }
    if (onChanged) onChanged()
  }

  function changeThink(value) {
    const prev = think
    setThink(value)
    apply({ service_thinking: value }, () => setThink(prev))
  }

  function changeEffort(group, value) {
    const prev = effort
    setEffort({ ...effort, [group]: value })
    apply({ effort: { [group]: value } }, () => setEffort(prev))
  }

  const raised = Object.values(effort).some((v) => v && v !== 'low')
  return (
    <div className="model-group">
      <div className="model-group-title">Рассуждения</div>
      <div className="model-details-row">
        <span className="model-details-label">Ответ персонажа</span>
        <Dropdown value={mode} options={REASONING_MODE_OPTIONS} onChange={setMode}
                  className="model-details-dropdown" />
      </div>
      <div className="model-details-row model-details-group">
        <span className="model-details-label">
          Служебные запросы
          <span className="model-row-hint">рефлексия, поиск по памяти и другое</span>
        </span>
        <Dropdown value={think} options={THINK_OPTIONS} onChange={changeThink}
                  className="model-details-dropdown" />
      </div>
      {think !== '' && (
        <div className="model-settings-note">
          {think === 'on'
            ? 'Для провайдеров, которые без рассуждений не отвечают. Служебные запросы '
              + 'станут дольше и дороже. Для такого провайдера и ответу персонажа '
              + 'выберите режим с размышлениями.'
            : 'Служебные запросы пойдут без рассуждений: быстрее и дешевле, но, '
              + 'возможно, менее точно.'}
        </div>
      )}
      <div className="model-details-group">
        <span className="model-details-label">Уровень рассуждений</span>
        <div className="model-cloud-effort">
          {EFFORT_GROUPS.map((g) => (
            <div className="model-cloud-effort-cell" key={g.group}>
              <span className="model-cloud-effort-caption">{g.label}</span>
              <Dropdown value={effort[g.group] === 'low' ? '' : effort[g.group]}
                        options={EFFORT_OPTIONS}
                        onChange={(v) => changeEffort(g.group, v)} />
            </div>
          ))}
        </div>
      </div>
      <div className="model-settings-note">
        Уровень действует там, где рассуждения включены.
        {raised && ' Выше уровень — обдуманнее, но дольше и дороже. Средний и высокий '
          + 'принимает не каждый провайдер: если ответы перестанут приходить, верните низкий.'}
      </div>
      {error && <div className="model-settings-error">{error}</div>}
    </div>
  )
}

export default function CloudModelSettings({ info, live, onChanged }) {
  const conn = cloudConnection(info)
  const [editing, setEditing] = useState(!conn.connected)
  const [confirmForget, setConfirmForget] = useState(false)
  const [enabling, setEnabling] = useState(false)
  const [note, setNote] = useState('')
  const [enableError, setEnableError] = useState('')
  const formOpen = editing || !conn.connected
  const f = useCloudForm(info, { active: formOpen })

  async function changed() {
    if (onChanged) await onChanged()
  }

  async function connect() {
    const keep = conn.connected && same(f.effectiveBase, info.base)
      && same(f.effectiveModel, info.model_id)
    const r = await f.submit(keep
      ? { service_thinking: info.service_thinking || '', effort: info.effort }
      : undefined)
    if (!r) return
    setEditing(false)
    setConfirmForget(false)
    setEnableError('')
    setNote(r.warning
      || `Подключено: ${r.label || f.effectiveModel}. Применится на следующем сообщении.`)
    await changed()
  }

  async function enable() {
    if (enabling) return
    setEnabling(true)
    setEnableError('')
    setNote('')
    const r = await api.cloudConnect({
      base: info.base, model: info.model_id, profile: info.profile || '',
      vision: info.vision || '', service_thinking: info.service_thinking || '',
      effort: info.effort,
    }).catch(() => null)
    setEnabling(false)
    if (!r || !r.ok) {
      setEnableError((r && r.error) || 'Не удалось включить — нет связи с приложением.')
      if (r && r.field) setEditing(true)
      return
    }
    setNote(r.warning
      || `Включено: ${r.label || info.model_id}. Применится на следующем сообщении.`)
    await changed()
  }

  function closeForm() {
    f.reset()
    setEditing(false)
    setConfirmForget(false)
  }

  async function forget() {
    const ok = await f.forget()
    setConfirmForget(false)
    if (ok) await changed()
  }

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
  const labelOf = (value) => (f.profiles.find((p) => p.value === value) || {}).label
  const autoProfile = f.auto ? labelOf(f.auto.profile) : ''
  const profileOptions = [
    { value: '', label: autoProfile ? `Авто: ${autoProfile}` : 'Авто — по названию модели' },
    ...f.profiles,
  ]
  const shownProfile = f.profiles.find((p) => p.value === (f.profile || (f.auto && f.auto.profile)))
  const visionOptions = VISION_OPTIONS.map((o) => (o.value === '' && f.auto && !f.profile
    ? { ...o, label: `Авто: ${f.auto.vision ? 'понимает' : 'не понимает'}` } : o))
  const keyHint = f.keyStored ? 'сохранён — можно не вводить'
    : f.keyNeeded ? 'ключ для этого адреса' : 'этому адресу не нужен'

  const profileId = info.profile || (info.auto && info.auto.profile)
  const profile = (info.profiles || []).find((p) => p.value === profileId)
  const sees = live ? !!live.vision
    : info.vision === 'on' ? true : info.vision === 'off' ? false
      : !info.profile && info.auto ? info.auto.vision : null
  const meta = [
    conn.host,
    profile ? `профиль «${profile.label}»` : '',
    sees === null ? '' : sees ? 'понимает картинки' : 'без картинок',
    info.active && info.key_ok === false ? 'нет ключа' : '',
  ].filter(Boolean).join(' · ')
  const err = f.error ? f.error.text : enableError

  return (
    <div className="model-source-body">
      {conn.connected && !info.active && (
        <div className="model-source-banner">
          Сейчас отвечает модель на этом компьютере. Подключение сохранено:
          нажмите «Включить», и ответы пойдут через него.
        </div>
      )}
      {!conn.connected && (
        <div className="model-source-banner">
          Модель работает на сервере провайдера, видеокарта для неё не нужна.
          Понадобятся адрес API, совместимого с OpenAI, и ключ.
        </div>
      )}

      <div className="model-group">
        <div className="model-group-title">Подключение</div>
        {!formOpen ? (
          <div className="model-cloud-summary">
            <div className="model-cloud-summary-text">
              <div className="model-cloud-summary-name" title={conn.name}>{conn.name}</div>
              <div className="model-cloud-summary-meta" title={info.base}>{meta}</div>
            </div>
            <div className="model-cloud-summary-actions">
              {!info.active && (
                <button className="settings-protection-button" disabled={enabling} onClick={enable}>
                  {enabling ? 'Проверяю…' : 'Включить'}
                </button>
              )}
              <button className="settings-protection-button settings-secondary-button" disabled={enabling}
                      onClick={() => { setNote(''); setEnableError(''); setEditing(true) }}>
                Изменить
              </button>
            </div>
          </div>
        ) : (
          <>
            {f.endpoints.length > 0 && (
              <div className="model-details-row">
                <span className="model-details-label">Адрес</span>
                <span className="settings-protection-actions">
                  {f.endpoint && !f.endpoint.current && !confirmForget && (
                    <button className="settings-protection-button settings-secondary-button" disabled={f.busy}
                            onClick={() => setConfirmForget(true)}>
                      Удалить
                    </button>
                  )}
                  <Dropdown value={f.endpointId} options={endpointOptions}
                            onChange={(v) => { setConfirmForget(false); f.chooseEndpoint(v) }}
                            className="model-details-dropdown" />
                </span>
              </div>
            )}
            {confirmForget && f.endpoint && (
              <div className="model-details-row model-details-group">
                <span className="model-details-label">
                  Адрес {f.endpoint.label} и его ключ будут удалены из приложения.
                </span>
                <span className="settings-protection-actions">
                  <button className="settings-protection-button" disabled={f.busy} onClick={forget}>
                    Удалить
                  </button>
                  <button className="settings-protection-button settings-secondary-button" disabled={f.busy}
                          onClick={() => setConfirmForget(false)}>
                    Оставить
                  </button>
                </span>
              </div>
            )}
            {f.endpointId === NEW && (
              <div className="model-details-row model-details-group">
                <span className="model-details-label">Адрес API</span>
                <input className="settings-protection-input settings-cloud-wide" type="text"
                       autoComplete="off" spellCheck={false}
                       placeholder="https://api.example.com/v1"
                       value={f.base} disabled={f.busy}
                       onChange={(e) => f.setBase(e.target.value)} />
              </div>
            )}
            <div className="model-details-row model-details-group">
              <span className="model-details-label">Ключ API</span>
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
            <div className="model-details-row model-details-group">
              <span className="model-details-label">Модель</span>
              {f.models ? (
                <Dropdown value={f.manual ? OTHER : f.selected} options={modelOptions}
                          onChange={(id) => { if (id) f.pickModel(id) }}
                          className="model-details-dropdown" />
              ) : (
                <button className="settings-protection-button settings-secondary-button"
                        disabled={!f.canList || f.busy} onClick={f.loadList}>
                  {f.listBusy ? 'Запрашиваю список…' : 'Показать модели'}
                </button>
              )}
            </div>
            {f.models && f.models.length > LONG_LIST && (
              <div className="model-details-row model-details-group">
                <span className="model-details-label">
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
              <div className="model-details-row model-details-group">
                <span className="model-details-label">Название модели</span>
                <input className="settings-protection-input settings-cloud-wide" type="text"
                       autoComplete="off" spellCheck={false}
                       placeholder="как у провайдера"
                       value={f.model} disabled={f.busy}
                       onChange={(e) => f.typeModel(e.target.value)} />
              </div>
            )}
            {!f.models && f.listNote && (
              <div className="model-settings-note">{f.listNote}</div>
            )}
            {advice && <div className="model-settings-note">{advice.hint}</div>}
            <div className="model-details-row model-details-group">
              <span className="model-details-label">
                Профиль
                <span className="model-row-hint">какие инструменты дать этой модели</span>
              </span>
              <Dropdown value={f.profile} options={profileOptions}
                        onChange={f.setProfile} className="model-details-dropdown" />
            </div>
            {shownProfile && shownProfile.hint && (
              <div className="model-settings-note">{shownProfile.hint}</div>
            )}
            <div className="model-details-row model-details-group">
              <span className="model-details-label">Картинки</span>
              <Dropdown value={f.vision} options={visionOptions}
                        onChange={f.setVision} className="model-details-dropdown" />
            </div>
            <div className="model-cloud-actions">
              {conn.connected && (
                <button className="settings-protection-button settings-secondary-button" disabled={f.busy}
                        onClick={closeForm}>
                  Отмена
                </button>
              )}
              <button className="settings-protection-button" onClick={connect}
                      disabled={!f.canSubmit}>
                {f.busy ? 'Проверяю…' : 'Подключить'}
              </button>
            </div>
          </>
        )}
        {err && <div className="model-settings-error">{err}</div>}
        {!formOpen && note && <div className="model-settings-note">{note}</div>}
      </div>

      {info.active && !formOpen && (
        <>
          <CloudWindow syncKey={`${info.base}|${info.model_id}`} onChanged={onChanged} />
          <CloudReasoning info={info} onChanged={onChanged} />
        </>
      )}

      <div className="model-settings-note model-cloud-privacy">
        Переписка, память персонажа и картинки из чата уходят провайдеру по
        адресу подключения; оплата — по его тарифам.
      </div>
    </div>
  )
}
