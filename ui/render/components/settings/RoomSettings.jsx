import React, { useEffect, useState } from 'react'
import { api } from '@/lib/api'

function Row({ label, children, last }) {
  return (
    <div className={`settings-protection-row${last ? ' is-last' : ''}`}>
      <span className="settings-protection-row-label">{label}</span>
      {children}
    </div>
  )
}

const KINDS = [
  ['edit_user_files', 'Менять и убирать ваши файлы'],
  ['web_with_user_files', 'Интернет, пока читает ваш файл'],
]

function sizeText(bytes) {
  if (bytes < 1024) return `${bytes} Б`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} КБ`
  return `${(bytes / 1024 / 1024).toFixed(1)} МБ`
}

export default function RoomSettings() {
  const [charId, setCharId] = useState(null)
  const [room, setRoom] = useState(null)
  const [busy, setBusy] = useState(false)
  const [confirmTrash, setConfirmTrash] = useState(false)
  const [trashNote, setTrashNote] = useState('')

  const refresh = async () => {
    try {
      const list = await api.characters()
      const act = list.characters.find((c) => c.active) || null
      setCharId(act?.id ?? null)
      setRoom(act ? await api.characterRoom(act.id) : null)
    } catch {}
  }

  useEffect(() => { refresh() }, [])

  if (!charId || !room?.ok || !room.available) return null

  const toggle = async (kind) => {
    if (busy) return
    setBusy(true)
    try {
      const next = room.levels?.[kind] === 'always' ? 'ask' : 'always'
      const res = await api.setRoomTrust(charId, kind, next)
      if (res?.levels) setRoom({ ...room, levels: res.levels })
    } catch {}
    setBusy(false)
  }

  const trash = room.trash || { files: 0, bytes: 0 }

  const emptyTrash = async () => {
    if (busy) return
    setBusy(true)
    setTrashNote('')
    try {
      const res = await api.emptyRoomTrash(charId)
      if (res?.trash) setRoom({ ...room, trash: res.trash })
      if (!res?.ok) setTrashNote(res?.error || 'Очистить не вышло.')
      else if (res.left) setTrashNote(`Не стёрто файлов: ${res.left} — они сейчас заняты.`)
    } catch {
      setTrashNote('Очистить не вышло — нет связи с приложением.')
    }
    setConfirmTrash(false)
    setBusy(false)
  }

  return (
    <div>
      <Row label={`Комната · файлов: ${room.files ?? 0}`}>
        <div className="settings-protection-actions">
          <button className="settings-protection-button" onClick={() => api.openCharacterRoom(charId)}>
            Открыть
          </button>
        </div>
      </Row>
      {KINDS.map(([kind, label]) => (
        <Row key={kind} label={label}>
          <div className="settings-protection-actions">
            <button
              className="settings-protection-button"
              disabled={busy}
              onClick={() => toggle(kind)}
              title="Нажмите, чтобы переключить"
            >
              {room.levels?.[kind] === 'always' ? 'Всегда' : 'Спрашивать'}
            </button>
          </div>
        </Row>
      ))}
      <Row label={confirmTrash
        ? `Стереть насовсем файлов: ${trash.files}? Вернуть их будет нельзя.`
        : trash.files
          ? `Корзина · файлов: ${trash.files} · ${sizeText(trash.bytes)}`
          : 'Корзина пуста'}>
        <div className="settings-protection-actions">
          {confirmTrash ? (
            <>
              <button className="settings-protection-button" disabled={busy} onClick={emptyTrash}>
                {busy ? 'Стираю…' : 'Стереть'}
              </button>
              <button className="settings-protection-button settings-secondary-button" disabled={busy}
                      onClick={() => setConfirmTrash(false)}>
                Отмена
              </button>
            </>
          ) : (
            <button
              className={`settings-protection-button${trash.files ? '' : ' is-idle'}`}
              disabled={busy || !trash.files}
              onClick={() => { setTrashNote(''); setConfirmTrash(true) }}
              title="Убранные файлы хранятся 30 дней; «Очистить» стирает их сразу"
            >
              Очистить
            </button>
          )}
        </div>
      </Row>
      {trashNote && <div className="settings-protection-error">{trashNote}</div>}
      <Row label="Комната — обычная папка, паролем не шифруется. Личное храните в заметках персонажа: они в сейве и под паролем." last>
        <span />
      </Row>
    </div>
  )
}
