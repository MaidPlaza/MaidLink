import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal, flushSync } from 'react-dom'
import { useAddonUi } from '@/lib/addonUi'
import {
  TIMER_SETUP_ID, VIDEO_WIDGET_ID, closeVideo, counterAdd, counterClose, counterRestore,
  counterWidgetId, imageClose, imageWidgetId, timerClose, timerWidgetId, noteClose, noteWidgetId,
  sharedAdd, sharedOpen, useBaseWidgets,
} from '@/lib/baseWidgets'
import { FIELD_WIDTH, fieldArea, openedBounds } from '@/lib/fieldWindow'
import { useUIStructure } from '@/lib/uiStructure'
import { onFieldAsk } from '@/lib/widgetArrange'
import { handFrame, planHand } from '@/lib/widgetHand'
import {
  WIDGET_FLASH_MS, addonWidgetId, arrangeWidgets, closeWidget, isPlaced, openWidget, placeWidget,
  raiseWidget, sizeWidget, useWidgets, widgetFieldSize,
} from '@/lib/widgets'
import { fitPlace, freeSpot, nearSpot, widthLimit, zoneCells } from '@/lib/widgetGrid'
import { AddonPanelContent } from './AddonPanels'
import {
  CounterWidget, ImageWidget, NoteWidget, TimerSetupWidget, TimerWidget, VIDEO_RATIO, VideoWidget,
} from './BaseWidgets'
import SharedNote from './SharedNote'
import WidgetHand from './WidgetHand'

const NO_SIZE = { w: 0, h: 0 }
const NO_BLOCKED = []
const NO_IDS = []
const NO_ASKS = []
const CHIP_SLIDE = 30
const DRAG_THRESHOLD = 3
const SETTLE_MS = 180
const STEADY_MS = 200
const ASK_LIMIT_MS = 2500
const MENU_MARGIN = 6
const IMAGE_WIDTH = { def: 12, min: 8, max: 40 }
const VIDEO_WIDTH = { def: 20, min: 12, max: 48 }
const NOTE_WIDTH = { def: 14, min: 10, max: 40 }

function videoWidth(ratio) {
  const scale = ratio < 1 ? ratio : 1
  const steps = (n) => Math.max(VIDEO_WIDTH.min, Math.round(n * scale))
  return { def: steps(VIDEO_WIDTH.def), min: VIDEO_WIDTH.min, max: steps(VIDEO_WIDTH.max), scale }
}

function clampSteps(w, resize) {
  return Math.max(resize.min, Math.min(resize.max, w))
}

function baseName(path) {
  return path.slice(path.lastIndexOf('/') + 1)
}

function sameSize(a, b) {
  return !!a && !!b && a.w === b.w && a.h === b.h && a.box === b.box && a.ratio === b.ratio
}

function sameRects(a, b) {
  return a.length === b.length
    && a.every((r, i) => r.x === b[i].x && r.y === b[i].y && sameSize(r, b[i]))
}

function layoutBox(el) {
  let x = 0
  let y = 0
  for (let n = el; n; n = n.offsetParent) { x += n.offsetLeft; y += n.offsetTop }
  return { x, y, w: el.offsetWidth, h: el.offsetHeight }
}

function chipKeepOut(fieldEl) {
  const chip = document.querySelector('.chip-container')
  if (!chip) return NO_BLOCKED
  const c = layoutBox(chip)
  const f = layoutBox(fieldEl)
  const zone = { x: c.x - f.x, y: c.y - f.y, w: c.w + CHIP_SLIDE, h: c.h }
  const outside = zone.x + zone.w <= 0 || zone.y + zone.h <= 0
    || zone.x >= fieldEl.clientWidth || zone.y >= fieldEl.clientHeight
  return outside ? NO_BLOCKED : [zone]
}

function portraitBox(fieldEl) {
  const el = document.querySelector('.character-preview-container:not(.character-preview-container--hidden)')
  if (!el) return null
  const p = layoutBox(el)
  const f = layoutBox(fieldEl)
  return { x: p.x - f.x, y: p.y - f.y, w: p.w, h: p.h }
}

