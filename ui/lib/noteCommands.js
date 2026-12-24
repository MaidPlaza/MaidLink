import { chainCommands, createParagraphNear, deleteSelection, exitCode, joinBackward, joinForward, lift, liftEmptyBlock, newlineInCode, selectAll, selectNodeBackward, selectNodeForward, setBlockType, splitBlock, toggleMark } from 'prosemirror-commands'
import { redo, undo } from 'prosemirror-history'
import { InputRule, inputRules, undoInputRule } from 'prosemirror-inputrules'
import { Fragment } from 'prosemirror-model'
import { liftListItem, sinkListItem, splitListItem, wrapRangeInList } from 'prosemirror-schema-list'
import { Plugin, Selection, TextSelection } from 'prosemirror-state'
import {
  addColumnAfter, addRow, deleteColumn, deleteRow, deleteTable, goToNextCell, isInTable, selectedRect,
} from 'prosemirror-tables'
import { bareUrl } from './markdown.js'
import { joinLists, needsTail, noteSchema } from './noteDoc.js'

const N = noteSchema.nodes
const M = noteSchema.marks
const MAX_LIST_DEPTH = 6
const WORD = /[\p{L}\p{N}]/u

const isList = (node) => node.type === N.bullet_list || node.type === N.ordered_list
const isPlainText = (node) => node.type === N.paragraph || node.type === N.heading

function itemAround($pos) {
  for (let d = $pos.depth; d > 0; d -= 1) {
    if ($pos.node(d).type === N.list_item) return { node: $pos.node(d), pos: $pos.before(d), depth: d }
  }
  return null
}

function itemsIn(state) {
  const out = []
  const { from, to } = state.selection
  state.doc.nodesBetween(from, to, (node, pos, parent) => {
    if (!node.isTextblock || parent.type !== N.list_item) return
    const at = state.doc.resolve(pos)
    const item = { node: parent, pos: at.before() }
    if (!out.some((x) => x.pos === item.pos)) out.push(item)
  })
  return out
}

function inBlock(state, type) {
  let found = false
  const { from, to } = state.selection
  state.doc.nodesBetween(from, to, (node) => { if (node.type === type) found = true })
  return found
}

const noLists = (state) => isInTable(state) || inBlock(state, N.table) || inBlock(state, N.code_block)

export function describe(state) {
  const { $from, empty, from, to } = state.selection
  const item = itemAround($from)
  const list = item ? $from.node(item.depth - 1).type : null
  const task = !!item && item.node.attrs.checked !== null
  return {
    table: isInTable(state),
    head: isInTable(state) && selectedRect(state).top === 0,
    list: !!item,
    code: $from.parent.type === N.code_block,
    task,
    bullet: list === N.bullet_list && !task,
    ordered: list === N.ordered_list && !task,
    heading: $from.parent.type === N.heading,
    strong: empty ? !!M.strong.isInSet(state.storedMarks || $from.marks())
      : state.doc.rangeHasMark(from, to, M.strong),
  }
}

function wrapSelection(tr, type) {
  tr.setBlockType(tr.selection.from, tr.selection.to, N.paragraph)
  const range = tr.selection.$from.blockRange(tr.selection.$to)
  return !!range && wrapRangeInList(tr, range, type)
}

export function toggleTask(state, dispatch) {
  if (noLists(state)) return false
  const items = itemsIn(state)
  const tr = state.tr
  if (items.length) {
    const off = items.every((it) => it.node.attrs.checked !== null)
    for (const it of items) tr.setNodeAttribute(it.pos, 'checked', off ? null : it.node.attrs.checked ?? false)
  } else {
    if (!wrapSelection(tr, N.bullet_list)) return false
    for (const it of itemsIn({ selection: tr.selection, doc: tr.doc })) tr.setNodeAttribute(it.pos, 'checked', false)
  }
  if (dispatch) dispatch(tr.scrollIntoView())
  return true
}

