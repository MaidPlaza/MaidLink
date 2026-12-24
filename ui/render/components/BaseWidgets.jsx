import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  counterStep, counterTitle, lastTimerSeconds, playVideo, takeFreshCounter, timerAdd, timerAgain,
  timerStart,
} from '@/lib/baseWidgets'
import { parseMarkdown } from '@/lib/markdown'
import { resolveUrl } from '@/lib/url'
import MarkdownView from './MarkdownView'
import { useFocusWhenShown } from './useFocusWhenShown'

function shown(value) {
  return value < 0 ? `−${Math.abs(value)}` : String(value)
}

export function CounterWidget({ counter, limits }) {
  const [editing, setEditing] = useState(() => takeFreshCounter(counter.id))
  const [draft, setDraft] = useState(counter.title)
  const editRef = useRef(null)
  const min = limits?.min ?? -999999
  const max = limits?.max ?? 999999

  useFocusWhenShown(editRef, editing)

  function startEdit() {
    setDraft(counter.title)
    setEditing(true)
  }

  function commit() {
    setEditing(false)
    const title = draft.replace(/\s+/g, ' ').trim()
    if (title !== counter.title) counterTitle(counter.id, title)
  }

  function onKeyDown(e) {
    if (e.key === 'Enter') { e.preventDefault(); commit() }
    else if (e.key === 'Escape') { e.preventDefault(); setEditing(false) }
  }

  const text = shown(counter.value)
  return (
    <div className="widget-counter">
      {editing ? (
        <textarea ref={editRef} className="widget-counter-title-edit" rows={2}
          value={draft} maxLength={limits?.title || 80} placeholder="Что считаем?"
          onChange={(e) => setDraft(e.target.value)} onBlur={commit} onKeyDown={onKeyDown} />
      ) : (
        <button type="button" title="Изменить заголовок" onClick={startEdit}
          className={`widget-counter-title${counter.title ? '' : ' is-empty'}`}>
          {counter.title || 'Что считаем?'}
        </button>
      )}
      <div className="widget-counter-row no-select">
        <button type="button" className="widget-counter-step" aria-label="Убавить 1" title="−1"
          disabled={counter.value <= min} onClick={() => counterStep(counter.id, -1)}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8" /></svg>
        </button>
        <span className={`widget-counter-value${text.length > 5 ? ' is-long' : ''}`} aria-live="polite">
          {text}
        </span>
        <button type="button" className="widget-counter-step" aria-label="Прибавить 1" title="+1"
          disabled={counter.value >= max} onClick={() => counterStep(counter.id, 1)}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8M6 2v8" /></svg>
        </button>
      </div>
    </div>
  )
}

export function ImageWidget({ image, ratio, onRatio }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => { setFailed(false) }, [image.path, image.v])

  if (image.missing || failed) {
    return (
      <div className="widget-image-missing chat-addon-panel">
        <div className="chat-addon-panel-text">Файла «{image.path}» в комнате уже нет.</div>
      </div>
    )
  }
  const src = resolveUrl(`/api/widgets/base/image?path=${encodeURIComponent(image.path)}`
    + `&v=${encodeURIComponent(image.v || '')}`)
  return (
    <div className="widget-image">
      <div className="widget-image-sizer" style={{ aspectRatio: String(ratio || 4 / 3) }} />
      <img className="widget-image-picture" src={src} alt={image.path} title={image.path}
        draggable={false} onError={() => { setFailed(true); onRatio(0) }}
        onLoad={(e) => {
          const { naturalWidth: w, naturalHeight: h } = e.currentTarget
          if (w > 0 && h > 0) onRatio(w / h)
        }} />
    </div>
  )
}

