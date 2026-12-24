const MAX_DEPTH = 8
export const SAFE_HREF = /^(https?:\/\/|mailto:)/i
const WORD = /[\p{L}\p{N}]/u
const ESCAPABLE = /[\\`*_{}[\]()#+\-.!~|<>"']/

export const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^\s`]*)\s*$/
export const HEADING = /^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$/
export const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/
export const QUOTE = /^ {0,3}>[ \t]?/
export const ITEM = /^( *)([-*+]|\d{1,9}[.)])([ \t]+)(.*)$/
export const TASK = /^\[([ xXхХ])\](?:[ \t]+|$)/
export const TABLE_DIVIDER = /^ {0,3}\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/

const isBlank = (line) => line.trim() === ''
const indentOf = (line) => line.length - line.trimStart().length

function pushText(out, text) {
  if (!text) return
  const last = out[out.length - 1]
  if (last && last.type === 'text') last.text += text
  else out.push({ type: 'text', text })
}

function closeTicks(src, from, n) {
  let j = from
  while (j < src.length) {
    if (src[j] !== '`') { j += 1; continue }
    let k = j
    while (src[k] === '`') k += 1
    if (k - j === n) return j
    j = k
  }
  return -1
}

function closeDelim(src, from, delim) {
  const c = delim[0]
  let j = from
  while (j < src.length) {
    const ch = src[j]
    if (ch === '\\') { j += 2; continue }
    if (ch === '`') {
      let k = j
      while (src[k] === '`') k += 1
      const end = closeTicks(src, k, k - j)
      j = end === -1 ? k : end + (k - j)
      continue
    }
    if (ch !== c) { j += 1; continue }
    let n = 1
    while (src[j + n] === c) n += 1
    const spaced = /\s/.test(src[j - 1] || ' ')
    if (delim.length === 2) {
      if (n >= 2 && !spaced) {
        const at = j + n - 2
        if (c !== '_' || !WORD.test(src[at + 2] || '')) return at
      }
      j += n
      continue
    }
    if (n === 1) {
      if (!spaced && (c !== '_' || !WORD.test(src[j + 1] || ''))) return j
      j += 1
      continue
    }
    const inner = n === 2 ? closeDelim(src, j + 2, c + c) : -1
    j = inner === -1 ? j + n : inner + 2
  }
  return -1
}

function matchLink(src, at) {
  let depth = 0
  let j = at
  for (; j < src.length; j += 1) {
    const ch = src[j]
    if (ch === '\\') { j += 1; continue }
    if (ch === '[') depth += 1
    else if (ch === ']') { depth -= 1; if (depth === 0) break }
  }
  if (j >= src.length || src[j + 1] !== '(') return null
  const m = /^\(\s*<?([^\s<>()]*(?:\([^\s<>()]*\)[^\s<>()]*)*)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)/.exec(src.slice(j + 1))
  if (!m) return null
  return { label: src.slice(at + 1, j), href: m[1], end: j + 1 + m[0].length }
}

