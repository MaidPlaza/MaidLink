import React, { useState, useEffect, useRef } from 'react'
import { api } from '@/lib/api'
import { useSetting, hydrateBackendSettings } from '@/lib/settings'
import Dropdown from './Dropdown'
import ContextWindow from './ContextWindow'
import { REASONING_MODE_OPTIONS, REASONING_MODE_SHORT } from './modelOptions'
import { fmtK, fmtTok, fmtGB, fmtGiB, shortModel } from './modelFormat'

const FIT_ICON = { full: '✓', partial: '◐', poor: '▽', none: '✕' }

function SpeedDots({ value }) {
  const v = Math.max(0, Math.min(4, Number(value) || 0))
  return (
    <span className="model-preset-speed-dots" title={`${v} из 4`}>
      {[1, 2, 3, 4].map((i) => <i key={i} className={i <= v ? 'on' : ''} />)}
    </span>
  )
}

function PresetDownload({ p, onDownload }) {
  const dl = p.download
  const active = dl && dl.status === 'downloading'
  const failed = dl && dl.status === 'error'
  const pct = active && dl.total > 0 ? Math.min(100, Math.floor((dl.downloaded / dl.total) * 100)) : 0
  if (!p.downloadable) {
    return <div className="model-preset-fit fit-missing">Файл модели не найден</div>
  }
  return (
    <div className="model-preset-download" onClick={(e) => e.stopPropagation()}>
      {active ? (
        <>
          <div className="model-preset-line">{pct}% · {fmtGB(dl.downloaded)} / {fmtGB(dl.total)}</div>
          <div className="model-download-bar"><div style={{ width: `${pct}%` }} /></div>
        </>
      ) : (
        <>
          <div className="model-preset-fit fit-missing">Не скачана · {fmtGB(p.download_size)}</div>
          <button type="button" className="model-download-button" onClick={() => onDownload(p.model)}>
            {failed ? 'Повторить' : 'Скачать'}
          </button>
          {failed && (
            <div className="model-download-error">
              {dl.error || 'Загрузка не удалась.'} Докачка продолжится с места обрыва.
            </div>
          )}
        </>
      )}
    </div>
  )
}

function PresetCard({ p, active, busy, cloudLive, onChoose, onDownload }) {
  const [mode] = useSetting('llm.reasoning_mode')
  const hasModel = !!p.model
  const info = hasModel ? p : p.current
  const unavailable = hasModel && !p.available
  const cls = ['model-preset', active ? 'is-active' : '', unavailable ? 'is-unavailable' : '', busy ? 'is-busy' : '']
    .filter(Boolean).join(' ')
  const curMode = hasModel ? p.reasoning_mode : String(mode || info?.reasoning_mode || '')
  return (
    <div className={cls} role="button" tabIndex={0}
      onClick={() => onChoose(p)}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onChoose(p) } }}
    >
      <div className="model-preset-title">
        <span className="model-preset-dot" />
        <span>{p.label}</span>
        {info && info.experimental && <span className="model-preset-badge">эксперимент</span>}
      </div>
      <div className="model-preset-summary">{p.summary}</div>
      {info && (
        <>
          <div className="model-preset-line" title={info.model_label}>
            {hasModel || cloudLive ? '' : 'Сейчас: '}<b>{shortModel(info.model_label)}</b>
            {hasModel ? '' : ` · ${fmtK(info.ctx)}`}
            {curMode ? ` · ${REASONING_MODE_SHORT[curMode] || curMode}` : ''}
            {info.vision ? ' · vision' : ''}
          </div>
          <div className="model-preset-line">
            Видеопамять ~{fmtGiB(info.need_mib)}{hasModel ? ` · окно ${fmtK(info.ctx)}` : ''}
          </div>
          {hasModel && (
            <div className="model-preset-line model-preset-speed">
              Скорость <SpeedDots value={p.speed} />
            </div>
          )}
          {unavailable
            ? <PresetDownload p={p} onDownload={onDownload} />
            : (
              <div className={`model-preset-fit fit-${info.fit}`} title={`~${fmtGiB(info.need_mib)} нужно`}>
                {FIT_ICON[info.fit] || ''} {info.note}
              </div>
            )}
        </>
      )}
    </div>
  )
}

function VramReserve({ onChanged }) {
  const [value, setValue] = useSetting('llm.vram_free_mib')
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  const shown = Number(value) || 0

  function change(next) {
    setValue(next)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => { if (onChanged) onChanged() }, 600)
  }

  return (
    <div className="model-group">
      <div className="model-group-title">Видеопамять</div>
      <div className="model-details-row">
        <span className="model-details-label">Оставлять свободной после загрузки, МиБ</span>
        <div className="settings-range">
          <input type="range" min={0} max={4096} step={256} value={shown}
            onChange={(e) => change(e.target.value)}
            className="settings-range-input" />
          <span className="settings-range-value">{shown}</span>
        </div>
      </div>
      <div className="model-settings-note">
        Запас для других программ. Чем он больше, тем меньше модели поместится
        в видеопамять — остальное уйдёт в оперативную, и ответы станут медленнее.
      </div>
    </div>
  )
}

