import { useEffect, useRef, useState } from 'react'
import { api } from '@/lib/api'

export const NEW = '__new__'
export const OTHER = '__other__'
export const LONG_LIST = 12

const same = (a, b) => String(a || '').toLowerCase() === String(b || '').toLowerCase()
const NO_EFFORT = { session: '', reflection: '', other: '' }

function isLocalAddress(base) {
  let h = ''
  try { h = new URL(String(base || '').trim()).hostname.toLowerCase() } catch { return false }
  return h === 'localhost' || h.endsWith('.localhost') || h === '[::1]'
    || /^127\./.test(h) || /^10\./.test(h) || /^192\.168\./.test(h)
    || /^172\.(1[6-9]|2\d|3[01])\./.test(h)
}

export function useCloudForm(info, { active = true } = {}) {
  const endpoints = Array.isArray(info?.endpoints) ? info.endpoints : []
  const [endpointBase, setEndpointBase] = useState(NEW)
  const [base, setBase] = useState('')
  const [key, setKey] = useState('')
  const [model, setModel] = useState('')
  const [typing, setTyping] = useState(false)
  const [query, setQuery] = useState('')
  const [profile, setProfile] = useState('')
  const [vision, setVision] = useState('')
  const [think, setThink] = useState('')
  const [effort, setEffort] = useState(NO_EFFORT)
  const [list, setList] = useState(null)
  const [listBusy, setListBusy] = useState(false)
  const [listNote, setListNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [warning, setWarning] = useState('')
  const [auto, setAuto] = useState(null)
  const listReq = useRef(0)

  const endpoint = endpointBase === NEW
    ? null : (endpoints.find((e) => same(e.base, endpointBase)) || null)
  const effectiveBase = endpoint ? endpoint.base : base.trim()
  const keyStored = !!endpoint?.key_present
  const keyNeeded = endpoint ? !!endpoint.key_required : !isLocalAddress(effectiveBase)
  const hasKey = !!key.trim() || keyStored || !keyNeeded
  const loaded = list && same(list.base, effectiveBase) ? list : null
  const models = loaded ? loaded.models : null
  const recommended = {}
  for (const r of loaded?.recommended || []) recommended[r.id] = r
  const listed = models ? models.find((m) => same(m, model)) : undefined
  const manual = !models || typing || (!!model.trim() && !listed)

  function clearNotes() { setError(null); setWarning('') }

  function applyEndpoint(e, choice) {
    listReq.current += 1
    setEndpointBase(e ? e.base : NEW)
    setKey('')
    setModel(choice?.model || '')
    setTyping(false)
    setQuery('')
    setProfile(choice?.profile || '')
    setVision(choice?.vision || '')
    setThink(choice?.service_thinking || '')
    setEffort({ ...NO_EFFORT, ...(choice?.effort || {}) })
    setList(null)
    setListBusy(false)
    setListNote('')
    clearNotes()
  }

  function seed() {
    const own = info.base ? info.endpoints.find((e) => same(e.base, info.base)) : null
    const e = own || (info.base ? null : info.endpoints[0]) || null
    setBase(e ? '' : (info.base || ''))
    applyEndpoint(e, e && !own ? e
      : { model: info.model_id || '', profile: info.profile || '', vision: info.vision || '',
          service_thinking: info.service_thinking || '', effort: info.effort })
  }

  const seeded = useRef(null)
  useEffect(() => {
    if (!info || !Array.isArray(info.endpoints)) return
    const sig = `${info.base || ''}|${info.model_id || ''}`
    if (seeded.current === sig) return
    seeded.current = sig
    seed()
  }, [info])

  function reset() {
    if (info && Array.isArray(info.endpoints)) seed()
  }

  const bases = endpoints.map((e) => e.base).join('\n')
  useEffect(() => {
    if (endpointBase === NEW || endpoints.some((e) => same(e.base, endpointBase))) return
    applyEndpoint(endpoints[0] || null, endpoints[0])
  }, [bases])

  function chooseEndpoint(id) {
    if (id === (endpoint ? endpoint.base : NEW)) return
    const e = endpoints.find((x) => same(x.base, id)) || null
    setBase('')
    applyEndpoint(e, e)
  }

  async function loadList() {
    const target = effectiveBase
    if (!target) return
    const req = ++listReq.current
    setListBusy(true)
    setListNote('')
    clearNotes()
    const r = await api.cloudModels(target, key.trim() || undefined).catch(() => null)
    if (req !== listReq.current) return
    setListBusy(false)
    if (r?.ok && Array.isArray(r.models)) {
      const rec = Array.isArray(r.recommended) ? r.recommended : []
      setList({ base: target, models: r.models, recommended: rec })
      setModel((prev) => r.models.find((m) => same(m, prev)) || prev || rec[0]?.id || '')
      return
    }
    setList(null)
    if (r?.field) setError({ field: r.field, text: r.error || '' })
    else setListNote(r?.error || 'Нет связи с приложением.')
  }

  const ready = !!endpoint && (endpoint.ready ?? (endpoint.key_present || !endpoint.key_required))
  useEffect(() => {
    if (!active || !endpoint || !ready || loaded) return
    loadList()
  }, [active, endpoint?.base, ready])

  const askedModel = model.trim()
  useEffect(() => {
    if (!active || !askedModel) { setAuto(null); return }
    let stale = false
    const t = setTimeout(() => {
      api.cloudProfile(askedModel, effectiveBase)
        .then((r) => { if (!stale) setAuto(r?.auto || null) })
        .catch(() => { if (!stale) setAuto(null) })
    }, 200)
    return () => { stale = true; clearTimeout(t) }
  }, [active, askedModel, effectiveBase])

  function pickModel(id) {
    clearNotes()
    if (id === OTHER) { setTyping(true); return }
    setTyping(false)
    if (same(id, model)) { setModel(id); return }
    setModel(id)
    setProfile('')
    setVision('')
    setThink('')
    setEffort(NO_EFFORT)
  }

  async function submit(extra) {
    if (busy) return null
    setBusy(true)
    clearNotes()
    const r = await api.cloudConnect({
      base: effectiveBase, model: model.trim(), key: key.trim() || undefined,
      profile, vision, service_thinking: think, effort, ...(extra || {}),
    }).catch(() => null)
    setBusy(false)
    if (!r?.ok) {
      setError({ field: r?.field, text: r?.error || 'Не удалось подключить — нет связи с приложением.' })
      return null
    }
    setKey('')
    setWarning(r.warning || '')
    return r
  }

  async function forget() {
    if (busy || !endpoint) return false
    setBusy(true)
    clearNotes()
    const r = await api.cloudForget(endpoint.base).catch(() => null)
    setBusy(false)
    if (!r?.ok) {
      setError({ text: r?.error || 'Не удалось удалить адрес — нет связи с приложением.' })
      return false
    }
    const rest = Array.isArray(r.endpoints) ? r.endpoints : []
    setBase('')
    applyEndpoint(rest[0] || null, rest[0])
    return true
  }

  const ordered = models
    ? [...(loaded.recommended || []).map((r) => r.id).filter((id) => models.includes(id)),
       ...models.filter((m) => !recommended[m])]
    : []
  const q = query.trim().toLowerCase()
  const shown = q ? ordered.filter((m) => m.toLowerCase().includes(q)) : ordered

  return {
    endpoints, endpoint, endpointId: endpoint ? endpoint.base : NEW, chooseEndpoint,
    base, setBase: (v) => { setBase(v); setList(null); setListNote(''); clearNotes() },
    key, setKey: (v) => { setKey(v); clearNotes() }, keyStored, keyNeeded,
    models, shown, recommended, listBusy, listNote, loadList,
    canList: !!effectiveBase && hasKey && !listBusy,
    model, selected: manual ? '' : (listed || ''), pickModel, manual,
    typeModel: (v) => { setModel(v); clearNotes() },
    query, setQuery,
    profile, setProfile, vision, setVision, think, setThink,
    effort, setEffortOf: (group, value) => setEffort((prev) => ({ ...prev, [group]: value })),
    profiles: info?.profiles || [], auto,
    effectiveBase, effectiveModel: model.trim(),
    canSubmit: !busy && !!effectiveBase && !!model.trim() && hasKey,
    busy, error, warning, submit, forget, reset,
  }
}