export function bareUrl(src, at) {
  const m = /^https?:\/\/[^\s<>]+/.exec(src.slice(at))
  if (!m) return null
  let url = m[0]
  for (;;) {
    const last = url[url.length - 1]
    if (/[.,;:!?»"'*_~]/.test(last)) { url = url.slice(0, -1); continue }
    if (last === ')' && (url.match(/\(/g) || []).length < (url.match(/\)/g) || []).length) {
      url = url.slice(0, -1)
      continue
    }
    break
  }
  return url.length > 'https://'.length ? url : null
}

const DELIMS = [['**', 'strong'], ['__', 'strong'], ['~~', 'del'], ['*', 'em'], ['_', 'em']]

export function parseInline(src, depth = 0, inLink = false) {
  const out = []
  let i = 0
  while (i < src.length) {
    const ch = src[i]
    if (ch === '\\' && i + 1 < src.length && ESCAPABLE.test(src[i + 1])) {
      pushText(out, src[i + 1])
      i += 2
      continue
    }
    if (ch === '\n') { out.push({ type: 'br' }); i += 1; continue }
    if (ch === '`') {
      let k = i
      while (src[k] === '`') k += 1
      const n = k - i
      const end = closeTicks(src, k, n)
      if (end === -1) { pushText(out, src.slice(i, k)); i = k; continue }
      let code = src.slice(k, end).replace(/\n/g, ' ')
      if (code.length > 2 && code.startsWith(' ') && code.endsWith(' ') && code.trim()) code = code.slice(1, -1)
      out.push({ type: 'code', text: code })
      i = end + n
      continue
    }
    if (ch === '[' || (ch === '!' && src[i + 1] === '[')) {
      const link = depth < MAX_DEPTH ? matchLink(src, ch === '!' ? i + 1 : i) : null
      if (link) {
        const children = parseInline(link.label, depth + 1, true)
        if (!inLink && SAFE_HREF.test(link.href)) {
          out.push({ type: 'link', href: link.href, children: children.length ? children : [{ type: 'text', text: link.href }] })
        } else {
          out.push(...children)
        }
        i = link.end
        continue
      }
    }
    if (ch === '<') {
      const m = /^<((?:https?:\/\/|mailto:)[^\s<>]+)>/i.exec(src.slice(i))
      if (m) {
        const label = m[1].replace(/^mailto:/i, '')
        if (inLink) pushText(out, label)
        else out.push({ type: 'link', href: m[1], children: [{ type: 'text', text: label }] })
        i += m[0].length
        continue
      }
    }
    if (ch === 'h' && !WORD.test(src[i - 1] || '')) {
      const url = bareUrl(src, i)
      if (url) {
        if (inLink) pushText(out, url)
        else out.push({ type: 'link', href: url, children: [{ type: 'text', text: url }] })
        i += url.length
        continue
      }
    }
    if ((ch === '*' || ch === '_' || ch === '~') && depth < MAX_DEPTH) {
      let done = false
      for (const [delim, type] of DELIMS) {
        if (!src.startsWith(delim, i)) continue
        const from = i + delim.length
        const next = src[from]
        if (!next || /\s/.test(next)) continue
        if (delim[0] === '_' && WORD.test(src[i - 1] || '')) continue
        const end = closeDelim(src, from, delim)
        if (end === -1 || end === from) continue
        out.push({ type, children: parseInline(src.slice(from, end), depth + 1, inLink) })
        i = end + delim.length
        done = true
        break
      }
      if (done) continue
      let k = i
      while (src[k] === ch) k += 1
      pushText(out, src.slice(i, k))
      i = k
      continue
    }
    pushText(out, ch)
    i += 1
  }
  return out
}

function tableCells(line) {
  let row = line.trim()
  if (row.startsWith('|')) row = row.slice(1)
  const cells = []
  let cur = ''
  let closed = false
  for (let i = 0; i < row.length; i += 1) {
    const ch = row[i]
    closed = false
    if (ch === '\\' && i + 1 < row.length) {
      cur += row[i + 1] === '|' ? '|' : ch + row[i + 1]
      i += 1
      continue
    }
    if (ch === '`') {
      let k = i
      while (row[k] === '`') k += 1
      const end = closeTicks(row, k, k - i)
      const stop = end === -1 ? k : end + (k - i)
      cur += row.slice(i, stop).replace(/\\\|/g, '|')
      i = stop - 1
      continue
    }
    if (ch === '|') { cells.push(cur.trim()); cur = ''; closed = true; continue }
    cur += ch
  }
  if (!closed) cells.push(cur.trim())
  return cells
}

function tableAt(lines, i) {
  if (i + 1 >= lines.length || !lines[i].includes('|') || !TABLE_DIVIDER.test(lines[i + 1])) return null
  if (ITEM.test(lines[i])) return null
  const head = tableCells(lines[i])
  const marks = tableCells(lines[i + 1])
  if (head.length !== marks.length || !marks.every((m) => /^:?-+:?$/.test(m))) return null
  const align = marks.map((m) => (m.startsWith(':') && m.endsWith(':') ? 'center'
    : m.endsWith(':') ? 'right' : m.startsWith(':') ? 'left' : ''))
  const rows = []
  let j = i + 2
  for (; j < lines.length; j += 1) {
    if (isBlank(lines[j]) || !lines[j].includes('|')) break
    const cells = tableCells(lines[j]).slice(0, head.length)
    while (cells.length < head.length) cells.push('')
    rows.push(cells.map((c) => parseInline(c)))
  }
  return { block: { type: 'table', align, head: head.map((c) => parseInline(c)), rows }, end: j }
}

function startsBlock(lines, i) {
  const line = lines[i]
  return FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line)
    || ITEM.test(line) || !!tableAt(lines, i)
}

function listAt(lines, i, depth) {
  const first = ITEM.exec(lines[i])
  const indent = first[1].length
  const ordered = /\d/.test(first[2][0])
  const sameKind = (m) => m && m[1].length === indent && /\d/.test(m[2][0]) === ordered
  const items = []
  let j = i
  while (j < lines.length) {
    const m = ITEM.exec(lines[j])
    if (!sameKind(m) || RULE.test(lines[j])) break
    const offset = indent + m[2].length + Math.min(m[3].length, 4)
    const body = [m[4]]
    j += 1
    while (j < lines.length) {
      if (isBlank(lines[j])) {
        let k = j
        while (k < lines.length && isBlank(lines[k])) k += 1
        if (k >= lines.length || indentOf(lines[k]) <= indent) break
        for (; j < k; j += 1) body.push('')
        continue
      }
      if (indentOf(lines[j]) <= indent) break
      body.push(lines[j].slice(Math.min(offset, indentOf(lines[j]))))
      j += 1
    }
    let checked = null
    const task = TASK.exec(body[0])
    if (task) {
      checked = task[1] !== ' '
      body[0] = body[0].slice(task[0].length)
    }
    items.push({ checked, blocks: parseBlocks(body, depth + 1) })
    let k = j
    while (k < lines.length && isBlank(lines[k])) k += 1
    if (k > j && k < lines.length && sameKind(ITEM.exec(lines[k])) && !RULE.test(lines[k])) j = k
  }
  const start = ordered ? parseInt(first[2], 10) : 1
  return { block: { type: 'list', ordered, start, items }, end: j }
}

function parseBlocks(lines, depth) {
  const blocks = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (isBlank(line)) { i += 1; continue }

    const fence = FENCE.exec(line)
    if (fence) {
      const mark = fence[1]
      const body = []
      let j = i + 1
      for (; j < lines.length; j += 1) {
        const close = /^ {0,3}(`{3,}|~{3,})\s*$/.exec(lines[j])
        if (close && close[1][0] === mark[0] && close[1].length >= mark.length) break
        body.push(lines[j])
      }
      blocks.push({ type: 'code', lang: fence[2] || '', text: body.join('\n') })
      i = Math.min(j + 1, lines.length)
      continue
    }

    const heading = HEADING.exec(line)
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1].length, inline: parseInline((heading[2] || '').trim()) })
      i += 1
      continue
    }

    if (RULE.test(line)) { blocks.push({ type: 'rule' }); i += 1; continue }

    if (QUOTE.test(line) && depth < MAX_DEPTH) {
      const body = []
      let j = i
      for (; j < lines.length && QUOTE.test(lines[j]); j += 1) body.push(lines[j].replace(QUOTE, ''))
      blocks.push({ type: 'quote', blocks: parseBlocks(body, depth + 1) })
      i = j
      continue
    }

    const table = tableAt(lines, i)
    if (table) { blocks.push(table.block); i = table.end; continue }

    if (ITEM.test(line) && depth < MAX_DEPTH) {
      const list = listAt(lines, i, depth)
      blocks.push(list.block)
      i = list.end
      continue
    }

    const para = [line.trim()]
    let j = i + 1
    for (; j < lines.length; j += 1) {
      if (isBlank(lines[j]) || (depth < MAX_DEPTH && startsBlock(lines, j))) break
      para.push(lines[j].trim())
    }
    blocks.push({ type: 'paragraph', inline: parseInline(para.join('\n')) })
    i = j
  }
  return blocks
}

export function parseMarkdown(text) {
  const src = String(text ?? '').replace(/\r\n?/g, '\n').replace(/\t/g, '    ')
  return parseBlocks(src.split('\n'), 0)
}