function openedField(fieldEl) {
  const now = { x: 0, y: 0, width: window.innerWidth, height: window.innerHeight }
  const { availWidth: width, availHeight: height } = window.screen
  const size = window.maidlink
    ? openedBounds(now, widgetFieldSize() || { width: FIELD_WIDTH, height: now.height },
      { x: 0, y: 0, width, height })
    : now
  const css = getComputedStyle(fieldEl)
  const host = fieldEl.offsetParent
  const inset = (side) => parseFloat(css[side]) || 0
  return fieldArea(size, {
    left: inset('left'), top: inset('top'),
    right: inset('right') + (host ? host.offsetWidth - host.clientWidth : 0),
    bottom: inset('bottom') + (host ? host.offsetHeight - host.clientHeight : 0),
  })
}

function WidgetFrame({ widget, steps, room, pos, z, placed, step, dragging, resizing, carried, settling, flash, onSize, onDragStart, onDragMove, onDragEnd, onResizeStart, onResizeMove, onResizeEnd }) {
  const ref = useRef(null)
  const shapeRef = useRef(null)
  const headRef = useRef(null)
  const screenRef = useRef(null)
  const bodyRef = useRef(null)
  const reportRef = useRef(null)
  const [height, setHeight] = useState(0)
  const [lit, setLit] = useState(false)

  useLayoutEffect(() => {
    const el = ref.current
    const report = () => {
      const edge = getComputedStyle(screenRef.current)
      const inset = getComputedStyle(el)
      const body = bodyRef.current
      const around = headRef.current.offsetHeight
        + (parseFloat(edge.marginTop) || 0) + (parseFloat(edge.marginBottom) || 0)
        + (parseFloat(inset.paddingTop) || 0) + (parseFloat(inset.paddingBottom) || 0)
      const natural = around + body.offsetHeight
      const h = step > 0 ? Math.ceil(natural / step) * step : Math.ceil(natural)
      setHeight(h)
      onSize(widget.id, {
        w: el.offsetWidth, h, box: widget.flush ? natural : h, ratio: widget.ratio,
        chrome: { w: el.offsetWidth - body.offsetWidth, h: around },
      })
    }
    reportRef.current = report
    report()
    const ro = new ResizeObserver(report)
    ro.observe(bodyRef.current)
    ro.observe(el)
    return () => { ro.disconnect(); onSize(widget.id, null) }
  }, [widget.id, widget.flush, widget.ratio, step])
  useLayoutEffect(() => { reportRef.current?.() }, [steps])

  useEffect(() => {
    if (!flash) return undefined
    const left = WIDGET_FLASH_MS - (Date.now() - flash)
    if (left <= 0) return undefined
    setLit(true)
    const t = setTimeout(() => setLit(false), left)
    return () => { clearTimeout(t); setLit(false) }
  }, [flash])

  function onPointerDown(e) {
    const { target } = e
    const grip = target === ref.current || target === shapeRef.current
      || (headRef.current.contains(target) && !target.closest('button'))
    if (e.button !== 0 || !grip) return
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch {}
    onDragStart(widget.id, e)
  }

  function onResizeDown(e) {
    if (e.button !== 0) return
    e.preventDefault()
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch {}
    onResizeStart(widget, e)
  }

  const cls = `widget-frame${dragging ? ' is-dragging' : ''}${settling ? ' is-settling' : ''}`
    + `${lit ? ' is-flash' : ''}${placed ? '' : ' is-unplaced'}${resizing ? ' is-resizing' : ''}`
    + `${carried ? ' is-carried' : ''}`
  const width = steps > 0 && step > 0 ? steps * step : undefined
  return (
    <div ref={ref} className={cls}
      style={{ left: pos.x, top: pos.y, zIndex: z, width, height: (!widget.flush && height) || undefined }}
      onPointerDownCapture={() => raiseWidget(widget.id)}
      onPointerDown={onPointerDown} onPointerMove={onDragMove}
      onPointerUp={(e) => onDragEnd(e, false)} onPointerCancel={(e) => onDragEnd(e, true)}>
      <div ref={shapeRef} className="widget-frame-shape">
        <div ref={headRef} className="widget-frame-head">
          <span className="widget-frame-title">{widget.title}</span>
          <span className="widget-frame-hatch" aria-hidden="true">
            <svg viewBox="0 0 38 30" preserveAspectRatio="none">
              <path d="M0 30L21 0h3L3 30zM7 30L28 0h3L10 30zM14 30L35 0h3L17 30z" />
            </svg>
          </span>
          <button className="widget-frame-close" title={widget.closeTitle || 'Закрыть'}
            aria-label={widget.closeTitle || 'Закрыть виджет'}
            onClick={() => (widget.close ? widget.close() : closeWidget(widget.id))}>
            <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1L9 9M9 1L1 9" /></svg>
          </button>
        </div>
        <div ref={screenRef} className="widget-frame-screen">
          <div ref={bodyRef} className={`widget-frame-body${widget.flush ? ' widget-frame-body--flush' : ''}`}
            style={widget.flush && room > 0 ? { maxHeight: room } : undefined}>
            {widget.content}
          </div>
        </div>
      </div>
      {widget.resize && (
        <div className="widget-frame-resize" title="Потяните, чтобы изменить ширину"
          onPointerDown={onResizeDown} onPointerMove={onResizeMove}
          onPointerUp={(e) => onResizeEnd(e, false)} onPointerCancel={(e) => onResizeEnd(e, true)} />
      )}
    </div>
  )
}

