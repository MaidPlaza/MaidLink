import React from 'react'
import { useSetting } from '@/lib/settings'
import { useThemeWaveActive } from '@/lib/themeWave'
import Dropdown from './Dropdown'
import Toggle from './Toggle'

function Select({ value, options, onChange }) {
  return <Dropdown value={value} options={options} onChange={onChange} className="settings-select" />
}

function Range({ value, min = 0, max = 100, step = 1, onChange }) {
  return (
    <div className="settings-range">
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={Number(value) || min}
        onChange={(e) => onChange(e.target.value)}
        className="settings-range-input"
      />
      <span className="settings-range-value">{Number(value) || min}</span>
    </div>
  )
}

export function SettingControl({ descriptor }) {
  const [value, setValue] = useSetting(descriptor.id)
  const waveActive = useThemeWaveActive()
  const locked = !!descriptor.lockDuringWave && waveActive
  if (locked) {
    return (
      <div className="settings-control-locked" aria-disabled="true">
        <SettingControlBody descriptor={descriptor} value={value} setValue={setValue} />
      </div>
    )
  }
  return <SettingControlBody descriptor={descriptor} value={value} setValue={setValue} />
}

function SettingControlBody({ descriptor, value, setValue }) {
  if (descriptor.type === 'select') {
    return <Select value={value} options={descriptor.options} onChange={setValue} />
  }
  if (descriptor.type === 'range') {
    return (
      <Range
        value={value}
        min={descriptor.min}
        max={descriptor.max}
        step={descriptor.step}
        onChange={setValue}
      />
    )
  }
  return <Toggle value={!!value} onChange={setValue} />
}

export function Row({ label, children, last }) {
  return (
    <div className={`settings-row${last ? ' is-last' : ''}`}>
      <span className="settings-row-label">{label}</span>
      {children}
    </div>
  )
}
