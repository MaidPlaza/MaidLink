import { useSyncExternalStore } from "react";
import {
  api, type BaseWidgetsOp, type BaseWidgetsResult, type BaseWidgetsState,
} from "./api";
import {
  closeWidget, isPlaced, openWidget, pruneWidgets, subscribeWidgets, widgetsNow, type WidgetPoint,
} from "./widgets";

export const VIDEO_WIDGET_ID = "video:player";
export const counterWidgetId = (id: number): string => `counter:${id}`;
export const imageWidgetId = (id: number): string => `image:${id}`;
export const noteWidgetId = (id: string): string => `note:${id}`;
export const timerWidgetId = (id: string): string => `timer:${id}`;
export const TIMER_SETUP_ID = "timer:new";

export type PlayerVideo = { id: string; autoplay: boolean; key: number; ratio?: number };

const VIDEO_PREFIX = "maidlink.widgets.video.";
const EMPTY: BaseWidgetsState = {
  character: "", counters: [], closed: [], images: [], notes: [], timers: [],
};

let _state: BaseWidgetsState = EMPTY;
let _video: PlayerVideo | null = null;
let _videoCharacter = "";
let _key = 0;

type Snapshot = BaseWidgetsState & { video: PlayerVideo | null };
let _snapshot: Snapshot = { ..._state, video: _video };
const _listeners = new Set<() => void>();

function _emit(): void {
  _snapshot = { ..._state, video: _video };
  _listeners.forEach((l) => l());
}

function _accept(next: BaseWidgetsState | null | undefined): boolean {
  const character = widgetsNow().character;
  if (!next || typeof next !== "object" || (next.character || "") !== character) return false;
  _state = {
    character,
    counters: Array.isArray(next.counters) ? next.counters : [],
    closed: Array.isArray(next.closed) ? next.closed : [],
    images: Array.isArray(next.images) ? next.images : [],
    notes: (Array.isArray(next.notes) ? next.notes : []).filter((n) => !_closing.has(n.id)),
    shared_closed: Array.isArray(next.shared_closed) ? next.shared_closed : [],
    timers: Array.isArray(next.timers) ? next.timers : [],
    limits: next.limits,
  };
  pruneWidgets(character, "counter:",
    [..._state.counters, ..._state.closed].map((c) => counterWidgetId(c.id)));
  pruneWidgets(character, "image:", _state.images.map((im) => imageWidgetId(im.id)));
  if (Array.isArray(next.note_ids)) {
    pruneWidgets(character, "note:",
      [...next.note_ids, ..._state.notes.map((n) => n.id)].map(noteWidgetId));
  }
  pruneWidgets(character, "timer:",
    [TIMER_SETUP_ID, ..._state.timers.map((t) => timerWidgetId(t.id))]);
  _emit();
  return true;
}

const _closing = new Set<string>();

let _seq = 0;
const RETRY_MS = 1500;
const RETRIES = 3;
export async function refreshBaseWidgets(retries = RETRIES): Promise<void> {
  const my = ++_seq;
  try {
    const data = await api.baseWidgets();
    if (my !== _seq) return;
    if (!_accept(data) && retries > 0 && widgetsNow().character) {
      setTimeout(() => { if (my === _seq) void refreshBaseWidgets(retries - 1); }, RETRY_MS);
    }
  } catch {
  }
}

export function setBaseWidgets(state: BaseWidgetsState, open: string[]): void {
  ++_seq;
  if (!_accept(state)) return;
  const here = new Set(baseInstanceIds());
  for (const id of open) if (here.has(id)) openWidget(id);
}

async function _change(change: BaseWidgetsOp,
                       first?: (r: BaseWidgetsResult) => void,
                       character = widgetsNow().character): Promise<BaseWidgetsResult | null> {
  if (!character) return null;
  const my = ++_seq;
  try {
    const r = await api.baseWidgetsChange(character, change);
    if ((r.character || "") !== widgetsNow().character) return null;
    first?.(r);
    if (my === _seq) _accept(r);
    return r;
  } catch {
    void refreshBaseWidgets();
    return null;
  }
}

function _patchCounter(id: number, patch: Partial<{ title: string; value: number }>): void {
  _state = { ..._state, counters: _state.counters.map((c) => (c.id === id ? { ...c, ...patch } : c)) };
  _emit();
}

const FRESH_MS = 3000;
const _fresh = new Map<number, number>();

export function takeFreshCounter(id: number): boolean {
  const at = _fresh.get(id);
  return at !== undefined && Date.now() - at < FRESH_MS;
}

