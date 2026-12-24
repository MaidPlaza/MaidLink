import { closeHistory, history, isHistoryTransaction } from 'prosemirror-history'
import { keymap } from 'prosemirror-keymap'
import { Fragment, Slice } from 'prosemirror-model'
import { EditorState, Plugin, Selection } from 'prosemirror-state'
import { isInTable, tableEditing } from 'prosemirror-tables'
import { Decoration, DecorationSet, EditorView } from 'prosemirror-view'
import { describe, graft, noteActions, noteKeys, notePlugins, replaceDoc, toggleCheckAt } from './noteCommands.js'
import { docFromMarkdown, docToMarkdown, noteSchema, withTail } from './noteDoc.js'

const N = noteSchema.nodes
const SVG = 'http://www.w3.org/2000/svg'

class ItemView {
  constructor(node, view, getPos) {
    this.node = node
    this.dom = document.createElement('li')
    if (node.attrs.checked === null) {
      this.contentDOM = this.dom
      return
    }
    this.box = document.createElement('span')
    this.box.className = 'md-check'
    this.box.contentEditable = 'false'
    this.box.setAttribute('role', 'checkbox')
    const svg = document.createElementNS(SVG, 'svg')
    svg.setAttribute('viewBox', '0 0 12 12')
    svg.setAttribute('aria-hidden', 'true')
    const path = document.createElementNS(SVG, 'path')
    path.setAttribute('d', 'M2.6 6.3l2.3 2.3 4.5-5')
    svg.append(path)
    this.box.append(svg)
    this.box.addEventListener('mousedown', (e) => e.preventDefault())
    this.box.addEventListener('click', (e) => {
      e.preventDefault()
      if (e.button === 0) toggleCheckAt(view.state, (tr) => view.dispatch(tr.setMeta('check', true)), getPos())
    })
    this.contentDOM = document.createElement('div')
    this.contentDOM.className = 'md-item'
    this.dom.append(this.box, this.contentDOM)
    this.paint()
  }

  paint() {
    const { checked } = this.node.attrs
    this.dom.className = `md-task${checked ? ' is-checked' : ''}`
    this.box.setAttribute('aria-checked', String(checked))
    this.box.title = checked ? 'Снять отметку' : 'Отметить'
  }

  update(node) {
    if (node.type !== this.node.type || (node.attrs.checked === null) !== (this.node.attrs.checked === null)) return false
    this.node = node
    if (this.box) this.paint()
    return true
  }

  stopEvent(e) { return !!this.box && this.box.contains(e.target) }

  ignoreMutation(m) { return m.type !== 'selection' && !this.contentDOM.contains(m.target) }
}

class TableView {
  constructor(node) {
    this.node = node
    this.dom = document.createElement('div')
    this.dom.className = 'md-table'
    const table = document.createElement('table')
    this.contentDOM = document.createElement('tbody')
    table.append(this.contentDOM)
    this.dom.append(table)
  }

  update(node) { return node.type === this.node.type }

  ignoreMutation(m) { return m.type !== 'selection' && !this.contentDOM.contains(m.target) }
}

const placeholder = (text) => new Plugin({
  props: {
    decorations(state) {
      const first = state.doc.firstChild
      if (state.doc.childCount > 1 || first.type !== N.paragraph || first.content.size) return null
      return DecorationSet.create(state.doc, [
        Decoration.node(0, first.nodeSize, { class: 'is-placeholder', 'data-placeholder': text })])
    },
  },
})

const blocksOf = (content) => { try { return N.doc.createChecked(null, content) } catch { return null } }

function sliceToText(slice) {
  const { content } = slice
  const doc = blocksOf(content)
  if (!doc || (content.childCount === 1 && content.firstChild.isTextblock)) {
    return content.textBetween(0, content.size, '\n', '\n')
  }
  return docToMarkdown(doc)
}

function textToSlice(text) {
  const { content } = docFromMarkdown(text)
  const open = (node) => (node.type === N.paragraph ? 1 : 0)
  return new Slice(content, open(content.firstChild), open(content.lastChild))
}