export const toggleList = (type) => (state, dispatch) => {
  if (noLists(state)) return false
  const items = itemsIn(state)
  const tr = state.tr
  if (!items.length) {
    if (!wrapSelection(tr, type)) return false
  } else {
    const item = itemAround(state.selection.$from) || items[0]
    const $item = state.doc.resolve(item.pos)
    const tasks = items.filter((it) => it.node.attrs.checked !== null)
    if ($item.parent.type === type && !tasks.length) return liftListItem(N.list_item)(state, dispatch)
    for (const it of tasks) tr.setNodeAttribute(it.pos, 'checked', null)
    if ($item.parent.type !== type) tr.setNodeMarkup($item.before(), type)
  }
  if (dispatch) dispatch(tr.scrollIntoView())
  return true
}

export function toggleCheckAt(state, dispatch, pos) {
  const node = state.doc.nodeAt(pos)
  if (!node || node.type !== N.list_item || node.attrs.checked === null) return false
  if (dispatch) dispatch(state.tr.setNodeAttribute(pos, 'checked', !node.attrs.checked))
  return true
}

export function toggleCheck(state, dispatch) {
  const tasks = itemsIn(state).filter((it) => it.node.attrs.checked !== null)
  if (!tasks.length) return toggleTask(state, dispatch)
  const done = !tasks.every((it) => it.node.attrs.checked)
  const tr = state.tr
  for (const it of tasks) tr.setNodeAttribute(it.pos, 'checked', done)
  if (dispatch) dispatch(tr)
  return true
}

function splitItem(state, dispatch) {
  const { $from } = state.selection
  const atStart = $from.parentOffset === 0 && $from.parent.content.size > 0 && $from.index(-1) === 0
  const checked = $from.depth > 1 ? $from.node(-1).attrs.checked : null
  return splitListItem(N.list_item)(state, dispatch && ((tr) => {
    const item = itemAround(tr.selection.$from)
    const above = item && tr.doc.resolve(item.pos).nodeBefore
    if (above) {
      const abovePos = item.pos - above.nodeSize
      const task = above.attrs.checked !== null
      if (atStart) {
        if (task) tr.setNodeAttribute(abovePos, 'checked', false)
        tr.setNodeAttribute(item.pos, 'checked', checked)
      } else tr.setNodeAttribute(item.pos, 'checked', task ? false : null)
    }
    dispatch(tr)
  }))
}

function sink(state, dispatch) {
  const { $from } = state.selection
  if (!itemAround($from)) return false
  let depth = 0
  for (let d = $from.depth; d > 0; d -= 1) if ($from.node(d).type === N.list_item) depth += 1
  if (depth < MAX_LIST_DEPTH) sinkListItem(N.list_item)(state, dispatch)
  return true
}

function unsink(state, dispatch) {
  const item = itemAround(state.selection.$from)
  if (!item) return false
  if (item.depth > 2 && state.selection.$from.node(item.depth - 2).type === N.list_item) {
    liftListItem(N.list_item)(state, dispatch)
  }
  return true
}

const cellPos = (rect, row, col) => rect.tableStart + rect.map.map[row * rect.map.width + col]

function selectCell(tr, pos) {
  const cell = tr.doc.nodeAt(pos)
  return tr.setSelection(TextSelection.create(tr.doc, pos + 1 + cell.content.size))
}

function selectBelow(tr, tableStart) {
  const after = tableStart - 1 + tr.doc.nodeAt(tableStart - 1).nodeSize
  const next = tr.doc.resolve(after).nodeAfter
  if (next && next.type !== N.horizontal_rule) return tr.setSelection(Selection.near(tr.doc.resolve(after), 1))
  return tr.setSelection(TextSelection.create(tr.insert(after, N.paragraph.create()).doc, after + 1))
}

const rowIsEmpty = (row) => {
  let empty = true
  row.forEach((cell) => { if (cell.textContent.trim()) empty = false })
  return empty
}

