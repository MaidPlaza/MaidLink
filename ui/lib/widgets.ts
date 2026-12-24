import { useSyncExternalStore } from "react";

export type WidgetPlace = {
  open?: boolean;
  x?: number;
  y?: number;
  z?: number;
  w?: number;
};
export type WidgetLayout = Record<string, WidgetPlace>;
export type WidgetPoint = { x: number; y: number };
export type WidgetFieldSize = { width: number; height: number };

const LAYOUT_PREFIX = "maidlink.widgets.layout.";
const FIELD_PREFIX = "maidlink.widgets.field.";
const NO_CHARACTER = "_";
export const WIDGET_FLASH_MS = 1200;

export function addonWidgetId(addonId: string): string {
  return `addon:${addonId}`;
}

export function isPlaced(p: WidgetPlace | undefined): p is WidgetPlace & { x: number; y: number } {
  return !!p && Number.isFinite(p.x) && Number.isFinite(p.y);
}

let _character = NO_CHARACTER;
let _layout: WidgetLayout = _load(_character);
let _fieldOpen = false;
let _attention: Record<string, true> = {};
let _flash: Record<string, number> = {};
let _pending: Record<string, WidgetPoint> = {};

type Snapshot = {
  character: string;
  layout: WidgetLayout;
  fieldOpen: boolean;
  attention: boolean;
  flash: Record<string, number>;
  pending: Record<string, WidgetPoint>;
};
let _snapshot: Snapshot = _make();
const _listeners = new Set<() => void>();

function _make(): Snapshot {
  return { character: _character, layout: _layout, fieldOpen: _fieldOpen,
           attention: Object.keys(_attention).length > 0, flash: _flash, pending: _pending };
}

function _emit(): void {
  _snapshot = _make();
  _listeners.forEach((l) => l());
}

function _load(character: string): WidgetLayout {
  try {
    const raw = JSON.parse(localStorage.getItem(LAYOUT_PREFIX + character) || "{}");
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    const out: WidgetLayout = {};
    for (const [id, v] of Object.entries(raw as Record<string, WidgetPlace | null>)) {
      if (!v || typeof v !== "object") continue;
      const place: WidgetPlace = { open: v.open === true, z: Number.isFinite(v.z) ? v.z : 0 };
      if (isPlaced(v)) { place.x = v.x; place.y = v.y; }
      if (Number.isInteger(v.w) && (v.w as number) > 0) place.w = v.w;
      out[id] = place;
    }
    return out;
  } catch {
    return {};
  }
}

function _store(): void {
  try {
    localStorage.setItem(LAYOUT_PREFIX + _character, JSON.stringify(_layout));
  } catch {
  }
}

function _patch(id: string, patch: WidgetPlace): void {
  _layout = { ..._layout, [id]: { ..._layout[id], ...patch } };
  _store();
  _emit();
}

function _top(except?: string): number {
  let top = 0;
  for (const [id, p] of Object.entries(_layout)) {
    if (id !== except) top = Math.max(top, p.z || 0);
  }
  return top;
}

function _without<T>(map: Record<string, T>, id: string): Record<string, T> {
  if (!(id in map)) return map;
  const { [id]: _gone, ...rest } = map;
  return rest;
}

export function setWidgetCharacter(characterId: string | null | undefined): void {
  const next = characterId || NO_CHARACTER;
  if (next === _character) return;
  _character = next;
  _layout = _load(next);
  _attention = {};
  _flash = {};
  _pending = {};
  _emit();
}

export function widgetFieldSize(): WidgetFieldSize | null {
  try {
    const v = JSON.parse(localStorage.getItem(FIELD_PREFIX + _character) || "null");
    return v && v.width > 0 && v.height > 0 ? { width: v.width, height: v.height } : null;
  } catch {
    return null;
  }
}