export async function counterAdd(at?: WidgetPoint): Promise<string | null> {
  const r = await _change({ op: "counter_add" }, (res) => {
    if (!res.ok || !res.id) return;
    const num = Number(res.id.split(":")[1]);
    _fresh.clear();
    if (Number.isFinite(num)) _fresh.set(num, Date.now());
    openWidget(res.id, at);
  });
  return r && !r.ok ? r.error || "не получилось" : null;
}

export function counterStep(id: number, delta: number): void {
  const counter = _state.counters.find((c) => c.id === id);
  if (!counter) return;
  const lim = _state.limits;
  const value = Math.max(lim?.min ?? -999999, Math.min(lim?.max ?? 999999, counter.value + delta));
  if (value !== counter.value) _patchCounter(id, { value });
  void _change({ op: "counter_step", id, delta });
}

export function counterTitle(id: number, title: string): void {
  _patchCounter(id, { title });
  void _change({ op: "counter_title", id, title });
}

export function counterClose(id: number): void {
  closeWidget(counterWidgetId(id));
  _state = { ..._state, counters: _state.counters.filter((c) => c.id !== id) };
  _emit();
  void _change({ op: "counter_close", id });
}

export async function counterRestore(id: number, at?: WidgetPoint): Promise<string | null> {
  const r = await _change({ op: "counter_restore", id }, (res) => {
    if (res.ok && res.id) openWidget(res.id, at);
  });
  return r && !r.ok ? r.error || "не получилось" : null;
}

export function imageClose(id: number): void {
  closeWidget(imageWidgetId(id));
  _state = { ..._state, images: _state.images.filter((im) => im.id !== id) };
  _emit();
  void _change({ op: "image_close", id });
}

export function noteClose(id: string): void {
  const sent = noteFlushes.get(id)?.();
  _closing.add(id);
  closeWidget(noteWidgetId(id));
  _state = { ..._state, notes: _state.notes.filter((n) => n.id !== id) };
  _emit();
  void (async () => {
    await sent;
    await _change({ op: "note_close", id });
    _closing.delete(id);
  })();
}

export const noteFlushes = new Map<string, () => Promise<unknown>>();

const _freshNotes = new Map<string, number>();

export function takeFreshNote(id: string): boolean {
  const at = _freshNotes.get(id);
  return at !== undefined && Date.now() - at < FRESH_MS;
}

export async function sharedAdd(at?: WidgetPoint): Promise<string | null> {
  const r = await _change({ op: "shared_add" }, (res) => {
    if (!res.ok || !res.id) return;
    _freshNotes.clear();
    _freshNotes.set(res.id.slice("note:".length), Date.now());
    openWidget(res.id, at);
  });
  return r && !r.ok ? r.error || "не получилось" : null;
}

export async function sharedOpen(id: string, at?: WidgetPoint): Promise<string | null> {
  const r = await _change({ op: "shared_open", id }, (res) => {
    if (res.ok && res.id) openWidget(res.id, at);
  });
  return r && !r.ok ? r.error || "не получилось" : null;
}

export async function sharedTitle(id: string, title: string): Promise<string | null> {
  _state = { ..._state, notes: _state.notes.map((n) => (n.id === id ? { ...n, title } : n)) };
  _emit();
  const r = await _change({ op: "shared_title", id, title });
  return r ? (r.ok ? null : r.error || "не получилось") : "не удалось связаться с бэкендом";
}

export function sharedSender(id: string) {
  const { character } = widgetsNow();
  return async (text: string, base: string): Promise<{ text?: string; rev?: number; error?: string } | null> => {
    const r = await _change({ op: "shared_edit", id, text, base }, undefined, character);
    if (!r) return null;
    if (!r.ok) return { error: r.error || "не получилось" };
    const note = r.notes?.find((n) => n.id === id);
    return note ? { text: note.text, rev: note.rev } : {};
  };
}

export function timerAdd(id: string): void {
  const STEP_S = 60;
  _state = {
    ..._state,
    timers: _state.timers.map((t) => (t.id === id && !t.done
      ? { ...t, fire_at: t.fire_at + STEP_S, total: t.total + STEP_S } : t)),
  };
  _emit();
  void _change({ op: "timer_add", id });
}

export function timerClose(id: string): void {
  closeWidget(timerWidgetId(id));
  _state = { ..._state, timers: _state.timers.filter((t) => t.id !== id) };
  _emit();
  void _change({ op: "timer_close", id });
}

export async function timerAgain(id: string): Promise<string | null> {
  const old = widgetsNow().layout[timerWidgetId(id)];
  const at = isPlaced(old) ? { x: old.x, y: old.y } : undefined;
  const r = await _change({ op: "timer_again", id }, (res) => {
    if (res.ok && res.id) openWidget(res.id, at);
  });
  return r ? (r.ok ? null : r.error || "не получилось") : "не удалось связаться с бэкендом";
}

