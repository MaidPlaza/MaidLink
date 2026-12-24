import React, { useEffect, useRef, useState } from 'react'
import { noteFlushes, sharedSender, sharedTitle, takeFreshNote } from '@/lib/baseWidgets'
import { createNoteEditor } from '@/lib/noteEditor'
import { createNoteSync } from '@/lib/noteSync'
import { useFocusWhenShown } from './useFocusWhenShown'

const icon = (children) => <svg viewBox="0 0 16 16" aria-hidden="true">{children}</svg>
const LINES = <path d="M7 4h7M7 8h7M7 12h7" />
const ICONS = {
  task: icon(<><rect x="2.5" y="2.5" width="11" height="11" rx="2.5" /><path d="M5.2 8.2l2 2 3.8-4.4" /></>),
  bullet: icon(<><path d="M3 4h.01M3 8h.01M3 12h.01" className="is-dot" />{LINES}</>),
  ordered: icon(<><path d="M2.3 3.1l1.2-.8v4M2 10c.1-1.5 2.4-1.4 2.3 0-.1.9-2.2 2.1-2.3 2.9h2.5" />{LINES}</>),
  heading: icon(<path d="M4 3v10M12 3v10M4 8h8" />),
  strong: icon(<path d="M4.8 3h3.8a2.45 2.45 0 010 4.9H4.8zM4.8 7.9h4.4a2.55 2.55 0 010 5.1H4.8z" />),
  table: icon(<><rect x="2.5" y="3" width="11" height="10" rx="1.5" /><path d="M2.5 6.5h11M8 6.5V13" /></>),
  rowAdd: icon(<><rect x="2.5" y="2.5" width="11" height="4.5" rx="1" /><path d="M8 9.5v4M6 11.5h4" /></>),
  columnAdd: icon(<><rect x="2.5" y="2.5" width="4.5" height="11" rx="1" /><path d="M9.5 8h4M11.5 6v4" /></>),
  rowRemove: icon(<><rect x="2.5" y="2.5" width="11" height="4.5" rx="1" /><path d="M6 11.5h4" /></>),
  columnRemove: icon(<><rect x="2.5" y="2.5" width="4.5" height="11" rx="1" /><path d="M9.5 8h4" /></>),
  tableRemove: icon(<><rect x="2.5" y="3" width="11" height="10" rx="1.5" /><path d="M6 6l4 4M10 6l-4 4" /></>),
}
const TEXT_BUTTONS = [
  ['task', 'Дело с отметкой'], ['bullet', 'Список'], ['ordered', 'Нумерованный список'],
  ['heading', 'Заголовок'], ['strong', 'Жирный (Ctrl+B)'], ['table', 'Таблица'],
]
const TABLE_BUTTONS = [
  ['rowAdd', 'Добавить строку'], ['columnAdd', 'Добавить столбец'], ['strong', 'Жирный (Ctrl+B)'],
  ['rowRemove', 'Удалить строку'], ['columnRemove', 'Удалить столбец'], ['tableRemove', 'Удалить таблицу'],
]

const isOff = (name, at) => (name === 'heading' && (at.list || at.code)) || (name === 'rowRemove' && at.head)
  || (at.code && name !== 'table')

const sentence = (text) => text[0].toUpperCase() + text.slice(1) + (/[.!?…]$/.test(text) ? '' : '.')

export default function SharedNote({ note, limits }) {
  const [editing, setEditing] = useState(() => takeFreshNote(note.id))
  const [draft, setDraft] = useState(note.title)
  const [at, setAt] = useState({})
  const [problem, setProblem] = useState('')
  const [titleError, setTitleError] = useState('')
  const titleRef = useRef(null)
  const boxRef = useRef(null)
  const editorRef = useRef(null)
  const syncRef = useRef(null)
  const limit = limits?.note_text || 4000

  useFocusWhenShown(titleRef, editing)

  useEffect(() => {
    const box = boxRef.current
    const editor = createNoteEditor({
      mount: box,
      text: note.text,
      limit,
      hint: 'Напишите что-нибудь…',
      label: `Общая заметка «${note.title}»`,
      onChange: (now) => { setTitleError(''); syncRef.current?.changed(now) },
      onState: setAt,
      onBlur: () => { void syncRef.current?.flush() },
    })
    const sync = createNoteSync({
      text: note.text,
      rev: note.rev,
      read: editor.getText,
      send: sharedSender(note.id),
      onProblem: setProblem,
      show: (text) => {
        const before = editor.getText()
        editor.setText(text)
        if (!editor.hasFocus() && text.length > before.length && text.startsWith(before)) box.scrollTop = box.scrollHeight
      },
    })
    editorRef.current = editor
    syncRef.current = sync
    noteFlushes.set(note.id, sync.flush)
    window.addEventListener('pagehide', sync.flush)
    return () => {
      window.removeEventListener('pagehide', sync.flush)
      if (noteFlushes.get(note.id) === sync.flush) noteFlushes.delete(note.id)
      void sync.dispose()
      editor.destroy()
      editorRef.current = null
      syncRef.current = null
    }
  }, [note.id])

  useEffect(() => { syncRef.current?.remote({ text: note.text, rev: note.rev }) }, [note.text, note.rev])

  function startTitle() {
    setDraft(note.title)
    setTitleError('')
    setEditing(true)
  }

  async function commitTitle() {
    if (!editing) return
    setEditing(false)
    const title = draft.replace(/\s+/g, ' ').trim()
    if (!title || title === note.title) return
    setTitleError(await sharedTitle(note.id, title) || '')
  }

  function onTitleKey(e) {
    if (e.key === 'Enter') { e.preventDefault(); void commitTitle(); editorRef.current?.focus() }
    else if (e.key === 'Escape') { e.preventDefault(); setEditing(false) }
  }

  function onBoxDown(e) {
    const text = boxRef.current.firstElementChild
    if (e.target !== boxRef.current || !text || e.clientY <= text.getBoundingClientRect().bottom) return
    e.preventDefault()
    editorRef.current?.focus()
  }

  const message = titleError || (problem === 'offline'
    ? 'Нет связи: правка сохранится, когда связь вернётся.'
    : problem) || (at.full ? `Заметка заполнена: в ней не больше ${limit} знаков.` : '')
  return (
    <div className="widget-shared">
      {editing ? (
        <input ref={titleRef} className="widget-shared-title widget-shared-title-edit" value={draft}
          maxLength={limits?.title || 80} placeholder="Название заметки" aria-label="Название заметки"
          spellCheck={false} onChange={(e) => setDraft(e.target.value)}
          onBlur={() => { void commitTitle() }} onKeyDown={onTitleKey} />
      ) : (
        <button type="button" className="widget-shared-title" title="Изменить название" onClick={startTitle}>
          {note.title}
        </button>
      )}
      <div ref={boxRef} className="widget-note widget-shared-text" onMouseDown={onBoxDown} />
      {message && <div className="chat-addon-panel-note is-error widget-shared-message">{sentence(message)}</div>}
      <div className="widget-shared-bar no-select" role="toolbar" aria-label="Оформление"
        onMouseDown={(e) => e.preventDefault()}>
        {(at.table ? TABLE_BUTTONS : TEXT_BUTTONS).map(([name, label]) => (
          <button key={name} type="button" title={label} aria-label={label} aria-pressed={!!at[name]}
            tabIndex={-1} disabled={!!isOff(name, at)}
            className={`widget-shared-button${at[name] ? ' is-on' : ''}`}
            onClick={() => editorRef.current?.run(name)}>
            {ICONS[name]}
          </button>
        ))}
      </div>
    </div>
  )
}