export function NoteWidget({ note }) {
  const blocks = useMemo(() => parseMarkdown(note.text), [note.text])
  const ref = useRef(null)
  const seen = useRef(note.text)
  useLayoutEffect(() => {
    const before = seen.current
    seen.current = note.text
    const el = ref.current
    if (el && note.text.length > before.length && note.text.startsWith(before)) {
      el.scrollTop = el.scrollHeight
    }
  }, [note.text])

  return (
    <div ref={ref} className="widget-note">
      {blocks.length
        ? <MarkdownView blocks={blocks} />
        : <p className="widget-note-empty">Заметка пуста.</p>}
    </div>
  )
}

function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds))
  const two = (n) => String(n).padStart(2, '0')
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  return h > 0 ? `${h}:${two(m)}:${two(s % 60)}` : `${two(m)}:${two(s % 60)}`
}

function ago(seconds) {
  const minutes = Math.floor(seconds / 60)
  if (minutes < 1) return ''
  if (minutes < 60) return `${minutes} мин назад`
  return `${Math.floor(minutes / 60)} ч назад`
}

export function TimerWidget({ timer }) {
  const leftNow = () => Math.ceil(timer.fire_at - Date.now() / 1000)
  const [left, setLeft] = useState(leftNow)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  const over = timer.done || left <= 0

  useEffect(() => {
    setLeft(leftNow())
    const t = setInterval(() => setLeft(leftNow()), over ? 10000 : 250)
    return () => clearInterval(t)
  }, [timer.fire_at, over])

  async function again() {
    setBusy(true)
    const failed = await timerAgain(timer.id)
    if (!alive.current) return
    setBusy(false)
    setError(failed || '')
  }

  const text = clock(over ? 0 : left)
  const part = over ? 1 : Math.min(1, Math.max(0, 1 - left / Math.max(1, timer.total)))
  const since = over ? ago(-left) : ''
  return (
    <div className={`widget-timer chat-addon-panel${over ? ' is-over' : ''}`}>
      {timer.label && <div className="widget-timer-label" title={timer.label}>{timer.label}</div>}
      <div className={`widget-timer-time no-select${text.length > 5 ? ' is-long' : ''}`} role="timer">
        {text}
      </div>
      <div className="widget-timer-bar" aria-hidden="true">
        <div className="widget-timer-bar-fill" style={{ width: `${part * 100}%` }} />
      </div>
      {over && (
        <div className="widget-timer-note">{since ? `Время вышло ${since}` : 'Время вышло'}</div>
      )}
      {error && <div className="chat-addon-panel-note is-error">{error}</div>}
      <div className="widget-timer-row no-select">
        {over ? (
          <button type="button" className="chat-addon-panel-button" disabled={busy}
            title="Запустить этот таймер заново" onClick={again}>
            Ещё раз
          </button>
        ) : (
          <button type="button" className="chat-addon-panel-button"
            title="Добавить минуту" onClick={() => timerAdd(timer.id)}>
            +1 мин
          </button>
        )}
      </div>
    </div>
  )
}

function parseDuration(text) {
  const s = String(text || '').trim().replace(',', '.')
  if (/^\d+(\.\d+)?$/.test(s)) return Math.round(parseFloat(s) * 60)
  const m = /^(\d+):(\d{1,2})(?::(\d{1,2}))?$/.exec(s)
  if (!m) return null
  const [a, b] = [Number(m[1]), Number(m[2])]
  if (m[3] === undefined) return b > 59 ? null : a * 60 + b
  const c = Number(m[3])
  return b > 59 || c > 59 ? null : a * 3600 + b * 60 + c
}

