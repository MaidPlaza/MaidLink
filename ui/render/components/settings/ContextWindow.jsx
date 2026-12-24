import React, { useEffect, useState } from 'react'
import { fmtK, fmtTok } from './modelFormat'

export default function ContextWindow({ steps, current, disabled, onCommit }) {
  const list = Array.isArray(steps) ? steps : []
  const at = list.findIndex((s) => s.ctx === current)
  const [idx, setIdx] = useState(at)
  useEffect(() => { setIdx(at) }, [at, list.length])

  const step = idx >= 0 ? list[idx] : null
  if (list.length < 2 || !step) return null

  async function commit(value) {
    const next = list[value]
    if (!next || next.ctx === current) return
    const ok = await onCommit(next)
    if (!ok) setIdx(at)
  }

  return (
    <div className="model-details-group">
      <div className="model-details-row">
        <span className="model-details-label">Окно контекста</span>
        <span className="model-details-label model-details-value">
          {fmtK(step.ctx)} · диалог ≈{fmtTok(step.hist)}
        </span>
      </div>
      <input
        type="range"
        min={0}
        max={list.length - 1}
        step={1}
        value={idx}
        disabled={disabled}
        onChange={(e) => setIdx(Number(e.target.value))}
        onPointerUp={(e) => commit(Number(e.target.value))}
        onKeyUp={(e) => {
          if (e.key.startsWith('Arrow') || e.key === 'Home' || e.key === 'End') {
            commit(Number(e.target.value))
          }
        }}
        className="model-details-range"
      />
      <div className="model-details-ticks">
        {list.map((s) => (
          <span
            key={s.ctx}
            className={`model-details-label model-details-tick${s.ctx === step.ctx ? ' is-current' : ''}`}
          >
            {fmtK(s.ctx)}
          </span>
        ))}
      </div>
    </div>
  )
}
