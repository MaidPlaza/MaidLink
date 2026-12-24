export const HAND_LIMIT_MS = 4000
const GRAB_MS = 130
const DROP_MS = 110
const FADE_MS = 200
const ENTRY = { x: -240, y: 110 }
const HEAD_Y = 17
const HEAD_X = 0.6
const CLOSE_ROOM = 50
const EDGE_IN = 4

const clamp = (v, min, max) => Math.max(min, Math.min(max, v))
const lerp = (a, b, k) => a + (b - a) * k
const ease = (k) => k * k * k * (10 - 15 * k + 6 * k * k)

const head = (r) => ({ x: r.x + Math.min(r.w * HEAD_X, r.w - CLOSE_ROOM), y: r.y + HEAD_Y })

export function planHand(jobs, { step, hand = null, limit = HAND_LIMIT_MS } = {}) {
  const parts = []
  let at = hand
  const go = (kind, job, to, ms) => { parts.push({ kind, job, from: at, to, ms }); at = to }
  const reach = (job, to) => {
    if (!at) at = { x: Math.max(0, to.x + ENTRY.x), y: to.y + ENTRY.y }
    go('reach', job, to, clamp(200 + 0.6 * Math.hypot(to.x - at.x, to.y - at.y), 240, 560))
    go('grab', job, to, GRAB_MS)
  }
  jobs.forEach(({ from, to }, job) => {
    const far = Math.hypot(to.x - from.x, to.y - from.y)
    if (far > 0) {
      const grip = head(from)
      reach(job, grip)
      go('carry', job, { x: grip.x + to.x - from.x, y: grip.y + to.y - from.y }, clamp(260 + 0.9 * far, 380, 900))
      go('drop', job, at, DROP_MS)
    }
    if (from.w !== to.w) {
      const y = to.y + Math.min(from.h, to.h) / 2
      reach(job, { x: to.x + from.w - EDGE_IN, y })
      go('pull', job, { x: to.x + to.w - EDGE_IN, y }, clamp(260 + 1.4 * Math.abs(to.w - from.w), 380, 800))
      go('drop', job, at, DROP_MS)
    }
  })
  const speed = Math.max(1, parts.reduce((sum, p) => sum + p.ms, 0) / limit)
  for (const p of parts) p.ms /= speed
  if (parts.length) go('leave', jobs.length, at, FADE_MS)
  return { jobs, parts, step, fresh: !hand }
}

export function handFrame(plan, ms) {
  const { jobs, parts, step } = plan
  let i = 0
  let t = ms
  while (i < parts.length && t >= parts[i].ms) { t -= parts[i].ms; i += 1 }
  if (i >= parts.length) return null
  const part = parts[i]
  const k = ease(t / part.ms)
  const x = lerp(part.from.x, part.to.x, k)
  let y = lerp(part.from.y, part.to.y, k)
  if (part.kind === 'reach') y -= Math.sin(Math.PI * k) * Math.min(22, Math.abs(part.to.x - part.from.x) * 0.1)

  const shown = {}
  jobs.forEach(({ id, from, to }, n) => {
    if (n < part.job) return
    const past = (kind) => parts.slice(0, i).some((p) => p.job === n && p.kind === kind)
    const place = { x: from.x, y: from.y, w: from.w, z: from.z }
    if (n === part.job) {
      const along = past('carry') ? 1 : part.kind === 'carry' ? k : 0
      place.x = lerp(from.x, to.x, along)
      place.y = lerp(from.y, to.y, along)
      if (past('pull')) place.w = to.w
      else if (part.kind === 'pull') place.w = Math.round(lerp(from.w, to.w, k) / step) * step
      if (past('grab') || part.kind !== 'reach') place.z = null
    }
    shown[id] = place
  })
  return {
    x, y, shown,
    opacity: part.kind === 'leave' ? 1 - k : plan.fresh && i === 0 ? Math.min(1, t / FADE_MS) : 1,
    closed: part.kind === 'grab' || part.kind === 'carry' || part.kind === 'pull',
    held: part.kind === 'carry' || part.kind === 'pull' ? { id: jobs[part.job].id, kind: part.kind } : null,
  }
}
