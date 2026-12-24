import React, { useEffect, useRef, useState } from 'react'
import {
  addonAssetUrl, answerAddonDialog, runAddonAction, showAddonDialog,
} from '@/lib/addonUi'

function Item({ item, addonId, onButton, onCell, busy }) {
  switch (item.type) {
    case 'text':
      return <div className="chat-addon-panel-text">{item.text}</div>
    case 'stat':
      return (
        <div className="chat-addon-panel-stat">
          <span className="chat-addon-panel-stat-label">{item.label}</span>
          <span className="chat-addon-panel-stat-value">{item.value}</span>
        </div>
      )
    case 'bar': {
      const pct = item.max > 0 ? Math.max(0, Math.min(100, (item.value / item.max) * 100)) : 0
      return (
        <div className="chat-addon-panel-bar">
          {item.label && <span className="chat-addon-panel-bar-label">{item.label}</span>}
          <span className="chat-addon-panel-bar-track">
            <span className="chat-addon-panel-bar-fill" style={{ width: `${pct}%` }} />
          </span>
        </div>
      )
    }
    case 'list':
      return (
        <ul className="chat-addon-panel-list">
          {item.items.map((t, i) => <li key={i}>{t}</li>)}
        </ul>
      )
    case 'image':
      return (
        <img className="chat-addon-panel-image" src={addonAssetUrl(addonId, item.src)}
          alt={item.alt || ''} title={item.alt || undefined}
          width={item.width} height={item.height} draggable={false} />
      )
    case 'button':
      return (
        <button className="chat-addon-panel-button" disabled={busy} onClick={() => onButton(item)}>
          {item.label}
        </button>
      )
    case 'board':
      return (
        <div className="chat-addon-panel-board-box">
          <div className="chat-addon-panel-board" style={{ '--board-cols': item.cols }}>
            {item.cells.map((c, i) => (
              <button key={i} type="button"
                className={`chat-addon-panel-cell${c.tone ? ` is-tone-${c.tone}` : ''}${c.mark ? ' is-mark' : ''}`}
                disabled={busy || c.off || !item.action}
                aria-label={`Клетка ${i + 1}${c.text ? `: ${c.text}` : ''}`}
                onClick={() => onCell(item, i)}>
                {c.text}
              </button>
            ))}
          </div>
        </div>
      )
    case 'row':
      return (
        <div className="chat-addon-panel-row">
          {item.items.map((c, i) => (
            <Item key={i} item={c} addonId={addonId} onButton={onButton} onCell={onCell} busy={busy} />
          ))}
        </div>
      )
    default:
      return null
  }
}

export function AddonPanelContent({ entry }) {
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(null)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])

  async function run(action, args) {
    setBusy(true)
    const r = await runAddonAction(entry, action, args)
    setBusy(false)
    const text = r.error || r.notice
    if (text) {
      setNote({ text, error: !!r.error })
      clearTimeout(timer.current)
      timer.current = setTimeout(() => setNote(null), 3500)
    }
  }

  function onButton(item) {
    const go = () => run(item.action, item.args || {})
    if (item.confirm) {
      showAddonDialog({ addonId: entry.addon_id, name: entry.name, kind: 'confirm', text: item.confirm, run: go })
    } else go()
  }

  function onCell(item, index) {
    run(item.action, { ...(item.args || {}), cell: index })
  }

  return (
    <div className="chat-addon-panel chat-addon-panel-body">
      {entry.panel.items.map((it, i) => (
        <Item key={i} item={it} addonId={entry.addon_id} onButton={onButton} onCell={onCell} busy={busy} />
      ))}
      {note && <div className={`chat-addon-panel-note${note.error ? ' is-error' : ''}`}>{note.text}</div>}
    </div>
  )
}

export function AddonDialog({ dialog }) {
  const [value, setValue] = useState('')
  const cancelRef = useRef(null)
  const inputRef = useRef(null)
  useEffect(() => {
    if (!dialog) return undefined
    setValue(dialog.input?.value || '')
    requestAnimationFrame(() => (dialog.kind === 'input' ? inputRef : cancelRef).current?.focus())
    const onKey = (e) => { if (e.key === 'Escape') answerAddonDialog(null) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [dialog])
  if (!dialog) return null
  const ok = dialog.ok || (dialog.kind === 'confirm' ? 'Да' : 'Готово')
  return (
    <div className="chat-addon-dialog-backdrop no-select" onMouseDown={(e) => {
      if (e.target === e.currentTarget) answerAddonDialog(null)
    }}>
      <div className="chat-addon-dialog" role="alertdialog" aria-modal="true"
        aria-label={`Аддон «${dialog.name}»`}>
        <div className="chat-addon-dialog-title">
          Аддон «{dialog.name}» {dialog.title ? `— ${dialog.title}` : 'спрашивает'}
        </div>
        <div className="chat-addon-dialog-text">{dialog.text}</div>
        {dialog.kind === 'input' && (
          <input ref={inputRef} className="chat-addon-dialog-input" value={value}
            maxLength={dialog.input?.max || 100} placeholder={dialog.input?.placeholder || ''}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); answerAddonDialog(value) } }} />
        )}
        {dialog.kind === 'choice' && (
          <div className="chat-addon-dialog-choices">
            {(dialog.choices || []).map((c) => (
              <button key={c.value} className="chat-addon-dialog-choice"
                onClick={() => answerAddonDialog(c.value)}>{c.label}</button>
            ))}
          </div>
        )}
        <div className="chat-addon-dialog-actions">
          {dialog.kind !== 'choice' && (
            <button className="chat-addon-dialog-btn is-primary"
              onClick={() => answerAddonDialog(dialog.kind === 'input' ? value : true)}>{ok}</button>
          )}
          <button ref={cancelRef} className="chat-addon-dialog-btn"
            onClick={() => answerAddonDialog(null)}>Отмена</button>
        </div>
      </div>
    </div>
  )
}