function enterInTable(state, dispatch) {
  if (!isInTable(state)) return false
  if (!dispatch) return true
  const rect = selectedRect(state)
  const row = rect.bottom - 1
  const tr = state.tr
  if (rect.bottom < rect.map.height) selectCell(tr, cellPos(rect, rect.bottom, rect.left))
  else if (row > 0 && rowIsEmpty(rect.table.child(row))) {
    const start = rect.map.map[row * rect.map.width] - 1 + rect.tableStart
    tr.delete(start, start + rect.table.child(row).nodeSize)
    selectBelow(tr, rect.tableStart)
  } else addRowBelow(tr, rect, rect.left)
  dispatch(tr.scrollIntoView())
  return true
}

function addRowBelow(tr, rect, col) {
  addRow(tr, rect, rect.bottom)
  const table = tr.doc.nodeAt(rect.tableStart - 1)
  let pos = rect.tableStart
  for (let i = 0; i < rect.bottom; i += 1) pos += table.child(i).nodeSize
  pos += 1
  for (let i = 0; i < col; i += 1) pos += table.child(rect.bottom).child(i).nodeSize
  return selectCell(tr, pos)
}

function tabInTable(state, dispatch) {
  if (!isInTable(state)) return false
  if (goToNextCell(1)(state, dispatch)) return true
  if (dispatch) dispatch(addRowBelow(state.tr, selectedRect(state), 0).scrollIntoView())
  return true
}

const arrowInTable = (dir) => (state, dispatch, view) => {
  if (!isInTable(state) || !state.selection.$cursor) return false
  if (view && !view.endOfTextblock(dir > 0 ? 'down' : 'up')) return false
  if (!dispatch) return true
  const rect = selectedRect(state)
  const row = dir > 0 ? rect.bottom : rect.top - 1
  const tr = state.tr
  if (row >= 0 && row < rect.map.height) selectCell(tr, cellPos(rect, row, rect.left))
  else if (dir > 0) selectBelow(tr, rect.tableStart)
  else {
    const start = rect.tableStart - 1
    const above = Selection.findFrom(tr.doc.resolve(start), -1, true)
    tr.setSelection(above || TextSelection.create(tr.insert(start, N.paragraph.create()).doc, start + 1))
  }
  dispatch(tr.scrollIntoView())
  return true
}

function rowAfter(state, dispatch) {
  if (!isInTable(state)) return false
  const rect = selectedRect(state)
  if (dispatch) dispatch(addRowBelow(state.tr, rect, rect.left).scrollIntoView())
  return true
}

function removeRow(state, dispatch) {
  if (!isInTable(state)) return false
  if (selectedRect(state).top === 0) return false
  return deleteRow(state, dispatch)
}

function removeColumn(state, dispatch) {
  if (!isInTable(state)) return false
  const rect = selectedRect(state)
  if (rect.left === 0 && rect.right === rect.map.width) return deleteTable(state, dispatch)
  return deleteColumn(state, dispatch)
}

export function insertTable(state, dispatch) {
  if (isInTable(state)) return false
  const row = (type) => N.table_row.create(null, [type.create(), type.create()])
  const table = N.table.create(null, [row(N.table_header), row(N.table_cell), row(N.table_cell)])
  const { $to } = state.selection
  if (!$to.depth) return false
  const empty = $to.depth === 1 && $to.parent.type === N.paragraph && !$to.parent.content.size
  const tr = state.tr
  const at = empty ? $to.before(1) : $to.after(1)
  tr.replaceWith(at, empty ? $to.after(1) : at, table)
  if (dispatch) dispatch(selectCell(tr, at + 2).scrollIntoView())
  return true
}

export function toggleHeading(state, dispatch) {
  const { $from } = state.selection
  if ($from.parent.type === N.heading) return setBlockType(N.paragraph)(state, dispatch)
  if (itemAround($from) || noLists(state)) return false
  return setBlockType(N.heading, { level: 2 })(state, dispatch)
}

function lineBreak(state, dispatch) {
  if (state.selection.$from.parent.type !== N.paragraph) return true
  if (dispatch) dispatch(state.tr.replaceSelectionWith(N.hard_break.create()).scrollIntoView())
  return true
}

