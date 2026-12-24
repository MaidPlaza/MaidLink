import { Fragment, Schema } from 'prosemirror-model'
import { tableNodes } from 'prosemirror-tables'
import {
  FENCE, HEADING, ITEM, QUOTE, RULE, SAFE_HREF, TABLE_DIVIDER, TASK, bareUrl, parseInline, parseMarkdown,
} from './markdown.js'

const table = tableNodes({
  tableGroup: 'block',
  cellContent: 'text*',
  cellAttributes: {
    align: {
      default: '',
      getFromDOM: (dom) => (/^(left|right|center)$/.test(dom.style.textAlign) ? dom.style.textAlign : ''),
      setDOMAttr: (value, attrs) => { if (value) attrs.style = `${attrs.style || ''}text-align: ${value};` },
    },
  },
})

function checkedOf(li) {
  if (li.dataset?.checked) return li.dataset.checked === 'true'
  const box = li.querySelector?.(':scope > input[type=checkbox], :scope > label > input[type=checkbox], :scope > p > input[type=checkbox]')
  return box ? box.hasAttribute('checked') || box.checked : null
}

export const noteSchema = new Schema({
  nodes: {
    doc: { content: 'block+' },
    paragraph: { content: 'inline*', group: 'block', parseDOM: [{ tag: 'p' }], toDOM: () => ['p', 0] },
    heading: {
      attrs: { level: { default: 2 } },
      content: 'inline*',
      group: 'block',
      defining: true,
      parseDOM: [1, 2, 3, 4, 5, 6].map((level) => ({ tag: `h${level}`, attrs: { level } })),
      toDOM: (node) => [`h${node.attrs.level}`, 0],
    },
    bullet_list: { content: 'list_item+', group: 'block', parseDOM: [{ tag: 'ul' }], toDOM: () => ['ul', 0] },
    ordered_list: {
      attrs: { start: { default: 1 } },
      content: 'list_item+',
      group: 'block',
      parseDOM: [{ tag: 'ol', getAttrs: (dom) => ({ start: dom.hasAttribute('start') ? +dom.getAttribute('start') || 1 : 1 }) }],
      toDOM: (node) => (node.attrs.start === 1 ? ['ol', 0] : ['ol', { start: node.attrs.start }, 0]),
    },
    list_item: {
      attrs: { checked: { default: null } },
      content: 'block+',
      defining: true,
      parseDOM: [{ tag: 'li', getAttrs: (dom) => ({ checked: checkedOf(dom) }) }],
      toDOM: (node) => (node.attrs.checked === null ? ['li', 0] : ['li', { 'data-checked': String(node.attrs.checked) }, 0]),
    },
    blockquote: { content: 'block+', group: 'block', defining: true, parseDOM: [{ tag: 'blockquote' }], toDOM: () => ['blockquote', 0] },
    code_block: {
      attrs: { lang: { default: '' } },
      content: 'text*',
      marks: '',
      group: 'block',
      code: true,
      defining: true,
      parseDOM: [{ tag: 'pre', preserveWhitespace: 'full' }],
      toDOM: () => ['pre', ['code', 0]],
    },
    horizontal_rule: { group: 'block', parseDOM: [{ tag: 'hr' }], toDOM: () => ['hr'] },
    ...table,
    text: { group: 'inline' },
    hard_break: { inline: true, group: 'inline', selectable: false, parseDOM: [{ tag: 'br' }], toDOM: () => ['br'] },
  },
  marks: {
    link: {
      attrs: { href: {}, auto: { default: false } },
      inclusive: false,
      parseDOM: [{
        tag: 'a[href]',
        getAttrs: (dom) => {
          const href = dom.getAttribute('href') || ''
          return SAFE_HREF.test(href) ? { href, auto: dom.textContent === href } : false
        },
      }],
      toDOM: (mark) => ['a', { href: mark.attrs.href, title: `${mark.attrs.href}\nCtrl + щелчок — открыть` }, 0],
    },
    strong: {
      parseDOM: [{ tag: 'strong' }, { tag: 'b', getAttrs: (dom) => dom.style.fontWeight !== 'normal' && null }],
      toDOM: () => ['strong', 0],
    },
    em: { parseDOM: [{ tag: 'em' }, { tag: 'i' }], toDOM: () => ['em', 0] },
    del: { parseDOM: [{ tag: 'del' }, { tag: 's' }], toDOM: () => ['del', 0] },
    code: { parseDOM: [{ tag: 'code' }], toDOM: () => ['code', 0] },
  },
})

const N = noteSchema.nodes
const M = noteSchema.marks