export default function LocalModelSettings({ data, cloudLive, syncKey, onChanged }) {
  const [current, setCurrent] = useState(data.current || 'custom')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { setCurrent(data.current || 'custom') }, [data.current])

  async function choosePreset(p) {
    if (!p || busy) return
    if (p.model && !p.available) {
      setNote(p.downloadable
        ? 'Модель пресета не скачана — нажмите «Скачать» на панельке.'
        : 'Файл модели этого пресета не найден.')
      return
    }
    if (p.key === current && !cloudLive) return
    setBusy(true)
    const prev = current
    if (!cloudLive) setCurrent(p.key)
    setNote(p.model || cloudLive ? 'Применяю — модель загрузится на следующем сообщении…' : '')
    try {
      const r = await api.applyModelPreset(p.key)
      if (r && r.error) {
        setNote(`Не удалось: ${r.error}`)
        setCurrent(prev)
      } else {
        setCurrent((r && r.current) || p.key)
        const label = (r && r.label) || p.label
        if (p.model || (r && r.restart)) {
          setNote(`${label}: ${(r && r.model_label) || ''}. `
            + (r && r.restart ? 'Загрузится на следующем сообщении.' : 'Уже активна.'))
        } else {
          setNote('Пользовательский режим — настройте модель ниже.')
        }
        hydrateBackendSettings(1, 0)
      }
      if (onChanged) await onChanged()
    } catch {
      setNote('Не удалось применить пресет.')
      setCurrent(prev)
    } finally {
      setBusy(false)
    }
  }

  async function startDownload(modelKey) {
    setNote('')
    try {
      const r = await api.downloadModel(modelKey)
      if (r && r.error) { setNote(`Не удалось: ${r.error}`); return }
      if (onChanged) await onChanged()
    } catch {
      setNote('Не удалось начать загрузку.')
    }
  }

  const machine = data.machine
  return (
    <div className="model-source-body">
      {cloudLive && (
        <div className="model-source-banner">
          Сейчас отвечает облачная модель. Выберите вариант ниже, и ответы
          снова пойдут с этого компьютера.
        </div>
      )}
      <div className="model-presets">
        {data.presets.map((p) => (
          <PresetCard key={p.key} p={p} active={!cloudLive && p.key === current} busy={busy}
            cloudLive={cloudLive} onChoose={choosePreset} onDownload={startDownload} />
        ))}
      </div>
      {machine && (
        <div className="model-presets-machine">
          {machine.gpu_available
            ? `${machine.gpu} · ${fmtGiB(machine.vram_mib)} видеопамяти`
            : 'Видеокарта NVIDIA не найдена'}
          {machine.ram_mib > 0 ? ` · ${fmtGiB(machine.ram_mib)} оперативной` : ''}
          {' · оценка ±1 ГБ'}
        </div>
      )}
      {note && <div className="model-settings-note">{note}</div>}
      {current === 'custom' && !cloudLive && (
        <ModelDetails onChanged={onChanged} syncKey={syncKey} />
      )}
      <VramReserve onChanged={onChanged} />
    </div>
  )
}