function codeToParagraph(state, dispatch, $cursor) {
  const nodes = $cursor.parent.textContent.split('\n').flatMap((line, i) => [
    ...(i ? [N.hard_break.create()] : []), ...(line ? [noteSchema.text(line)] : [])])
  const tr = state.tr.replaceWith($cursor.before(), $cursor.after(), N.paragraph.create(null, nodes))
  if (dispatch) dispatch(tr.setSelection(TextSelection.create(tr.doc, $cursor.pos)).scrollIntoView())
  return true
}

function backspaceAtStart(state, dispatch) {
  const { $cursor } = state.selection
  if (!$cursor || $cursor.parentOffset > 0) return false
  if (isInTable(state)) return true
  const block = $cursor.parent
  if (block.type === N.heading) return setBlockType(N.paragraph)(state, dispatch)
  if (block.type === N.code_block) return codeToParagraph(state, dispatch, $cursor)
  const parent = $cursor.node(-1)
  const index = $cursor.index(-1)
  if (index === 0) {
    if (parent.type === N.list_item) return liftListItem(N.list_item)(state, dispatch)
    return parent.type === N.blockquote ? lift(state, dispatch) : false
  }
  const before = parent.child(index - 1)
  if (isPlainText(before)) return false
  const start = $cursor.before()
  const tr = state.tr
  if (before.type === N.horizontal_rule) tr.delete(start - before.nodeSize, start)
  else {
    const $end = Selection.findFrom(state.doc.resolve(start), -1, true)?.$head
    if (!$end) return false
    const joins = isPlainText($end.parent)
    if (joins || (!block.content.size && index < parent.childCount - 1)) tr.delete(start, start + block.nodeSize)
    if (joins) tr.insert($end.pos, block.content)
    tr.setSelection(TextSelection.create(tr.doc, $end.pos))
  }
  if (dispatch) dispatch(tr.scrollIntoView())
  return true
}

function deleteAtEnd(state, dispatch) {
  const { $cursor } = state.selection
  if (!$cursor || $cursor.parentOffset < $cursor.parent.content.size) return false
  if (isInTable(state)) return true
  if ($cursor.depth < 2 || $cursor.node(-1).type !== N.list_item) return false
  const [item, list] = [$cursor.node(-1), $cursor.node(-2)]
  const next = list.maybeChild($cursor.index(-2) + 1)
  if ($cursor.index(-1) < item.childCount - 1 || !next || next.firstChild.type !== $cursor.parent.type) return false
  const end = $cursor.after(-1)
  if (dispatch) dispatch(state.tr.join(end).join(end - 1).scrollIntoView())
  return true
}

const inCode = (cmd) => (state, dispatch) => (state.selection.$from.parent.type === N.code_block ? cmd(state, dispatch) : false)
const indentCode = (state, dispatch) => { if (dispatch) dispatch(state.tr.insertText('  ').scrollIntoView()); return true }

const enter = chainCommands(newlineInCode, enterInTable, splitItem, createParagraphNear, liftEmptyBlock, splitBlock)
const backspace = chainCommands(undoInputRule, deleteSelection, backspaceAtStart, joinBackward, selectNodeBackward)
const del = chainCommands(deleteSelection, deleteAtEnd, joinForward, selectNodeForward)

export const noteKeys = {
  Enter: enter,
  'Shift-Enter': chainCommands(newlineInCode, lineBreak),
  'Mod-Enter': chainCommands(exitCode, toggleCheck),
  Backspace: backspace,
  'Shift-Backspace': backspace,
  'Mod-Backspace': backspace,
  Delete: del,
  'Mod-Delete': del,
  ArrowUp: arrowInTable(-1),
  ArrowDown: arrowInTable(1),
  Tab: chainCommands(inCode(indentCode), tabInTable, sink),
  'Shift-Tab': chainCommands((state, dispatch) => isInTable(state) && (goToNextCell(-1)(state, dispatch) || true), unsink),
  'Mod-b': toggleMark(M.strong),
  'Mod-i': toggleMark(M.em),
  'Mod-Shift-x': toggleMark(M.del),
  'Mod-z': undo,
  'Mod-y': redo,
  'Mod-Shift-z': redo,
  'Mod-a': selectAll,
}