function inlineNodes(nodes, marks) {
  const out = []
  for (const n of nodes) {
    switch (n.type) {
      case 'text': if (n.text) out.push(noteSchema.text(n.text, marks)); break
      case 'br': out.push(N.hard_break.create(null, null, marks)); break
      case 'code': if (n.text) out.push(noteSchema.text(n.text, M.code.create().addToSet(marks))); break
      case 'link': {
        const auto = n.children.length === 1 && n.children[0].text === n.href
        out.push(...inlineNodes(n.children, M.link.create({ href: n.href, auto }).addToSet(marks)))
        break
      }
      default: out.push(...inlineNodes(n.children, M[n.type].create().addToSet(marks)))
    }
  }
  return out
}

const inline = (nodes) => inlineNodes(nodes, [])
const blockNodes = (blocks) => (blocks.length ? blocks.map(blockNode) : [N.paragraph.create()])

function blockNode(b) {
  switch (b.type) {
    case 'heading': return N.heading.create({ level: b.level }, inline(b.inline))
    case 'rule': return N.horizontal_rule.create()
    case 'code': return N.code_block.create({ lang: b.lang }, b.text ? noteSchema.text(b.text) : null)
    case 'quote': return N.blockquote.create(null, blockNodes(b.blocks))
    case 'list': {
      const items = b.items.map((it) => N.list_item.create({ checked: it.checked }, blockNodes(it.blocks)))
      return b.ordered ? N.ordered_list.create({ start: b.start }, items) : N.bullet_list.create(null, items)
    }
    case 'table': {
      const row = (cells, type) => N.table_row.create(null,
        cells.map((c, i) => type.create({ align: b.align[i] || '' }, inline(c))))
      return N.table.create(null, [row(b.head, N.table_header), ...b.rows.map((r) => row(r, N.table_cell))])
    }
    default: return N.paragraph.create(null, inline(b.inline))
  }
}

export function docFromMarkdown(text) {
  return N.doc.create(null, blockNodes(parseMarkdown(text)))
}

const STRONG = 1
const EM = 2
const DEL = 4
const CODE = 8
const LINK = 16
const BIT = { strong: STRONG, em: EM, del: DEL, code: CODE }

function charsOfNodes(parent) {
  const out = []
  parent.forEach((n) => {
    let bits = 0
    let href = ''
    for (const m of n.marks) {
      if (m.type === M.link) { bits |= LINK; href = m.attrs.href } else bits |= BIT[m.type.name]
    }
    for (const c of n.isText ? n.text.replace(/[\n\t]/g, ' ') : '\n') out.push({ c, bits, href })
  })
  return out
}

function charsOfTree(nodes, bits = 0, href = '', out = []) {
  for (const n of nodes) {
    if (n.type === 'text') for (const c of n.text) out.push({ c, bits, href })
    else if (n.type === 'br') out.push({ c: '\n', bits, href })
    else if (n.type === 'code') for (const c of n.text) out.push({ c, bits: bits | CODE, href })
    else if (n.type === 'link') charsOfTree(n.children, bits | LINK, n.href, out)
    else charsOfTree(n.children, bits | BIT[n.type], href, out)
  }
  return out
}

const isSpace = (x) => /\s/.test(x.c)

function spanEnd(chars, i, j, bit) {
  let k = i + 1
  while (k < j && (chars[k].bits & bit) && (bit !== LINK || chars[k].href === chars[i].href)) k += 1
  return k
}

function tidy(chars) {
  const out = chars.map((x) => ({ ...x }))
  for (const x of out) if (x.c === '\n') x.bits &= ~CODE
  for (const bit of [STRONG, EM, DEL, LINK]) {
    for (let i = 0; i < out.length;) {
      if (!(out[i].bits & bit)) { i += 1; continue }
      const end = spanEnd(out, i, out.length, bit)
      let a = i
      let b = end
      while (a < b && isSpace(out[a])) { out[a].bits &= ~bit; a += 1 }
      while (b > a && isSpace(out[b - 1])) { b -= 1; out[b].bits &= ~bit }
      i = end
    }
  }
  return out
}

function withoutAutoLinks(chars) {
  const out = chars.map((x) => ({ ...x }))
  for (let i = 0; i < out.length;) {
    if (!(out[i].bits & LINK)) { i += 1; continue }
    const end = spanEnd(out, i, out.length, LINK)
    if (textOf(out, i, end) === out[i].href) for (let k = i; k < end; k += 1) out[k].bits &= ~LINK
    i = end
  }
  return out
}

const textOf = (chars, i, j) => chars.slice(i, j).map((x) => x.c).join('')