function pasteIntoCell(view, slice) {
  const nodes = []
  slice.content.descendants((node) => {
    if (node.isTextblock && nodes.length) nodes.push(noteSchema.text(' '))
    if (node.isText) nodes.push(noteSchema.text(node.text.replace(/\s+/g, ' '), node.marks))
    else if (node.type === N.hard_break) nodes.push(noteSchema.text(' '))
  })
  if (!nodes.length) return true
  const { from, to } = view.state.selection
  view.dispatch(view.state.tr.replaceWith(from, to, Fragment.from(nodes)).scrollIntoView().setMeta('paste', true))
  return true
}

const hasCells = (slice) => {
  let found = false
  slice.content.descendants((n) => { if (n.type === N.table_row) found = true })
  return found
}

export function createNoteEditor({ mount, text, limit, hint = '', label = '', onChange, onState, onBlur }) {
  let raw = text
  let full = false
  let visited = false
  let last = ''

  const guard = new Plugin({
    filterTransaction(tr, state) {
      if (!tr.docChanged || tr.getMeta('remote') || isHistoryTransaction(tr)) return true
      const after = docToMarkdown(tr.doc).length
      const fits = after <= limit || after <= docToMarkdown(state.doc).length
      if (full === fits) { full = !fits; queueMicrotask(report) }
      return fits
    },
  })

  const view = new EditorView(mount, {
    state: EditorState.create({
      doc: withTail(docFromMarkdown(text)),
      plugins: [guard, ...notePlugins, keymap({ ...noteKeys, Escape: leave }), history(), tableEditing(), placeholder(hint)],
    }),
    nodeViews: {
      list_item: (node, v, getPos) => new ItemView(node, v, getPos),
      table: (node) => new TableView(node),
    },
    attributes: { class: 'widget-note-doc', role: 'textbox', 'aria-multiline': 'true', 'aria-label': label, spellcheck: 'false' },
    clipboardTextSerializer: sliceToText,
    clipboardTextParser: (pasted, _$context, plain) => (plain ? null : textToSlice(pasted)),
    handlePaste: (v, _e, slice) => (isInTable(v.state) && !hasCells(slice) ? pasteIntoCell(v, slice) : false),
    handleClick(v, pos, e) {
      if (!e.ctrlKey && !e.metaKey) return false
      const link = v.state.doc.resolve(pos).marks().find((m) => m.type.name === 'link')
        || v.state.doc.nodeAt(pos)?.marks.find((m) => m.type.name === 'link')
      if (!link) return false
      window.open(link.attrs.href, '_blank', 'noopener')
      return true
    },
    handleDOMEvents: {
      focus: () => { visited = true; report(); return false },
      blur: () => { onBlur?.(); return false },
      click: (_v, e) => { if (e.target.closest?.('a')) e.preventDefault(); return false },
    },
    dispatchTransaction(tr) {
      const { state, transactions } = view.state.applyTransaction(tr)
      view.updateState(state)
      if (transactions.some((t) => t.docChanged) && !tr.getMeta('remote')) onChange(!!tr.getMeta('check'))
      report()
    },
  })
  let same = docToMarkdown(view.state.doc)

  function leave() { view.dom.blur(); return true }

  function report() {
    if (view.isDestroyed) return
    const next = { ...(visited ? describe(view.state) : {}), full }
    const key = JSON.stringify(next)
    if (key !== last) { last = key; onState?.(next) }
  }
  report()

  function toNewLine() {
    const tr = view.state.tr
    const end = tr.doc.lastChild
    if (end.type !== N.paragraph || end.content.size) tr.insert(tr.doc.content.size, N.paragraph.create())
    view.dispatch(tr.setSelection(Selection.atEnd(tr.doc)))
  }

  return {
    getText() {
      const now = docToMarkdown(view.state.doc)
      return now === same ? raw : now
    },
    setText(next) {
      const doc = graft(view.state.doc, docFromMarkdown(next), docToMarkdown)
      const tr = replaceDoc(closeHistory(view.state.tr), doc)
      if (tr.docChanged) view.dispatch(tr.setMeta('addToHistory', false).setMeta('remote', true))
      raw = next
      same = docToMarkdown(view.state.doc)
    },
    run(name) {
      if (!visited && !isInTable(view.state)) toNewLine()
      noteActions[name]?.(view.state, view.dispatch, view)
      view.focus()
    },
    focus() {
      view.dispatch(view.state.tr.setSelection(Selection.atEnd(view.state.doc)).scrollIntoView())
      view.focus()
    },
    hasFocus: () => view.hasFocus(),
    destroy: () => view.destroy(),
  }
}