const LAST_TIMER_KEY = "maidlink.widgets.timer.last";
const DEFAULT_TIMER_S = 300;

export function lastTimerSeconds(): number {
  try {
    const v = Math.round(Number(localStorage.getItem(LAST_TIMER_KEY)));
    return v > 0 ? v : DEFAULT_TIMER_S;
  } catch {
    return DEFAULT_TIMER_S;
  }
}

export async function timerStart(seconds: number, label: string): Promise<string | null> {
  const form = widgetsNow().layout[TIMER_SETUP_ID];
  const at = isPlaced(form) ? { x: form.x, y: form.y } : undefined;
  const r = await _change({ op: "timer_start", seconds, label }, (res) => {
    if (!res.ok || !res.id) return;
    try {
      localStorage.setItem(LAST_TIMER_KEY, String(seconds));
    } catch {
    }
    closeWidget(TIMER_SETUP_ID);
    openWidget(res.id, at);
  });
  return r ? (r.ok ? null : r.error || "не получилось") : "не удалось связаться с бэкендом";
}

export function youtubeIdOf(text: string): string {
  const s = (text || "").trim();
  if (/^[\w-]{11}$/.test(s)) return s;
  const m = /(?:youtube(?:-nocookie)?\.com\/(?:watch\?(?:[^#\s]*&)?v=|shorts\/|embed\/|live\/)|youtu\.be\/)([\w-]{11})/.exec(s);
  return m ? m[1] : "";
}

function _loadVideo(character: string): PlayerVideo | null {
  if (!character) return null;
  try {
    const saved = JSON.parse(localStorage.getItem(VIDEO_PREFIX + character) || "null");
    const id = youtubeIdOf(String(saved?.id || ""));
    return id ? { id, autoplay: false, key: ++_key, ratio: _ratioOf(saved.ratio, 1) } : null;
  } catch {
    return null;
  }
}

function _storeVideo(): void {
  if (!_videoCharacter) return;
  try {
    if (_video) {
      localStorage.setItem(VIDEO_PREFIX + _videoCharacter,
        JSON.stringify({ id: _video.id, ratio: _video.ratio }));
    }
    else localStorage.removeItem(VIDEO_PREFIX + _videoCharacter);
  } catch {
  }
}

function _ratioOf(width: unknown, height: unknown): number | undefined {
  const r = Number(width) / Number(height);
  return r >= 0.3 && r <= 4 ? r : undefined;
}

async function _askRatio(): Promise<void> {
  const id = _video?.id;
  if (!id || _video?.ratio) return;
  try {
    const page = encodeURIComponent(`https://www.youtube.com/shorts/${id}`);
    const r = await fetch(
      `https://www.youtube.com/oembed?format=json&maxwidth=1920&maxheight=1920&url=${page}`,
      { credentials: "omit", signal: AbortSignal.timeout(8000) });
    if (!r.ok) return;
    const v = await r.json();
    const ratio = _ratioOf(v?.width, v?.height);
    if (!ratio || _video?.id !== id) return;
    _video = { ..._video, ratio };
    _storeVideo();
    _emit();
  } catch {
  }
}

function _followCharacter(): void {
  const character = widgetsNow().character;
  if (character === _videoCharacter) return;
  _videoCharacter = character;
  _video = _loadVideo(character);
  if (_state.character !== character) _state = { ...EMPTY, character };
  _emit();
  void _askRatio();
  if (character) void refreshBaseWidgets();
}
subscribeWidgets(_followCharacter);
_followCharacter();

export function playVideo(videoId: string, opts: { autoplay?: boolean; at?: WidgetPoint } = {}): boolean {
  const id = youtubeIdOf(videoId);
  if (!id || !_videoCharacter) return false;
  _video = { id, autoplay: !!opts.autoplay, key: ++_key,
             ratio: _video?.id === id ? _video.ratio : undefined };
  _storeVideo();
  _emit();
  void _askRatio();
  openWidget(VIDEO_WIDGET_ID, opts.at);
  return true;
}

export function closeVideo(): void {
  closeWidget(VIDEO_WIDGET_ID);
  _video = null;
  _storeVideo();
  _emit();
}

export function baseInstanceIds(): string[] {
  return [..._state.counters.map((c) => counterWidgetId(c.id)),
          ..._state.images.map((im) => imageWidgetId(im.id)),
          ..._state.notes.map((n) => noteWidgetId(n.id)),
          ..._state.timers.map((t) => timerWidgetId(t.id))];
}

function _subscribe(cb: () => void): () => void {
  _listeners.add(cb);
  return () => _listeners.delete(cb);
}

export const subscribeBaseWidgets = _subscribe;

export function useBaseWidgets(): Snapshot {
  return useSyncExternalStore(_subscribe, () => _snapshot, () => _snapshot);
}