function sameChars(a, b) {
  return a.length === b.length && a.every((x, i) => x.c === b[i].c && x.bits === b[i].bits
    && (!(x.bits & LINK) || x.href === b[i].href))
}

function linkTarget(href) {
  return /^[^\s<>()]*(?:\([^\s<>()]*\)[^\s<>()]*)*$/.test(href) ? href
    : href.replace(/[\s<>()]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase().padStart(2, '0')}`)
}

function codeSpan(text) {
  const longest = Math.max(0, ...(text.match(/`+/g) || []).map((t) => t.length))
  const fence = '`'.repeat(longest + 1)
  const pad = /^`|`$/.test(text) || (/^ .* $/.test(text) && text.trim()) ? ' ' : ''
  return fence + pad + text + pad + fence
}

function plainText(text, how) {
  let out = ''
  let from = 0
  const put = (till) => {
    const part = text.slice(from, till)
    if (how.escape) out += part.replace(/[\\`*_~[\]<]/g, '\\$&')
    else {
      const kept = part.replace(/\\(?=[\\`*_{}[\]()#+\-.!~|>"'<]|$)/g, '\\\\')
      out += how.ticks ? kept.replace(/`/g, '\\`') : kept
    }
  }
  for (let i = 0; i < text.length;) {
    const url = text[i] === 'h' ? bareUrl(text, i) : null
    if (!url) { i += 1; continue }
    put(i)
    out += how.angle ? `<${url}>` : url
    i += url.length
    from = i
  }
  put(text.length)
  return out
}

function write(chars, i, j, outer, how) {
  let out = ''
  while (i < j) {
    const active = chars[i].bits & ~outer
    if (!active) {
      let k = i + 1
      while (k < j && !(chars[k].bits & ~outer)) k += 1
      out += plainText(textOf(chars, i, k), how)
      i = k
      continue
    }
    let bit = CODE
    let end = 0
    for (const b of [STRONG, EM, DEL, LINK]) {
      if (!(active & b)) continue
      const e = spanEnd(chars, i, j, b)
      if (e > end) { bit = b; end = e }
    }
    if (bit === CODE) {
      end = spanEnd(chars, i, j, CODE)
      for (let k = i + 1; k < end; k += 1) if ((chars[k].bits & ~outer) !== active) end = k
      out += codeSpan(textOf(chars, i, end))
    } else {
      const inside = () => write(chars, i, end, outer | bit, how)
      if (bit === LINK) out += `[${inside()}](${chars[i].href})`
      else {
        const mark = bit === STRONG ? how.strong : bit === EM ? how.em : '~~'
        out += mark + inside() + mark
      }
    }
    i = end
  }
  return out
}

const WAYS = []
for (const escape of [false, true]) {
  for (const angle of [false, true]) {
    for (const em of ['*', '_']) for (const strong of ['**', '__']) WAYS.push({ escape, angle, em, strong })
  }
}

function inlineText(source, { ticks = false, guard = (s) => s } = {}) {
  let chars = withoutAutoLinks(tidy(source)).map((x) => (x.bits & LINK ? { ...x, href: linkTarget(x.href) } : x))
  for (const drop of [0, EM, EM | DEL, EM | DEL | STRONG, EM | DEL | STRONG | LINK | CODE]) {
    if (drop) chars = tidy(chars.map((x) => ({ ...x, bits: x.bits & ~drop })))
    for (const way of WAYS) {
      const text = guard(write(chars, 0, chars.length, 0, { ...way, ticks }))
      if (sameChars(withoutAutoLinks(charsOfTree(parseInline(text))), chars)) return text
    }
  }
  return guard(write(chars, 0, chars.length, 0, { ...WAYS[WAYS.length - 1], ticks }))
}

function trimChars(chars) {
  let a = 0
  let b = chars.length
  while (a < b && isSpace(chars[a])) a += 1
  while (b > a && isSpace(chars[b - 1])) b -= 1
  return chars.slice(a, b)
}

function guardLine(line, before) {
  const item = ITEM.exec(line)
  if (item && /\d/.test(item[2][0])) return line.replace(/[.)]/, '\\$&')
  if (item || FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line)) {
    return line.replace(/\S/, '\\$&')
  }
  if (before !== undefined && before.includes('|') && TABLE_DIVIDER.test(line)) return line.replace('-', '\\-')
  return line
}

function guardParagraph(text) {
  const lines = text.split('\n')
  return lines.map((line, i) => guardLine(line, lines[i - 1])).join('\n')
}