export const noteActions = {
  task: toggleTask,
  bullet: toggleList(N.bullet_list),
  ordered: toggleList(N.ordered_list),
  heading: toggleHeading,
  strong: toggleMark(M.strong),
  table: insertTable,
  rowAdd: rowAfter,
  columnAdd: addColumnAfter,
  rowRemove: removeRow,
  columnRemove: removeColumn,
  tableRemove: deleteTable,
}

function plainStart(state, start) {
  const $start = state.doc.resolve(start)
  return $start.parent.type === N.paragraph && $start.node(-1).type !== N.list_item ? $start : null
}

const listRule = (regexp, type, attrs) => new InputRule(regexp, (state, match, start, end) => {
  if (!plainStart(state, start)) return null
  const tr = state.tr.delete(start, end)
  const $start = tr.doc.resolve(start)
  return wrapRangeInList(tr, $start.blockRange(), type, attrs?.(match)) ? tr : null
}, { inCodeMark: false })

const taskRule = new InputRule(/^\[([ xXхХ]?)\]\s$/, (state, match, start, end) => {
  const $at = state.doc.resolve(start)
  if ($at.parent.type !== N.paragraph) return null
  const tr = state.tr.delete(start, end)
  if ($at.node(-1).type !== N.list_item) {
    if (!wrapRangeInList(tr, tr.doc.resolve(start).blockRange(), N.bullet_list)) return null
  } else if ($at.index(-1) > 0) return null
  const item = itemAround(tr.selection.$from)
  return item ? tr.setNodeAttribute(item.pos, 'checked', !!match[1].trim()) : null
}, { inCodeMark: false })

const headingRule = new InputRule(/^(#{1,6})\s$/, (state, match, start, end) => (plainStart(state, start)
  ? state.tr.delete(start, end).setBlockType(start, start, N.heading, { level: match[1].length }) : null))

const quoteRule = new InputRule(/^\s*>\s$/, (state, _match, start, end) => {
  if (!plainStart(state, start)) return null
  const tr = state.tr.delete(start, end)
  return tr.wrap(tr.doc.resolve(start).blockRange(), [{ type: N.blockquote }])
})