export function TimerSetupWidget({ limits }) {
  const min = limits?.timer_min ?? 12
  const max = limits?.timer_max ?? 12 * 3600
  const [label, setLabel] = useState('')
  const [time, setTime] = useState(() => clock(Math.min(max, lastTimerSeconds())))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const timeRef = useRef(null)
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  useFocusWhenShown(timeRef, true)
  const seconds = parseDuration(time)

  function step(delta) {
    const now = seconds ?? lastTimerSeconds()
    const next = delta > 0 ? Math.floor(now / 60) * 60 + 60 : Math.ceil(now / 60) * 60 - 60
    setTime(clock(Math.max(Math.min(60, now), Math.min(max, next))))
    setError('')
  }

  function onTimeKey(e) {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return
    e.preventDefault()
    step(e.key === 'ArrowUp' ? 1 : -1)
  }

  async function submit(e) {
    e.preventDefault()
    if (busy) return
    if (seconds === null) {
      setError('Время — минутами («5») или с секундами («1:30»).')
      return
    }
    if (seconds < min || seconds > max) {
      setError(`Таймер ставится на время от ${min} с до ${Math.round(max / 3600)} ч.`)
      return
    }
    setTime(clock(seconds))
    setBusy(true)
    const failed = await timerStart(seconds, label.replace(/\s+/g, ' ').trim())
    if (!alive.current) return
    setBusy(false)
    setError(failed || '')
  }

  return (
    <form className="widget-timer widget-timer-setup chat-addon-panel" onSubmit={submit}>
      <input className="widget-timer-input" value={label} placeholder="О чём таймер?"
        aria-label="Метка таймера" maxLength={limits?.timer_label || 80} spellCheck={false}
        onChange={(e) => setLabel(e.target.value)} />
      <div className="widget-timer-set">
        <button type="button" className="widget-counter-step" tabIndex={-1}
          aria-label="Убавить минуту" title="−1 мин"
          disabled={seconds !== null && seconds <= 60} onClick={() => step(-1)}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8" /></svg>
        </button>
        <input ref={timeRef} className="widget-timer-input widget-timer-set-time" value={time}
          aria-label="Время таймера" title="Минуты («5») или минуты и секунды («1:30»)"
          inputMode="numeric" autoComplete="off" spellCheck={false} maxLength={8}
          onChange={(e) => { setTime(e.target.value); setError('') }}
          onBlur={() => { if (seconds !== null) setTime(clock(seconds)) }} onKeyDown={onTimeKey} />
        <button type="button" className="widget-counter-step" tabIndex={-1}
          aria-label="Прибавить минуту" title="+1 мин"
          disabled={seconds !== null && seconds >= max} onClick={() => step(1)}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8M6 2v8" /></svg>
        </button>
      </div>
      {error && <div className="chat-addon-panel-note is-error">{error}</div>}
      <div className="widget-timer-row no-select">
        <button type="submit" className="chat-addon-panel-button" disabled={busy}
          title="Запустить таймер">
          Старт
        </button>
      </div>
    </form>
  )
}

export const VIDEO_RATIO = 16 / 9
export function VideoWidget({ video }) {
  const [link, setLink] = useState('')
  const [bad, setBad] = useState(false)

  if (!video) {
    const submit = (e) => {
      e.preventDefault()
      setBad(!playVideo(link, { autoplay: true }))
    }
    return (
      <form className="widget-video-empty chat-addon-panel" onSubmit={submit}>
        <div className="chat-addon-panel-text">
          Видео нет. Вставьте ссылку на ролик YouTube или попросите персонажа включить видео.
        </div>
        <input className="widget-video-input" value={link} placeholder="Ссылка на YouTube"
          aria-label="Ссылка на ролик YouTube" spellCheck={false}
          onChange={(e) => { setLink(e.target.value); setBad(false) }} />
        {bad && <div className="chat-addon-panel-note is-error">Это не ссылка на ролик YouTube.</div>}
        <div className="chat-addon-panel-row">
          <button type="submit" className="chat-addon-panel-button" disabled={!link.trim()}>Открыть</button>
        </div>
      </form>
    )
  }
  return (
    <div className="widget-video">
      <div className="widget-video-sizer" style={{ aspectRatio: String(video.ratio || VIDEO_RATIO) }} />
      <iframe key={video.key} className="widget-video-frame" title="YouTube"
        src={`https://www.youtube-nocookie.com/embed/${video.id}${video.autoplay ? '?autoplay=1' : ''}`}
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen />
    </div>
  )
}
