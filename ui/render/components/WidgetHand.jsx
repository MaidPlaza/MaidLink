import React from 'react'

const OPEN = (
  <>
    <path d="M14.6 30L11.4 14.5M21.4 28L20.4 9M28.4 28L30 10.5M35 30L38.6 17M15 41L6 32.5" />
    <path className="widget-hand-palm" d="M17 33.5H32.6V41H18.5Z" />
  </>
)
const CLOSED = (
  <>
    <path d="M14.6 30V22.5M21.5 29V20.2M28.4 29V20.6M35.2 30V23.4M14.5 38L10.6 33" />
    <path className="widget-hand-palm" d="M17 33.5H32.6V41H18.5Z" />
  </>
)

export default function WidgetHand({ x, y, opacity, closed }) {
  const shape = closed ? CLOSED : OPEN
  return (
    <div className={`widget-hand${closed ? ' is-closed' : ''}`} aria-hidden="true"
      style={{ transform: `translate(${x}px, ${y}px)`, opacity }}>
      <svg viewBox="0 0 48 60">
        <rect className="widget-hand-cuff" x="13" y="47" width="24" height="9" rx="3" />
        <g className="widget-hand-outline">{shape}</g>
        <g className="widget-hand-glove">{shape}</g>
      </svg>
    </div>
  )
}