export function setWidgetFieldSize({ width, height }: WidgetFieldSize): void {
  try {
    localStorage.setItem(FIELD_PREFIX + _character, JSON.stringify({ width, height }));
  } catch {
  }
}

export function isWidgetOpen(id: string): boolean {
  return !!_layout[id]?.open;
}

export function openWidget(id: string, at?: WidgetPoint): void {
  if (at) _pending = { ..._pending, [id]: { x: Math.round(at.x), y: Math.round(at.y) } };
  if (_fieldOpen) _flash = { ..._flash, [id]: Date.now() };
  else _attention = { ..._attention, [id]: true };
  _patch(id, { open: true, z: _top(id) + 1 });
}

export function closeWidget(id: string): void {
  _attention = _without(_attention, id);
  _flash = _without(_flash, id);
  _pending = _without(_pending, id);
  _patch(id, { open: false });
}

export function placeWidget(id: string, x: number, y: number, raise = true): void {
  const patch: WidgetPlace = { x: Math.round(x), y: Math.round(y) };
  if (raise) patch.z = _top(id) + 1;
  _pending = _without(_pending, id);
  _patch(id, patch);
}

export type WidgetPatch = { id: string; x?: number; y?: number; w?: number };

export function arrangeWidgets(patches: WidgetPatch[], flash = true): void {
  if (!patches.length) return;
  const now = Date.now();
  let top = _top();
  const next = { ..._layout };
  for (const { id, x, y, w } of patches) {
    const place: WidgetPlace = { ...next[id], z: ++top };
    if (x !== undefined && y !== undefined) { place.x = Math.round(x); place.y = Math.round(y); }
    if (w !== undefined && Math.round(w) > 0) place.w = Math.round(w);
    next[id] = place;
    _pending = _without(_pending, id);
    if (!_fieldOpen) _attention = { ..._attention, [id]: true };
    else if (flash) _flash = { ..._flash, [id]: now };
  }
  _layout = next;
  _store();
  _emit();
}

export function sizeWidget(id: string, w: number): void {
  const steps = Math.round(w);
  if (!(steps > 0) || _layout[id]?.w === steps) return;
  _patch(id, { w: steps });
}

export function pruneWidgets(character: string, prefix: string, keep: string[]): void {
  if (character !== _character) return;
  const alive = new Set(keep);
  const gone = Object.keys(_layout).filter((id) => id.startsWith(prefix) && !alive.has(id));
  if (!gone.length) return;
  const next = { ..._layout };
  for (const id of gone) {
    delete next[id];
    _attention = _without(_attention, id);
    _flash = _without(_flash, id);
    _pending = _without(_pending, id);
  }
  _layout = next;
  _store();
  _emit();
}

export function raiseWidget(id: string): void {
  const others = _top(id);
  if ((_layout[id]?.z || 0) > others) return;
  _patch(id, { z: others + 1 });
}

export function noteWidgetChange(id: string): void {
  if (_fieldOpen || _attention[id] || !isWidgetOpen(id)) return;
  _attention = { ..._attention, [id]: true };
  _emit();
}

export function setWidgetFieldOpen(open: boolean): void {
  if (open === _fieldOpen) return;
  _fieldOpen = open;
  if (open) {
    const now = Date.now();
    const lit: Record<string, number> = {};
    for (const id of Object.keys(_attention)) lit[id] = now;
    _flash = lit;
    _attention = {};
  }
  _emit();
}

function _subscribe(cb: () => void): () => void {
  _listeners.add(cb);
  return () => _listeners.delete(cb);
}

export const subscribeWidgets = _subscribe;
export function widgetsNow(): { character: string; layout: WidgetLayout; fieldOpen: boolean } {
  return { character: _character === NO_CHARACTER ? "" : _character,
           layout: _layout, fieldOpen: _fieldOpen };
}

export function useWidgets(): Snapshot {
  return useSyncExternalStore(_subscribe, () => _snapshot, () => _snapshot);
}