function paragraphLines(node) {
  const lines = [[]]
  for (const x of charsOfNodes(node)) {
    if (x.c === '\n') lines.push([])
    else lines[lines.length - 1].push(x)
  }
  const groups = [[]]
  for (const line of lines.map(trimChars)) {
    if (line.length) groups[groups.length - 1].push(line)
    else groups.push([])
  }
  const out = []
  for (const group of groups) {
    if (!group.length) continue
    const chars = group.flatMap((line, i) => (i === 0 ? line
      : [breakBetween(group[i - 1][group[i - 1].length - 1], line[0]), ...line]))
    if (out.length) out.push('')
    out.push(...inlineText(chars, { guard: guardParagraph }).split('\n'))
  }
  return out
}

function breakBetween(a, b) {
  const link = (a.bits & b.bits & LINK) && a.href === b.href
  return { c: '\n', bits: (a.bits & b.bits & ~LINK) | (link ? LINK : 0), href: link ? a.href : '' }
}

function singleLine(node, options) {
  return inlineText(trimChars(charsOfNodes(node).map((x) => (x.c === '\n' ? { ...x, c: ' ' } : x))), options)
}

function codeLines(node) {
  const text = node.textContent
  const longest = Math.max(2, ...(text.match(/^ *(`{3,})/gm) || []).map((t) => t.trim().length))
  const fence = '`'.repeat(longest + 1)
  return [fence + node.attrs.lang, ...(text ? text.split('\n') : []), fence]
}

function tableLines(node) {
  const rows = []
  node.forEach((row) => {
    const cells = []
    row.forEach((cell) => cells.push(singleLine(cell, { ticks: true }).replace(/\|/g, '\\|')))
    rows.push(cells)
  })
  const width = Math.max(1, ...rows.map((r) => r.length))
  const line = (cells) => `| ${Array.from({ length: width }, (_, i) => cells[i] || '').join(' | ')} |`
  const marks = Array.from({ length: width }, (_, i) => {
    const align = node.firstChild.maybeChild(i)?.attrs.align
    return align === 'center' ? ':-:' : align === 'right' ? '--:' : align === 'left' ? ':--' : '---'
  })
  return [line(rows[0]), line(marks), ...rows.slice(1).map(line)]
}

function listLines(node) {
  const ordered = node.type === N.ordered_list
  const out = []
  node.forEach((item, _offset, i) => {
    const marker = ordered ? `${node.attrs.start + i}. ` : '- '
    const body = blocksLines(item, true)
    let first = body.shift() || ''
    if (item.attrs.checked !== null) first = `[${item.attrs.checked ? 'x' : ' '}]${first ? ` ${first}` : ''}`
    else if (TASK.test(first)) first = `\\${first}`
    if (RULE.test(marker + first)) first = `\\${first}`
    out.push(marker + first, ...body.map((line) => (line ? ' '.repeat(marker.length) + line : '')))
  })
  return out
}

function blockLines(node, inList) {
  switch (node.type) {
    case N.paragraph: return paragraphLines(node)
    case N.heading: return [`${'#'.repeat(node.attrs.level)} ${singleLine(node, { guard: (s) => s.replace(/(^|\s)(#+)$/, '$1\\$2') })}`.trimEnd()]
    case N.horizontal_rule: return [inList ? '***' : '---']
    case N.code_block: return codeLines(node)
    case N.table: return tableLines(node)
    case N.blockquote: return blocksLines(node, false).map((line) => (line ? `> ${line}` : '>'))
    default: return listLines(node)
  }
}

const isList = (node) => node.type === N.bullet_list || node.type === N.ordered_list

function blocksLines(parent, inList) {
  const out = []
  let prev = null
  parent.forEach((node) => {
    const lines = blockLines(node, inList)
    if (!lines.length) return
    const close = prev && (prev.type === N.heading || (prev.type === N.paragraph && isList(node)
      && !(out[out.length - 1].includes('|') && TABLE_DIVIDER.test(lines[0]))))
    if (prev && !close) out.push('')
    out.push(...lines)
    prev = node
  })
  return out
}

export function docToMarkdown(doc) {
  return blocksLines(doc, false).join('\n')
}

export function joinLists(tr) {
  for (;;) {
    let at = -1
    tr.doc.descendants((node, pos, parent, index) => {
      if (at >= 0) return false
      if (index > 0 && isList(node) && parent.child(index - 1).type === node.type) at = pos
      return !node.isTextblock
    })
    if (at < 0) return tr
    tr.join(at)
  }
}

export function needsTail(doc) {
  return [N.table, N.code_block, N.horizontal_rule, N.blockquote].includes(doc.lastChild.type)
}

export function withTail(doc) {
  return needsTail(doc) ? doc.copy(doc.content.append(Fragment.from(N.paragraph.create()))) : doc
}
