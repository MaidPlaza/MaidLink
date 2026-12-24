export const COMPACT_WIDTH = 780
export const FIELD_WIDTH = 1070

export function sameBounds(a, b) {
  return a.x === b.x && a.y === b.y && a.width === b.width && a.height === b.height
}

export function openedBounds(from, size, area) {
  const width = Math.max(FIELD_WIDTH, Math.min(size.width, area.width))
  const height = Math.max(from.height, Math.min(size.height, area.height))
  const fit = (at, length, start, room) =>
    (at + length > start + room ? Math.max(start, start + room - length) : at)
  return {
    x: fit(from.x, width, area.x, area.width),
    y: height > from.height ? fit(from.y, height, area.y, area.height) : from.y,
    width,
    height,
  }
}

export function fieldArea(size, insets) {
  return {
    w: Math.max(0, size.width - insets.left - insets.right),
    h: Math.max(0, size.height - insets.top - insets.bottom),
  }
}

export function closedBounds(now, opened, width = COMPACT_WIDTH) {
  const back = (key) => (opened && now[key] === opened.to[key] ? opened.from[key] : now[key])
  return { x: back('x'), y: back('y'), width: Math.min(now.width, width), height: back('height') }
}
