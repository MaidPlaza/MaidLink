export function snap(value, step) {
  if (!(step > 0)) return Math.round(value)
  return Math.round(value / step) * step
}

function lastNode(field, size, step) {
  const room = Math.max(0, field - size)
  return step > 0 ? Math.floor(room / step) * step : room
}

function overlaps(a, b, gap) {
  return a.x < b.x + b.w + gap && b.x < a.x + a.w + gap
      && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap
}

export function fitPlace(place, size, field, step, blocked) {
  let x = snap(place.x, step)
  let y = snap(place.y, step)
  if (!(field && field.w > 0 && field.h > 0)) {
    return { x: Math.max(0, x), y: Math.max(0, y) }
  }
  const maxX = lastNode(field.w, size.w, step)
  const maxY = lastNode(field.h, size.h, step)
  x = Math.min(Math.max(0, x), maxX)
  y = Math.min(Math.max(0, y), maxY)
  if (!blocked || !blocked.length) return { x, y }

  const hit = (px, py) => blocked.some((b) => overlaps({ x: px, y: py, w: size.w, h: size.h }, b, 0))
  if (!hit(x, y)) return { x, y }
  const s = step > 0 ? step : 10
  let best = null
  let bestDist = Infinity
  for (let ny = 0; ny <= maxY; ny += s) {
    for (let nx = 0; nx <= maxX; nx += s) {
      const dist = (nx - x) * (nx - x) + (ny - y) * (ny - y)
      if (dist < bestDist && !hit(nx, ny)) {
        best = { x: nx, y: ny }
        bestDist = dist
      }
    }
  }
  return best || { x, y }
}

export function zoneCells(zone, field, step) {
  const cols = Math.floor(field.w / step)
  const rows = Math.floor(field.h / step)
  const x = Math.max(0, Math.floor(zone.x / step))
  const y = Math.max(0, Math.floor(zone.y / step))
  const right = Math.min(cols, Math.ceil((zone.x + zone.w) / step))
  const bottom = Math.min(rows, Math.ceil((zone.y + zone.h) / step))
  return right > x && bottom > y ? { x, y, w: right - x, h: bottom - y } : null
}

export const NARROWEST = 4
export function widthLimit(ratio, chrome, fieldH, step) {
  if (!(ratio > 0 && chrome && fieldH > 0 && step > 0)) return Infinity
  const room = Math.floor(fieldH / step) * step - chrome.h
  return Math.max(NARROWEST, Math.floor((room * ratio + chrome.w) / step))
}

export function nearSpot(place, size, field, taken, step, blocked) {
  const zones = blocked || []
  const all = zones.concat(taken || [])
  const spot = fitPlace(place, size, field, step, all)
  const rect = { x: spot.x, y: spot.y, w: size.w, h: size.h }
  return all.some((b) => overlaps(rect, b, 0)) ? fitPlace(place, size, field, step, zones) : spot
}

export function freeSpot(size, field, taken, step, blocked) {
  const s = step > 0 ? step : 10
  const maxX = lastNode(field.w, size.w, s)
  const maxY = lastNode(field.h, size.h, s)
  const closed = blocked || []
  for (let y = s; y <= maxY; y += s) {
    for (let x = s; x <= maxX; x += s) {
      const rect = { x, y, w: size.w, h: size.h }
      if (taken.some((t) => overlaps(rect, t, s - 1))) continue
      if (closed.some((b) => overlaps(rect, b, 0))) continue
      return { x, y }
    }
  }
  const n = taken.length + 1
  return fitPlace({ x: s * n, y: s * n }, size, field, s, blocked)
}
