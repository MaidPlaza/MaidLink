const DELAY_MS = 700
const RETRY_MS = 4000

export function createNoteSync({ text, rev, read, show, send, onProblem, delay = DELAY_MS, retry = RETRY_MS }) {
  let base = text
  let known = rev || 0
  let timer = null
  let sending = null
  let later = null
  let refused = null
  let disposed = false
  let problem = ''

  const report = (next) => {
    if (next === problem) return
    problem = next
    if (!disposed) onProblem?.(next)
  }
  const plan = (ms) => {
    clearTimeout(timer)
    timer = disposed ? null : setTimeout(() => { timer = null; void flush() }, ms)
  }

  function take(next) {
    if (!next || !(next.rev > known)) return
    if (sending || read() !== base) {
      if (!later || next.rev > later.rev) later = next
      if (!sending) plan(0)
      return
    }
    later = null
    base = next.text
    known = next.rev
    if (!disposed) show(next.text)
    base = read()
  }

  async function once() {
    const mine = read()
    if (mine === base || mine === refused) return false
    const r = await send(mine, base)
    if (!r) {
      report('offline')
      plan(retry)
      return false
    }
    if (r.error) {
      refused = mine
      report(r.error)
      return false
    }
    refused = null
    report('')
    base = mine
    if (typeof r.text !== 'string' || !(r.rev > known)) return true
    if (r.text === mine) known = r.rev
    else if (!later || r.rev >= later.rev) later = r
    return true
  }

  function flush() {
    clearTimeout(timer)
    timer = null
    if (sending) return sending
    sending = (async () => {
      while (await once());
    })().finally(() => {
      sending = null
      const next = later
      later = null
      if (next) take(next)
    })
    return sending
  }

  return {
    changed(now = false) {
      if (read() !== refused) refused = null
      plan(now ? 0 : delay)
    },
    remote: take,
    flush,
    dispose() {
      const last = flush()
      disposed = true
      clearTimeout(timer)
      return last
    },
  }
}
