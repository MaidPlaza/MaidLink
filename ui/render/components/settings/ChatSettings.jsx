import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useSettingsSnapshot, groupBySections } from '@/lib/settings'
import { Row, SettingControl } from './SettingRow'

function Section({ title, children }) {
  return (
    <div className="settings-section">
      <div className="settings-section-title">{title}</div>
      <div className="settings-section-card">{children}</div>
    </div>
  )
}

export default function ChatSettings({ open = false, home = 'settings' }) {
  const settings = useSettingsSnapshot()
  const visible = settings.filter((d) => !d.hidden && !d.addon
    && (d.home || 'settings') === home)
  const sections = groupBySections(visible)

  const scrollRef = useRef(null)
  const [fades, setFades] = useState({ top: false, bottom: false })

  const updateFades = useCallback(() => {
    const el = scrollRef.current
    if (!el) return
    const top = el.scrollTop > 4
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight > 4
    setFades((p) => (p.top === top && p.bottom === bottom ? p : { top, bottom }))
  }, [])

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    updateFades()
    const ro = new ResizeObserver(updateFades)
    ro.observe(el)
    for (const child of el.children) ro.observe(child)
    return () => ro.disconnect()
  }, [updateFades, sections.length])

  return (
    <div className="settings-panel">
      {home === 'settings' && (
        <div className="settings-panel-header">Настройки</div>
      )}

      <div className="settings-panel-body">
        <div
          ref={scrollRef}
          onScroll={updateFades}
          className="chat-settings-scroll settings-panel-scroll"
        >
          {sections.length === 0 && (
            <div className="settings-panel-empty">Нет доступных настроек.</div>
          )}

          {sections.map(({ section, items }) => (
            <Section key={section} title={section}>
              {items.map((d, i) => {
                if (d.type === 'custom' && d.component) {
                  const Comp = d.component
                  return <Comp key={d.id} open={open} />
                }
                return (
                  <Row key={d.id} label={d.label} last={i === items.length - 1}>
                    <SettingControl descriptor={d} />
                  </Row>
                )
              })}
            </Section>
          ))}
        </div>

        <div className={`chat-settings-fade chat-settings-fade--top${fades.top ? ' chat-settings-fade--visible' : ''}`} />
        <div className={`chat-settings-fade chat-settings-fade--bottom${fades.bottom ? ' chat-settings-fade--visible' : ''}`} />
      </div>
    </div>
  )
}
