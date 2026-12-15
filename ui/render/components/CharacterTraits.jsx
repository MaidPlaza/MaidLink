import React, { useEffect, useState } from 'react'
import { EntriesLock } from './CharacterEntries'
import { api } from '../../lib/api'

const KIND_RU = { strength: 'сильная сторона', vulnerability: 'уязвимость', quirk: 'причуда' }

function kindLabel(t) {
  if (t.excess) return 'перегиб оси'
  const base = KIND_RU[t.kind] || t.kind
  return t.special ? `особая ${base}` : base
}

const HOOK_LABEL = { quirk: 'что попробовать', strength: 'как опереться', vulnerability: 'что помогает' }

function TraitHook({ text, kind }) {
  if (!text) return null
  return (
    <div className="character-trait-hook">
      <span className="character-trait-hook-label">{HOOK_LABEL[kind] || HOOK_LABEL.quirk}</span>
      {text}
    </div>
  )
}

function TraitStruck({ trait }) {
  const hit = trait.struck
  if (!hit) return null
  const word = trait.kind === 'strength' ? 'в ударе' : 'задета'
  const help = trait.kind === 'strength'
    ? 'Сильной стороне недавно дали проявиться, и сейчас она заметнее обычного.'
    : 'Уязвимость недавно задели, и сейчас она острее обычного. Острота сойдёт сама — или сразу, если сделать то, что помогает.'
      + (trait.innate ? ' Сама уязвимость врождённая и никуда не уходит.' : '')
  return (
    <div className="character-trait-struck" title={hit.source ? `${help}\nЧто случилось: ${hit.source}` : help}>
      {word}
    </div>
  )
}

const CHARGE_HELP = {
  quirk: 'Запас — в разговорах. Разговор, где причуда была в ходу, восполняет его; любой другой убавляет на один.',
  strength: 'Запас — в разговорах. Разговор, где на сильную сторону опёрлись, восполняет его; любой другой убавляет на один.',
  vulnerability: 'Запас — в разговорах. Его восполняет разговор, где уязвимость снова задели; спокойный убавляет на один, а помощь — на три.',
}

function acquiredNote(t) {
  const parts = []
  const date = t.activated_at ? fmtDate(t.activated_at) : ''
  if (date) parts.push(date)
  if (t.grew_from) parts.push(`выросла из «${t.grew_from}»`)
  if (typeof t.charge === 'number' && typeof t.charge_max === 'number') {
    parts.push(`запас ${t.charge} из ${t.charge_max}${t.weak ? ' — слабеет' : ''}`)
  }
  return parts.join(' · ')
}

function fmtDate(sec) {
  const n = Number(sec)
  if (!n) return ''
  return new Date(n * 1000).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })
}

