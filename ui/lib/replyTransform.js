const INVISIBLE = /[­᠎​‌‎‏‪-‮⁠-⁤⁦-⁩﻿]/g

const CLEAN = {
  invisible: (s) => s.replace(INVISIBLE, ''),
  nfc: (s) => s.normalize('NFC'),
  spaces: (s) => s.replace(/[ \t]{2,}/g, ' ').replace(/[ \t]+(?=\n)/g, ''),
  ellipsis: (s) => s.replace(/(^|[^.])\.\.\.(?!\.)/g, '$1…'),
  dashes: (s) => s.replace(/(\S)[  ]-{1,2}[  ](?=\S)/g, '$1 — '),
  quotes: (s) => s.replace(/"([^"\n]+)"/g, '«$1»'),
}
const ORDER = ['invisible', 'nfc', 'spaces', 'ellipsis', 'dashes', 'quotes']

const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/

function applySet(s, set) {
  const clean = Array.isArray(set?.clean) ? set.clean : []
  for (const k of ORDER) if (clean.includes(k)) s = CLEAN[k](s)
  for (const r of Array.isArray(set?.replace) ? set.replace : []) {
    if (r && typeof r.from === 'string' && r.from) s = s.split(r.from).join(String(r.to ?? ''))
  }
  return s
}

export function transformReply(text, sets) {
  if (!text || typeof text !== 'string' || !Array.isArray(sets) || !sets.length) return text
  const parts = text.split(CODE)
  const last = parts.length - 1
  const trimEnd = sets.some((x) => Array.isArray(x?.clean) && x.clean.includes('spaces'))
  for (let i = 0; i < parts.length; i += 2) {
    let s = parts[i]
    for (const set of sets) s = applySet(s, set)
    parts[i] = i === last && trimEnd ? s.replace(/[ \t]+$/, '') : s
  }
  return parts.join('')
}
