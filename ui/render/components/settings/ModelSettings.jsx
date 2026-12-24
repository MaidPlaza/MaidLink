import React, { useState, useEffect, useCallback } from 'react'
import { api } from '@/lib/api'
import LocalModelSettings from './LocalModelSettings'
import CloudModelSettings, { cloudConnection } from './CloudModelSettings'
import { shortModel } from './modelFormat'

function SourceTab({ title, line, viewed, running, onClick }) {
  const cls = ['model-source-tab', viewed ? 'is-view' : '', running ? 'is-running' : '']
    .filter(Boolean).join(' ')
  return (
    <button type="button" role="tab" aria-selected={viewed} className={cls} onClick={onClick}>
      <span className="model-source-tab-head">
        <span className="model-source-tab-title">{title}</span>
        {running && <span className="model-source-tab-badge">работает</span>}
      </span>
      <span className="model-source-tab-line" title={line}>{line}</span>
    </button>
  )
}

export default function ModelSettings() {
  const [data, setData] = useState(null)
  const [cloud, setCloud] = useState(null)
  const [tab, setTab] = useState(null)
  const [loaded, setLoaded] = useState(false)

  const loadPresets = useCallback(async () => {
    try {
      const r = await api.modelPresets()
      if (r && Array.isArray(r.presets) && r.presets.length) {
        setData(r)
        return true
      }
    } catch {
    }
    return false
  }, [])

  const loadCloud = useCallback(async () => {
    try {
      const r = await api.cloudInfo()
      setCloud(Array.isArray(r?.endpoints) ? r : null)
    } catch {
    }
  }, [])

  const reload = useCallback(async () => {
    const [ok] = await Promise.all([loadPresets(), loadCloud()])
    return ok
  }, [loadPresets, loadCloud])

  useEffect(() => {
    let cancelled = false
    let attempt = 0
    async function tick() {
      if (cancelled) return
      const ok = await loadPresets()
      if (cancelled) return
      if (ok) {
        await loadCloud()
        if (!cancelled) setLoaded(true)
        return
      }
      if (++attempt >= 30) { setLoaded(true); return }
      setTimeout(tick, 2000)
    }
    tick()
    return () => { cancelled = true }
  }, [loadPresets, loadCloud])

  const downloadingNow = !!(data && data.presets.some(
    (p) => p.download && p.download.status === 'downloading'))
  useEffect(() => {
    if (!downloadingNow) return
    const t = setInterval(() => { loadPresets() }, 1500)
    return () => clearInterval(t)
  }, [downloadingNow, loadPresets])

  async function retry() {
    setLoaded(false)
    await reload()
    setLoaded(true)
  }

  const ready = loaded && !!data
  const live = (data && data.live) || null
  const cloudLive = !!live?.cloud
  const view = !cloud ? 'local' : (tab || (cloudLive ? 'cloud' : 'local'))

  const local = (data && data.presets.find((p) => !p.model)?.current) || null
  const localLine = !local ? ''
    : local.available === false ? 'модель не скачана' : shortModel(local.model_label)
  const conn = cloudConnection(cloud)
  const cloudLine = !conn.connected ? 'не подключена'
    : conn.host ? `${conn.name} · ${conn.host}` : conn.name

  return (
    <div className="model-settings">
      {ready && cloud && (
        <div className="model-source-tabs" role="tablist">
          <SourceTab title="На этом компьютере" line={localLine}
            viewed={view === 'local'} running={!cloudLive} onClick={() => setTab('local')} />
          <SourceTab title="В облаке" line={cloudLine}
            viewed={view === 'cloud'} running={cloudLive} onClick={() => setTab('cloud')} />
        </div>
      )}
      {ready && view === 'local' && (
        <LocalModelSettings data={data} cloudLive={cloudLive}
          syncKey={`${live?.model || ''}|${live?.model_label || ''}`} onChanged={reload} />
      )}
      {ready && view === 'cloud' && (
        <CloudModelSettings info={cloud} live={cloudLive ? live : null} onChanged={reload} />
      )}
      {!loaded && (
        <div className="model-settings-note">Загрузка настроек модели…</div>
      )}
      {loaded && !data && (
        <div className="model-settings-error">
          Настройки модели не получены.{' '}
          <span onClick={retry} className="model-settings-retry">Повторить</span>
          {' '}— или перезапустите приложение.
        </div>
      )}
    </div>
  )
}