const codeRule = new InputRule(/^```$/, (state, _match, start, end) => (plainStart(state, start)
  ? state.tr.delete(start, end).setBlockType(start, start, N.code_block) : null))

const ruleRule = new InputRule(/^---$/, (state, _match, start) => {
  const $start = plainStart(state, start)
  if (!$start || $start.parent.content.size !== 2) return null
  const tr = state.tr.replaceWith($start.before(), $start.after(), [N.horizontal_rule.create(), N.paragraph.create()])
  return tr.setSelection(TextSelection.create(tr.doc, $start.before() + 2))
})

const markRule = (regexp, type) => new InputRule(regexp, (state, match, start, end) => {
  const [, delim, inner] = match
  const from = start + delim.length
  const tr = state.tr.delete(from + inner.length, end).delete(start, from)
  return tr.addMark(start, start + inner.length, type.create()).removeStoredMark(type)
}, { inCodeMark: false })

const typingRules = inputRules({
  rules: [
    listRule(/^\s*[-+*]\s$/, N.bullet_list),
    listRule(/^(\d{1,2})[.)]\s$/, N.ordered_list, (match) => ({ start: Number(match[1]) })),
    taskRule, headingRule, quoteRule, codeRule, ruleRule,
    markRule(/(?<![*\\])(\*\*)([^\s*](?:[^*]*[^\s*])?)\*\*$/, M.strong),
    markRule(/(?<![*\\\p{L}\p{N}])(\*)([^\s*](?:[^*]*[^\s*])?)\*$/u, M.em),
    markRule(/(?<![~\\])(~~)([^\s~](?:[^~]*[^\s~])?)~~$/, M.del),
    markRule(/(?<![`\\])(`)([^`]+)`$/, M.code),
  ],
})

function tidyTables(tr) {
  tr.doc.descendants((table, tablePos) => {
    if (table.type !== N.table) return !table.isTextblock
    const head = table.firstChild
    table.forEach((row, rowPos, r) => row.forEach((cell, pos, c) => {
      const type = r === 0 ? N.table_header : N.table_cell
      const align = head.maybeChild(c)?.attrs.align ?? ''
      const a = cell.attrs
      if (cell.type === type && a.align === align && a.colspan === 1 && a.rowspan === 1 && !a.colwidth) return
      tr.setNodeMarkup(tablePos + 1 + rowPos + 1 + pos, type, { align })
    }))
    return false
  })
}

function tidyLinks(tr) {
  tr.doc.descendants((node, pos) => {
    if (!node.isTextblock) return true
    if (node.type === N.code_block) return false
    let text = ''
    const have = []
    const taken = []
    node.forEach((child, from) => {
      text += child.isText ? child.text : '\n'
      const link = M.link.isInSet(child.marks)
      const to = from + child.nodeSize
      if (link?.attrs.auto) {
        const last = have[have.length - 1]
        if (last && last.to === from && last.href === link.attrs.href) last.to = to
        else have.push({ from, to, href: link.attrs.href })
      } else if (link || M.code.isInSet(child.marks)) taken.push({ from, to })
    })
    const want = []
    for (let i = text.indexOf('http'); i >= 0;) {
      const url = WORD.test(text[i - 1] || '') ? null : bareUrl(text, i)
      const to = i + (url ? url.length : 1)
      if (url && !taken.some((t) => t.from < to && i < t.to)) want.push({ from: i, to, href: url })
      i = text.indexOf('http', to)
    }
    if (JSON.stringify(have) === JSON.stringify(want)) return false
    for (const x of have) tr.removeMark(pos + 1 + x.from, pos + 1 + x.to, M.link)
    for (const x of want) tr.addMark(pos + 1 + x.from, pos + 1 + x.to, M.link.create({ href: x.href, auto: true }))
    return false
  })
}

const tidy = new Plugin({
  appendTransaction(trs, _old, state) {
    if (!trs.some((t) => t.docChanged)) return null
    const tr = state.tr
    joinLists(tr)
    tidyTables(tr)
    if (!trs.some((t) => t.getMeta('composition'))) tidyLinks(tr)
    if (needsTail(tr.doc)) tr.insert(tr.doc.content.size, N.paragraph.create())
    if (!tr.docChanged) return null
    return state.storedMarks ? tr.ensureMarks(state.storedMarks) : tr
  },
})

export const notePlugins = [typingRules, tidy]

const blockText = new WeakMap()
function textOfBlock(node, toText) {
  if (!blockText.has(node)) blockText.set(node, toText(N.doc.create(null, node)))
  return blockText.get(node)
}

export function graft(current, fresh, toText) {
  const [own, next] = [current, fresh].map((doc) => { const out = []; doc.forEach((n) => out.push(n)); return out })
  const key = (node) => textOfBlock(node, toText)
  const blank = (node) => node.type === N.paragraph && !key(node)
  const wanted = next.filter((n) => !blank(n))
  let a = 0
  let b = 0
  while (a < own.length && b < wanted.length) {
    if (blank(own[a])) a += 1
    else if (key(own[a]) === key(wanted[b])) { a += 1; b += 1 } else break
  }
  while (b < wanted.length && a > 0 && blank(own[a - 1])) a -= 1
  let ea = own.length
  let eb = wanted.length
  while (ea > a) {
    if (blank(own[ea - 1])) ea -= 1
    else if (eb > b && key(own[ea - 1]) === key(wanted[eb - 1])) { ea -= 1; eb -= 1 } else break
  }
  const nodes = [...own.slice(0, a), ...wanted.slice(b, eb), ...own.slice(ea)]
  if (!nodes.length || needsTail(N.doc.create(null, nodes))) nodes.push(N.paragraph.create())
  return N.doc.create(null, Fragment.from(nodes))
}

export function replaceDoc(tr, next) {
  const start = tr.doc.content.findDiffStart(next.content)
  if (start === null) return tr
  let { a, b } = tr.doc.content.findDiffEnd(next.content)
  const overlap = start - Math.min(a, b)
  if (overlap > 0) { a += overlap; b += overlap }
  return tr.replace(start, a, next.slice(start, b))
}