function WidgetMenu({ x, y, items, onPick, onClose }) {
  const ref = useRef(null)
  const [pos, setPos] = useState({ x, y })

  useLayoutEffect(() => {
    const el = ref.current
    setPos({
      x: Math.max(MENU_MARGIN, Math.min(x, window.innerWidth - el.offsetWidth - MENU_MARGIN)),
      y: Math.max(MENU_MARGIN, Math.min(y, window.innerHeight - el.offsetHeight - MENU_MARGIN)),
    })
  }, [x, y, items.length])

  useEffect(() => {
    const away = (e) => { if (!ref.current?.contains(e.target)) onClose() }
    const key = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('pointerdown', away, true)
    document.addEventListener('keydown', key)
    window.addEventListener('blur', onClose)
    window.addEventListener('resize', onClose)
    return () => {
      document.removeEventListener('pointerdown', away, true)
      document.removeEventListener('keydown', key)
      window.removeEventListener('blur', onClose)
      window.removeEventListener('resize', onClose)
    }
  }, [onClose])

  return createPortal(
    <div ref={ref} className="widget-menu no-select" role="menu"
      style={{ left: pos.x, top: pos.y }} onContextMenu={(e) => e.preventDefault()}>
      <div className="widget-menu-title">Добавить виджет</div>
      {items.map((it) => (
        <button key={it.key} className="widget-menu-item" role="menuitem" title={it.label}
          onClick={() => onPick(it)}>
          {it.label}
        </button>
      ))}
      {!items.length && <div className="widget-menu-empty">Все виджеты уже на поле</div>}
    </div>,
    document.body,
  )
}