export default function CharacterTraits({ section }) {
  const rateNote = (() => {
    const r = section && typeof section.goal_rate === 'number' ? section.goal_rate : null
    if (r == null) return 'тянет медленно'
    const pct = Math.round(r * 1000) / 10
    const stage = section.goal_stage_label ? ` при уважении ${section.goal_stage_label}` : ''
    return r <= 0
      ? `сейчас не действует${stage}`
      : `${pct}% за сессию${stage}${section.goal_override ? ', перекрывает встречный сигнал' : ''}`
  })()
  const poleTitle = (hint, wish) => (hint
    ? `Что тянет сюда: ${hint}\nКлик — пожелание (одно на все оси; ${rateNote}): ${wish}`
    : `пожелание: ${wish}`)
  const [goals, setGoals] = useState({})
  useEffect(() => {
    const next = {}
    for (const ax of (section && section.axes) || []) next[ax.key] = Number(ax.goal) || 0
    setGoals(next)
  }, [section])
  if (!section) return <div className="character-entries-empty">…</div>
  if (!section.unlocked) return <EntriesLock section={section} />
  const axes = section.axes || []
  const traits = section.traits || []
  const emerging = section.emerging || []
  const toggleGoal = async (ax, dir) => {
    const cur = goals[ax.key] || 0
    const want = cur === dir ? 0 : dir
    const prev = goals
    setGoals(() => (want ? { [ax.key]: want } : {}))
    try {
      const r = await api.setAxisGoal(ax.key, want)
      if (r && r.goals && typeof r.goals === 'object') setGoals({ ...r.goals })
      else if (r && typeof r.goal === 'number') setGoals((g) => ({ ...g, [ax.key]: r.goal }))
    } catch (e) {
      setGoals(prev)
    }
  }
  return (
    <div className="character-traits">
      {axes.length === 0 ? (
        <div className="character-entries-empty">Оси характера ещё не заданы.</div>
      ) : (
        <div className="character-axes">
          {axes.map((ax) => {
            const pct = Math.round(Math.max(0, Math.min(1, Number(ax.value) || 0)) * 100)
            const norm = ax.norm == null ? null : Math.round(Math.max(0, Math.min(1, Number(ax.norm))) * 100)
            const goal = goals[ax.key] || 0
            return (
              <div className="character-axis" key={ax.key}>
                <div className="character-axis-head">
                  <span className="character-axis-label">{ax.label}</span>
                  <span className="character-axis-percent">
                    {pct}%{norm != null && norm !== pct ? ` · норма ${norm}%` : ''}
                  </span>
                </div>
                <div className="character-axis-track" role="img"
                  aria-label={`${ax.label}: ${pct}% (${ax.left} → ${ax.right})`}>
                  <div className="character-axis-fill" style={{ width: `${pct}%` }} />
                  <div className="character-axis-dot" style={{ left: `${pct}%` }} />
                </div>
                <div className="character-axis-poles">
                  <span role="button" tabIndex={0}
                    title={goal === -1 ? 'снять пожелание' : poleTitle(ax.hint_down, ax.wish_down || ax.left)}
                    onClick={() => toggleGoal(ax, -1)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') toggleGoal(ax, -1) }}>
                    {goal === -1 ? '◀ ' : ''}{ax.left}
                  </span>
                  <span role="button" tabIndex={0}
                    title={goal === 1 ? 'снять пожелание' : poleTitle(ax.hint_up, ax.wish_up || ax.right)}
                    onClick={() => toggleGoal(ax, 1)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') toggleGoal(ax, 1) }}>
                    {ax.right}{goal === 1 ? ' ▶' : ''}
                  </span>
                </div>
              </div>
            )
          })}
        </div>
      )}
      <div className="character-traits-title">Свойства</div>
      {traits.length === 0 ? (
        <div className="character-entries-empty">Свойств пока нет.</div>
      ) : (
        <div className="character-trait-list">
          {traits.map((t) => (
            <div className={`character-trait is-${t.kind || 'vulnerability'}${t.special ? ' is-special' : ''}${t.excess ? ' is-excess' : ''}`} key={t.id}>
              <div className="character-entry-meta">
                <span className="character-trait-kind">{kindLabel(t)}</span>
                {t.excess
                  ? <span className="character-entry-date"
                      title="Действует сам, пока ось на краю. Уйдёт, когда ось отойдёт от края.">пока ось на краю</span>
                  : (t.innate
                    ? <span className="character-entry-date character-trait-innate">врождённая</span>
                    : (acquiredNote(t)
                      ? <span className="character-entry-date"
                          title={typeof t.charge === 'number'
                            ? (CHARGE_HELP[t.kind] || CHARGE_HELP.quirk)
                            : undefined}>{acquiredNote(t)}</span>
                      : null))}
              </div>
              <div className="character-entry-text">{t.text || t.id}</div>
              <TraitStruck trait={t} />
              {t.description ? <div className="character-trait-source">{t.description}</div> : null}
              <TraitHook text={t.hook} kind={t.kind} />
            </div>
          ))}
        </div>
      )}
      {emerging.length === 0 ? null : (
        <>
          <div className="character-traits-title">Проклёвывается</div>
          <div className="character-emerging-note">
            За разговор — не больше одной отметки на вид; без подкрепления отметки гаснут. Собраны
            все — свойство приходит, если есть место, иначе ждёт, пока носимое ослабеет.
          </div>
          <div className="character-emerging-list">
            {emerging.map((e) => {
              const need = Math.max(1, Number(e.need) || 1)
              const marks = Math.max(0, Math.min(need, Number(e.marks) || 0))
              return (
                <div className={`character-emerging is-${e.kind || 'quirk'}${e.special ? ' is-special' : ''}`} key={e.id}>
                  <div className="character-entry-meta">
                    <span className="character-trait-kind">{kindLabel({ kind: e.kind || 'quirk', special: e.special })}</span>
                  </div>
                  <div className="character-emerging-head">
                    <span className="character-emerging-text">{e.text || e.id}</span>
                    <span className="character-emerging-progress" role="img"
                      aria-label={e.ready ? 'отметки собраны, ждёт места' : `отметок ${marks} из ${need}`}
                      title={e.ready
                        ? 'Отметки собраны. Место освободится, когда приобретённое свойство того же вида уйдёт или ослабеет.'
                        : `отметок ${marks} из ${need}`}>
                      <span className="character-emerging-pips">
                        {Array.from({ length: need }, (_, i) => (
                          <span className={`character-emerging-pip${i < marks ? ' is-filled' : ''}`} key={i} />
                        ))}
                      </span>
                      <span className="character-emerging-count">{e.ready ? 'ждёт места' : `${marks}/${need}`}</span>
                    </span>
                  </div>
                  <TraitHook text={e.hook} kind={e.kind || 'quirk'} />
                </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