function ModelDetails({ onChanged, syncKey = '' }) {
  const [models, setModels] = useState([])
  const [current, setCurrent] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [mode, setMode] = useSetting('llm.reasoning_mode')

  async function load() {
    try {
      const r = await api.models()
      if (r && Array.isArray(r.models) && r.models.length) {
        setModels(r.models.filter((m) => !m.cloud))
        setCurrent(r.current || '')
        return true
      }
    } catch {
    }
    return false
  }

  const downloadingNow = models.some(
    (m) => m.download && m.download.status === 'downloading')
  useEffect(() => {
    if (!downloadingNow) return
    const t = setInterval(() => { load() }, 1500)
    return () => clearInterval(t)
  }, [downloadingNow])

  async function startDownload(key) {
    setNote('')
    try {
      const r = await api.downloadModel(key)
      if (r && r.error) { setNote(`Не удалось: ${r.error}`); return }
      await load()
    } catch {
      setNote('Не удалось начать загрузку.')
    }
  }

  useEffect(() => {
    let cancelled = false
    let attempt = 0
    async function tick() {
      if (cancelled) return
      const ok = await load()
      if (cancelled) return
      if (ok) { setLoaded(true); return }
      if (++attempt >= 30) { setLoaded(true); return }
      setTimeout(tick, 2000)
    }
    tick()
    return () => { cancelled = true }
  }, [])

  const syncedRef = useRef(syncKey)
  useEffect(() => {
    if (syncedRef.current === syncKey) return
    syncedRef.current = syncKey
    load()
  }, [syncKey])

  async function manualRetry() {
    setNote('')
    setLoaded(false)
    await load()
    setLoaded(true)
  }

  async function switchTo(choice) {
    if (!choice || choice === current || busy) return
    const m = models.find((x) => x.key === choice)
    if (m && !m.available) {
      setNote(m.downloadable
        ? 'Модель не скачана — нажмите «Скачать» ниже.'
        : 'Файл этой модели не скачан.')
      return
    }
    setBusy(true)
    setCurrent(choice)
    setNote('Переключаю модель — загрузится на следующем сообщении…')
    try {
      const r = await api.switchModel(choice)
      if (r && r.error) {
        setNote(`Не удалось: ${r.error}`)
        await load()
      } else {
        setNote(`Активна: ${(r && r.label) || choice}. Загрузится на следующем сообщении.`)
        if (onChanged) onChanged()
      }
    } catch {
      setNote('Не удалось переключить модель.')
      await load()
    } finally {
      setBusy(false)
    }
  }

  async function commitCtx(step) {
    if (busy) return false
    setBusy(true)
    setNote(`Окно ${fmtK(step.ctx)} — применится на следующем сообщении…`)
    try {
      const r = await api.setModelCtx(step.ctx)
      if (r && r.ok) {
        setModels((prev) => prev.map((x) =>
          x.key === current ? { ...x, ctx_current: r.ctx } : x))
        setNote(`Окно ${fmtK(r.ctx)} · память диалога ≈${fmtTok(r.hist)} ток. `
          + 'Применится на следующем сообщении.')
        if (onChanged) onChanged()
        return true
      }
      setNote(`Не удалось: ${(r && r.error) || 'ошибка'}`)
      await load()
    } catch {
      setNote('Не удалось поменять окно контекста.')
      await load()
    } finally {
      setBusy(false)
    }
    return false
  }

  const options = models.map((m) => ({
    value: m.key,
    label: m.available ? m.label
      : `${m.label} — ${m.downloadable ? 'не скачана' : 'нет файла'}`,
  }))
  const model = models.find((m) => m.key === current)
  const toDownload = models.filter((m) => !m.available && m.downloadable)

  return (
    <div className="model-details">
      <div className="model-details-row">
        <span className="model-details-label">Модель</span>
        <Dropdown
          value={current}
          options={options}
          onChange={switchTo}
          className="model-details-dropdown"
        />
      </div>
      <ContextWindow steps={model?.ctx_steps} current={model?.ctx_current}
        disabled={busy} onCommit={commitCtx} />
      <div className="model-details-row model-details-group">
        <span className="model-details-label">Режим рассуждений</span>
        <Dropdown
          value={mode}
          options={REASONING_MODE_OPTIONS}
          onChange={setMode}
          className="model-details-dropdown"
        />
      </div>
      {toDownload.length > 0 && (
        <div className="model-details-downloads">
          {toDownload.map((m) => {
            const dl = m.download
            const active = dl && dl.status === 'downloading'
            const failed = dl && dl.status === 'error'
            const pct = active && dl.total > 0
              ? Math.min(100, Math.floor((dl.downloaded / dl.total) * 100)) : 0
            return (
              <div key={m.key}>
                <div className="model-details-row">
                  <span className="model-details-label model-details-download-label">{m.label}</span>
                  {active ? (
                    <span className="model-details-label model-details-download-progress">
                      {pct}% · {fmtGB(dl.downloaded)} / {fmtGB(dl.total)}
                    </span>
                  ) : (
                    <button onClick={() => startDownload(m.key)} className="model-download-button">
                      {failed ? 'Повторить' : 'Скачать'} {fmtGB(m.download_size)}
                    </button>
                  )}
                </div>
                {active && (
                  <div className="model-download-bar model-details-download-bar">
                    <div style={{ width: `${pct}%` }} />
                  </div>
                )}
                {failed && (
                  <div className="model-download-error model-details-download-error">
                    {dl.error || 'Загрузка не удалась.'} Докачка продолжится с места обрыва.
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      {!loaded && models.length === 0 && (
        <div className="model-settings-note">Загрузка списка моделей…</div>
      )}
      {loaded && models.length === 0 && (
        <div className="model-settings-error">
          Список моделей не получен.{' '}
          <span onClick={manualRetry} className="model-settings-retry">
            Повторить
          </span>
          {' '}— или перезапустите приложение.
        </div>
      )}
      {note && <div className="model-settings-note">{note}</div>}
    </div>
  )
}