export default function WidgetField({ visible, dots = true }) {
  const addonUi = useAddonUi()
  const base = useBaseWidgets()
  const { character, layout, flash, pending } = useWidgets()
  const uiStructure = useUIStructure()
  const fieldRef = useRef(null)
  const glowRef = useRef(null)
  const dragRef = useRef(null)
  const [field, setField] = useState(NO_SIZE)
  const [steady, setSteady] = useState(false)
  const lastField = useRef(NO_SIZE)
  const steadyTimer = useRef(null)
  useEffect(() => () => clearTimeout(steadyTimer.current), [])
  const [blocked, setBlocked] = useState(NO_BLOCKED)
  const [sizes, setSizes] = useState({})
  const [ratios, setRatios] = useState({})
  const [step, setStep] = useState(20)
  const [drag, setDrag] = useState(null)
  const resizeRef = useRef(null)
  const [resize, setResize] = useState(null)
  const [settling, setSettling] = useState(NO_IDS)
  const settleTimer = useRef(null)
  useEffect(() => () => clearTimeout(settleTimer.current), [])
  const [hover, setHover] = useState(false)
  const [menu, setMenu] = useState(null)
  const closeMenu = useCallback(() => setMenu(null), [])
  const [asks, setAsks] = useState(NO_ASKS)
  const askKey = useRef(0)
  const askRef = useRef(null)
  useEffect(() => onFieldAsk((moves, reply) => askRef.current(moves, reply)), [])
  const [hand, setHand] = useState(null)
  const handRun = useRef(null)
  const nowRef = useRef(null)

  const available = [
    ...addonUi.panels.map((p) => ({
      id: addonWidgetId(p.addon_id),
      title: p.panel.title || p.name,
      width: p.panel.width,
      content: <AddonPanelContent entry={p} />,
    })),
    ...base.counters.map((c) => ({
      id: counterWidgetId(c.id),
      title: 'Счётчик',
      always: true,
      close: () => counterClose(c.id),
      content: <CounterWidget counter={c} limits={base.limits} />,
    })),
    ...base.images.map((im) => ({
      id: imageWidgetId(im.id),
      title: baseName(im.path) || 'Картинка',
      always: true,
      flush: !im.missing,
      ratio: ratios[imageWidgetId(im.id)],
      loading: !im.missing && !(imageWidgetId(im.id) in ratios),
      width: IMAGE_WIDTH.def,
      resize: IMAGE_WIDTH,
      close: () => imageClose(im.id),
      content: <ImageWidget image={im} ratio={ratios[imageWidgetId(im.id)]}
        onRatio={(r) => onRatio(imageWidgetId(im.id), r)} />,
    })),
    ...base.notes.map((n) => ({
      id: noteWidgetId(n.id),
      title: n.shared ? 'Общая заметка' : n.title || 'Заметка',
      always: true,
      width: NOTE_WIDTH.def,
      resize: NOTE_WIDTH,
      close: () => noteClose(n.id),
      content: n.shared ? <SharedNote note={n} limits={base.limits} /> : <NoteWidget note={n} />,
    })),
    ...base.timers.map((t) => ({
      id: timerWidgetId(t.id),
      title: 'Таймер',
      always: true,
      closeTitle: t.done ? 'Закрыть' : 'Отменить таймер',
      close: () => timerClose(t.id),
      content: <TimerWidget timer={t} />,
    })),
    {
      id: TIMER_SETUP_ID,
      title: 'Новый таймер',
      content: <TimerSetupWidget limits={base.limits} />,
    },
    {
      id: VIDEO_WIDGET_ID,
      title: 'YouTube',
      flush: !!base.video,
      ratio: base.video ? base.video.ratio || VIDEO_RATIO : undefined,
      width: videoWidth(base.video?.ratio).def,
      resize: videoWidth(base.video?.ratio),
      close: closeVideo,
      content: <VideoWidget video={base.video} />,
    },
  ]
  const widgets = available.filter((w) => w.always || layout[w.id]?.open)
  const lim = base.limits
  const own = new Set([VIDEO_WIDGET_ID, TIMER_SETUP_ID])
  const menuItems = [
    ...available.filter((w) => !w.always && !own.has(w.id) && !layout[w.id]?.open)
      .map((w) => ({ key: w.id, label: w.title, run: (at) => openWidget(w.id, at) })),
    ...(base.character && base.counters.length < (lim?.counters ?? 12)
      ? [{ key: 'counter:new', label: 'Счётчик', run: (at) => counterAdd(at) }] : []),
    ...(base.character && base.counters.length < (lim?.counters ?? 12) ? base.closed : [])
      .map((c) => ({
        key: `counter:back:${c.id}`,
        label: `Вернуть счётчик: ${c.value}${c.title ? ` · ${c.title}` : ''}`,
        run: (at) => counterRestore(c.id, at),
      })),
    ...(base.character && base.notes.length < (lim?.notes ?? 6)
      ? [{ key: 'shared:new', label: 'Общая заметка', run: (at) => sharedAdd(at) },
         ...(base.shared_closed || []).map((n) => ({
           key: `shared:back:${n.id}`,
           label: `Вернуть заметку: ${n.title}`,
           run: (at) => sharedOpen(n.id, at),
         }))] : []),
    ...(base.character && !layout[TIMER_SETUP_ID]?.open
        && base.timers.filter((t) => !t.done).length < (lim?.timers ?? 6)
      ? [{ key: TIMER_SETUP_ID, label: 'Таймер', run: (at) => openWidget(TIMER_SETUP_ID, at) }] : []),
    ...(base.character && !layout[VIDEO_WIDGET_ID]?.open
      ? [{ key: VIDEO_WIDGET_ID, label: 'Проигрыватель YouTube', run: (at) => openWidget(VIDEO_WIDGET_ID, at) }] : []),
  ]
  const limitOf = (w, fieldH = field.h) => widthLimit(w.ratio, sizes[w.id]?.chrome, fieldH, step)
  const stepsOf = (w) => {
    if (resize?.id === w.id) return resize.w
    if (hand?.shown[w.id]?.w) return Math.round(hand.shown[w.id].w / step)
    const own = layout[w.id]?.w
    const steps = w.resize && own > 0
      ? clampSteps(Math.round(own * (w.resize.scale || 1)), w.resize) : w.width
    return steps > 0 ? Math.min(steps, limitOf(w)) : steps
  }
  const settled = (id) => isPlaced(layout[id]) && !(id in pending)

  useLayoutEffect(() => {
    const raw = getComputedStyle(fieldRef.current).getPropertyValue('--dashboard-widget-field-grid-step')
    const v = parseFloat(raw)
    if (v > 0) setStep(v)
  }, [uiStructure])

  useLayoutEffect(() => {
    const el = fieldRef.current
    const measure = () => {
      const next = { w: el.clientWidth, h: el.clientHeight }
      if (!sameSize(lastField.current, next)) {
        lastField.current = next
        setField(next)
        setSteady(false)
        clearTimeout(steadyTimer.current)
        steadyTimer.current = setTimeout(() => setSteady(true), STEADY_MS)
      }
      setBlocked((prev) => {
        const next = chipKeepOut(el)
        return sameRects(prev, next) ? prev : next
      })
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [uiStructure])

  function onSize(id, size) {
    setSizes((prev) => {
      if (!size) {
        if (!(id in prev)) return prev
        const { [id]: _gone, ...rest } = prev
        return rest
      }
      return sameSize(prev[id], size) ? prev : { ...prev, [id]: size }
    })
  }

  function onRatio(id, ratio) {
    setRatios((prev) => (prev[id] === ratio ? prev : { ...prev, [id]: ratio }))
  }

  const measured = (w, size) => {
    const steps = stepsOf(w)
    return !w.loading && size.ratio === w.ratio && !(steps > 0 && size.w !== steps * step)
  }

  const bounds = visible ? field : null
  useEffect(() => {
    if (!visible || !steady || !(field.w > 0) || !(field.h > 0)) return
    const taken = []
    const fresh = []
    for (const w of widgets) {
      const size = sizes[w.id]
      if (!size) continue
      if (settled(w.id)) taken.push({ ...fitPlace(layout[w.id], size, field, step, blocked), ...size })
      else if (measured(w, size)) fresh.push(w)
    }
    for (const w of fresh) {
      const size = sizes[w.id]
      const spot = pending[w.id]
        ? nearSpot(pending[w.id], size, field, taken, step, blocked)
        : freeSpot(size, field, taken, step, blocked)
      taken.push({ ...spot, ...size })
      placeWidget(w.id, spot.x, spot.y, false)
    }
  })

  function fieldForAsk() {
    if (visible) return { area: field, zones: blocked }
    const area = openedField(fieldRef.current)
    return { area, zones: blocked.map((b) => ({ ...b, y: b.y + area.h - field.h })) }
  }

  function widthRange(w, area) {
    const max = Math.min(w.resize.max, limitOf(w, area.h), Math.floor(area.w / step))
    return { min: Math.min(w.resize.min, max), max }
  }

  const calm = (!visible || steady) && widgets.every((w) => (
    sizes[w.id] && measured(w, sizes[w.id]) && (settled(w.id) || !visible)))
  nowRef.current = { layout, sizes }

  askRef.current = (moves, reply, left = null) => {
    if (handRun.current) {
      const frame = handRun.current.frame
      flushSync(stopHand)
      askRef.current(moves, reply, frame)
      return
    }
    const { area, zones } = fieldForAsk()
    const patches = []
    for (const m of moves) {
      const w = available.find((v) => v.id === m.id)
      const here = widgets.includes(w)
      if (!w || (!here && w.id !== VIDEO_WIDGET_ID)) continue
      const patch = { id: w.id }
      if (m.x !== undefined || m.y !== undefined) {
        const now = here && settled(w.id)
          ? fitPlace(layout[w.id], sizes[w.id] || NO_SIZE, area, step, zones) : { x: step, y: step }
        patch.x = m.x === undefined ? now.x : m.x * step
        patch.y = m.y === undefined ? now.y : m.y * step
      }
      if (m.w !== undefined && w.resize) {
        patch.w = clampSteps(m.w, widthRange(w, area)) / (w.resize.scale || 1)
      }
      patches.push(patch)
    }
    const key = ++askKey.current
    const ask = { key, moved: patches.map((p) => p.id), reply, late: false }
    setTimeout(() => setAsks((prev) => (prev.some((a) => a.key === key)
      ? prev.map((a) => (a.key === key ? { ...a, late: true } : a)) : prev)), ASK_LIMIT_MS)
    const from = visible && calm && !document.hidden ? handStart([...Object.keys(left?.shown || {}), ...ask.moved], left) : []
    if (from.length) {
      flushSync(() => { arrangeWidgets(patches, false); setAsks((prev) => [...prev, ask]) })
      startHand(from, left)
      return
    }
    if (patches.length) {
      flushSync(() => settle(ask.moved))
      arrangeWidgets(patches)
    }
    setAsks((prev) => [...prev, ask])
  }

  function handStart(ids, left) {
    return [...new Set(ids)].flatMap((id) => {
      const size = sizes[id]
      if (!size || !settled(id) || id === dragRef.current?.id || id === resizeRef.current?.id) return []
      const at = left?.shown[id] || fitPlace(layout[id], size, field, step, blocked)
      return [{ id, from: { x: at.x, y: at.y, w: at.w || size.w, h: size.h, z: at.z ?? layout[id].z ?? 0 } }]
    })
  }

  function startHand(starts, left) {
    const now = nowRef.current
    const jobs = starts.flatMap(({ id, from }) => {
      const size = now.sizes[id]
      if (!size) return []
      const to = { ...fitPlace(now.layout[id], size, field, step, blocked), w: size.w, h: size.h }
      return to.x === from.x && to.y === from.y && to.w === from.w ? [] : [{ id, from, to }]
    })
    if (!jobs.length) return
    const plan = planHand(jobs, { step, hand: left && { x: left.x, y: left.y } })
    const t0 = performance.now()
    const run = { raf: 0, frame: handFrame(plan, 0) }
    const tick = () => {
      run.frame = handFrame(plan, performance.now() - t0)
      if (run.frame) { setHand(run.frame); run.raf = requestAnimationFrame(tick) } else stopHand()
    }
    handRun.current = run
    flushSync(() => setHand(run.frame))
    run.raf = requestAnimationFrame(tick)
  }

  function stopHand() {
    if (!handRun.current) return
    cancelAnimationFrame(handRun.current.raf)
    handRun.current = null
    setHand(null)
  }
  useLayoutEffect(() => stopHand, [visible, character, field, step])

  function layoutCells() {
    const { area, zones } = fieldForAsk()
    const cells = (px) => Math.ceil(px / step)
    const order = [...widgets].sort((a, b) => (layout[a.id]?.z || 0) - (layout[b.id]?.z || 0))
    const portrait = portraitBox(fieldRef.current)
    return {
      field: { w: Math.floor(area.w / step), h: Math.floor(area.h / step), open: visible },
      widgets: widgets.map((w) => {
        const size = sizes[w.id] || NO_SIZE
        const placed = settled(w.id)
        const at = placed ? fitPlace(layout[w.id], size, area, step, zones) : { x: 0, y: 0 }
        return {
          id: w.id, x: cells(at.x), y: cells(at.y), w: cells(size.w), h: cells(size.h),
          z: order.indexOf(w), placed, ...(w.resize && widthRange(w, area)),
        }
      }),
      blocked: zones.map((z) => zoneCells(z, area, step)).filter(Boolean),
      portrait: portrait && zoneCells(portrait, area, step),
    }
  }

  useEffect(() => {
    if (!asks.length) return
    const ready = asks.filter((a) => calm || a.late)
    if (!ready.length) return
    const { area, zones } = fieldForAsk()
    const answer = layoutCells()
    setAsks((prev) => prev.filter((a) => !ready.some((r) => r.key === a.key)))
    for (const id of new Set(ready.flatMap((a) => a.moved))) {
      const size = sizes[id]
      if (!size || !settled(id)) continue
      const at = fitPlace(layout[id], size, area, step, zones)
      if (at.x !== layout[id].x || at.y !== layout[id].y) placeWidget(id, at.x, at.y, false)
    }
    for (const a of ready) a.reply(answer)
  })

  useEffect(() => { if (!visible) setMenu(null) }, [visible])

  function onContextMenu(e) {
    if (e.target.closest('.widget-frame')) return
    e.preventDefault()
    const r = fieldRef.current.getBoundingClientRect()
    setMenu({ x: e.clientX - r.left, y: e.clientY - r.top, cx: e.clientX, cy: e.clientY })
  }

  function onMenuPick(item) {
    item.run({ x: menu.x, y: menu.y })
    setMenu(null)
  }

  function onResizeStart(widget, e) {
    const size = sizes[widget.id] || NO_SIZE
    if (!(step > 0) || !(size.w > 0)) return
    const at = settled(widget.id) ? fitPlace(layout[widget.id], size, bounds, step, blocked) : { x: 0, y: 0 }
    const room = Math.floor((field.w - at.x) / step)
    const limit = limitOf(widget)
    const min = Math.min(widget.resize.min, limit)
    const w = Math.round(size.w / step)
    resizeRef.current = {
      id: widget.id, pointerId: e.pointerId, sx: e.clientX, w0: size.w, from: w, w,
      min, max: Math.max(min, Math.min(widget.resize.max, room, limit)),
      scale: widget.resize.scale || 1,
    }
    setResize({ id: widget.id, w })
  }

  function onResizeMove(e) {
    const r = resizeRef.current
    if (!r || e.pointerId !== r.pointerId) return
    const w = Math.max(r.min, Math.min(r.max, Math.round((r.w0 + e.clientX - r.sx) / step)))
    if (w === r.w) return
    r.w = w
    setResize({ id: r.id, w })
  }

  function onResizeEnd(e, cancelled) {
    const r = resizeRef.current
    if (!r || e.pointerId !== r.pointerId) return
    resizeRef.current = null
    if (!cancelled && r.w !== r.from) sizeWidget(r.id, r.w / r.scale)
    setResize(null)
  }

  function onDragStart(id, e) {
    const size = sizes[id] || NO_SIZE
    const from = settled(id) ? fitPlace(layout[id], size, bounds, step, blocked) : { x: 0, y: 0 }
    dragRef.current = { id, pointerId: e.pointerId, sx: e.clientX, sy: e.clientY,
                        ox: from.x, oy: from.y, x: from.x, y: from.y, moved: false }
  }

  function onDragMove(e) {
    const d = dragRef.current
    if (!d || e.pointerId !== d.pointerId) return
    const dx = e.clientX - d.sx
    const dy = e.clientY - d.sy
    if (!d.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return
    d.moved = true
    const size = sizes[d.id] || NO_SIZE
    d.x = Math.min(Math.max(0, d.ox + dx), Math.max(0, field.w - size.w))
    d.y = Math.min(Math.max(0, d.oy + dy), Math.max(0, field.h - size.h))
    setDrag({ id: d.id, x: d.x, y: d.y })
  }

  function settle(ids) {
    setSettling(ids)
    clearTimeout(settleTimer.current)
    settleTimer.current = setTimeout(() => setSettling(NO_IDS), SETTLE_MS)
  }

  function onDragEnd(e, cancelled) {
    const d = dragRef.current
    if (!d || e.pointerId !== d.pointerId) return
    dragRef.current = null
    if (d.moved && !cancelled) {
      const spot = fitPlace(d, sizes[d.id] || NO_SIZE, field, step, blocked)
      placeWidget(d.id, spot.x, spot.y)
      settle([d.id])
    }
    setDrag(null)
  }

  function onPointerMove(e) {
    const el = glowRef.current
    if (!el) return
    const r = el.getBoundingClientRect()
    el.style.setProperty('--glow-x', `${e.clientX - r.left}px`)
    el.style.setProperty('--glow-y', `${e.clientY - r.top}px`)
    if (!hover) setHover(true)
  }

  const lifted = drag || (hand?.held?.kind === 'carry' ? { id: hand.held.id, ...hand.shown[hand.held.id] } : null)
  const landing = lifted ? fitPlace(lifted, sizes[lifted.id] || NO_SIZE, field, step, blocked) : null
  return (
    <>
      {dots && (
        <div className="widget-field-dots" aria-hidden="true">
          <div ref={glowRef} className={`widget-field-dots-glow${hover ? ' is-lit' : ''}`} />
        </div>
      )}
      <div ref={fieldRef} className="widget-field" inert={!visible} onPointerMove={onPointerMove}
        onPointerLeave={() => setHover(false)} onContextMenu={onContextMenu}>
        {landing && (
          <div className="widget-field-landing" style={{
            left: landing.x, top: landing.y,
            width: (sizes[lifted.id] || NO_SIZE).w, height: (sizes[lifted.id] || NO_SIZE).box,
          }} />
        )}
        {widgets.map((w) => {
          const place = layout[w.id]
          const placed = settled(w.id)
          const size = sizes[w.id] || NO_SIZE
          const dragging = drag?.id === w.id
          const shown = dragging ? null : hand?.shown[w.id]
          const pos = dragging ? drag : shown ? shown
            : placed ? fitPlace(place, size, bounds, step, blocked) : { x: 0, y: 0 }
          return (
            <WidgetFrame key={w.id} widget={w} steps={stepsOf(w)} pos={pos} placed={placed} step={step}
              room={size.chrome ? Math.floor(field.h / step) * step - size.chrome.h : 0}
              z={dragging || shown?.z === null ? 100000 : 1 + ((shown || place)?.z || 0)}
              dragging={lifted?.id === w.id} carried={!!shown}
              resizing={resize?.id === w.id || (hand?.held?.kind === 'pull' && hand.held.id === w.id)}
              settling={settling.includes(w.id)} flash={flash[w.id]}
              onSize={onSize} onDragStart={onDragStart} onDragMove={onDragMove} onDragEnd={onDragEnd}
              onResizeStart={onResizeStart} onResizeMove={onResizeMove} onResizeEnd={onResizeEnd} />
          )
        })}
        {hand && <WidgetHand x={hand.x} y={hand.y} opacity={hand.opacity} closed={hand.closed} />}
      </div>
      {menu && (
        <WidgetMenu x={menu.cx} y={menu.cy} items={menuItems} onPick={onMenuPick} onClose={closeMenu} />
      )}
    </>
  )
}
