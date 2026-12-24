import React from 'react'

const HEADINGS = ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']

function Inline({ nodes }) {
  return nodes.map((n, i) => {
    switch (n.type) {
      case 'text': return n.text
      case 'br': return <br key={i} />
      case 'code': return <code key={i}>{n.text}</code>
      case 'strong': return <strong key={i}><Inline nodes={n.children} /></strong>
      case 'em': return <em key={i}><Inline nodes={n.children} /></em>
      case 'del': return <del key={i}><Inline nodes={n.children} /></del>
      case 'link':
        return (
          <a key={i} href={n.href} title={n.href} target="_blank" rel="noopener noreferrer">
            <Inline nodes={n.children} />
          </a>
        )
      default: return null
    }
  })
}

function Item({ item }) {
  if (item.checked === null) return <li><Blocks blocks={item.blocks} /></li>
  return (
    <li className={`md-task${item.checked ? ' is-checked' : ''}`}>
      <span className="md-check" role="img" aria-label={item.checked ? 'Сделано' : 'Не сделано'}>
        <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.6 6.3l2.3 2.3 4.5-5" /></svg>
      </span>
      <Blocks blocks={item.blocks} />
    </li>
  )
}

function Blocks({ blocks }) {
  return blocks.map((b, i) => {
    switch (b.type) {
      case 'heading': {
        const Tag = HEADINGS[b.level - 1] || 'h6'
        return <Tag key={i}><Inline nodes={b.inline} /></Tag>
      }
      case 'paragraph': return <p key={i}><Inline nodes={b.inline} /></p>
      case 'rule': return <hr key={i} />
      case 'code': return <pre key={i}><code>{b.text}</code></pre>
      case 'quote': return <blockquote key={i}><Blocks blocks={b.blocks} /></blockquote>
      case 'list': {
        const Tag = b.ordered ? 'ol' : 'ul'
        return (
          <Tag key={i} start={b.ordered && b.start !== 1 ? b.start : undefined}>
            {b.items.map((item, k) => <Item key={k} item={item} />)}
          </Tag>
        )
      }
      case 'table':
        return (
          <div key={i} className="md-table">
            <table>
              <thead>
                <tr>
                  {b.head.map((cell, k) => (
                    <th key={k} style={{ textAlign: b.align[k] || undefined }}><Inline nodes={cell} /></th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {b.rows.map((row, r) => (
                  <tr key={r}>
                    {row.map((cell, k) => (
                      <td key={k} style={{ textAlign: b.align[k] || undefined }}><Inline nodes={cell} /></td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      default: return null
    }
  })
}

export default function MarkdownView({ blocks }) {
  return <Blocks blocks={blocks} />
}
