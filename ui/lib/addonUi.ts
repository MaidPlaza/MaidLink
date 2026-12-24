import { useSyncExternalStore } from "react";
import markupConfig from "@/electron/configs/markup.json";
import {
  api, type AddonActionResult, type AddonAsks, type AddonCommand, type AddonDialogAsk,
  type AddonMarkupRule, type AddonPanel, type AddonPanelEntry, type AddonTransform,
  type AddonInteraction,
} from "./api";
import { sendUserMessage } from "./commandBus";
import { transformReply } from "./replyTransform.js";
import { sounds } from "./sounds";
import { resolveUrl } from "./url";
import { addonWidgetId, noteWidgetChange, openWidget } from "./widgets";

const BUILTIN_RULES: unknown[] = (markupConfig as { rules?: unknown[] }).rules || [];

let _rules: unknown[] = BUILTIN_RULES;
let _panels: AddonPanelEntry[] = [];
let _commands: AddonCommand[] = [];
let _transform: AddonTransform[] = [];
let _interactions: AddonInteraction[] = [];
export type AddonDialogState = Partial<AddonDialogAsk> & {
  addonId: string; name: string; kind: AddonDialogAsk["kind"]; text: string;
  run?: () => void;
};
let _dialog: AddonDialogState | null = null;

type Snapshot = {
  rules: unknown[]; panels: AddonPanelEntry[]; commands: AddonCommand[];
  transform: AddonTransform[]; dialog: AddonDialogState | null;
  interactions: AddonInteraction[];
};
let _snapshot: Snapshot = _make();
const _listeners = new Set<() => void>();

function _make(): Snapshot {
  return { rules: _rules, panels: _panels, commands: _commands, transform: _transform,
           dialog: _dialog, interactions: _interactions };
}

function _emit(): void {
  _snapshot = _make();
  _listeners.forEach((l) => l());
}

export function openAddonPanel(addonId: string): void {
  openWidget(addonWidgetId(addonId));
}

let _cache = new Map<string, string>();

export function addonReplyText(text: string): string {
  if (!_transform.length || !text) return text;
  const hit = _cache.get(text);
  if (hit !== undefined) return hit;
  const out = transformReply(text, _transform) as string;
  if (_cache.size > 1500) _cache = new Map();
  _cache.set(text, out);
  return out;
}

type NoticeFn = (name: string, text: string) => void;
const _noticeListeners = new Set<NoticeFn>();

export function onAddonNoticeLocal(cb: NoticeFn): () => void {
  _noticeListeners.add(cb);
  return () => _noticeListeners.delete(cb);
}

function _notice(name: string, text: string): void {
  _noticeListeners.forEach((l) => l(name, text));
}

export function addonAssetUrl(addonId: string, path: string): string {
  return resolveUrl(`/api/addons/${encodeURIComponent(addonId)}/asset/${path}`);
}

export function playAddonSound(addonId: string, src: string): void {
  sounds.playUrl(addonAssetUrl(addonId, src), 0.8);
}

export function addonCommands(): AddonCommand[] {
  return _commands;
}

const _fonts = new Map<string, string>();

function _fontFamily(rule: AddonMarkupRule): string | undefined {
  if (!rule.font) return undefined;
  const key = `${rule.addon_id}|${rule.font}`;
  let family = _fonts.get(key);
  if (!family) {
    family = `maid-addon-font-${_fonts.size + 1}`;
    _fonts.set(key, family);
    try {
      const face = new FontFace(family, `url("${addonAssetUrl(rule.addon_id, rule.font)}")`);
      document.fonts.add(face);
      void face.load().catch(() => {});
    } catch {
    }
  }
  return family;
}

export function markupRules(): unknown[] {
  return _rules;
}

function _setMarkup(addonRules: AddonMarkupRule[]): void {
  const withFonts = addonRules.map((r) => (r.font ? { ...r, fontFamily: _fontFamily(r) } : r));
  _rules = withFonts.length ? [...BUILTIN_RULES, ...withFonts] : BUILTIN_RULES;
}

let _seq = 0;
export async function refreshAddonUi(): Promise<void> {
  const my = ++_seq;
  try {
    const data = await api.addonUi();
    if (my !== _seq) return;
    _setMarkup(Array.isArray(data?.markup) ? data.markup : []);
    _panels = Array.isArray(data?.panels) ? data.panels : [];
    _commands = Array.isArray(data?.commands) ? data.commands : [];
    _interactions = Array.isArray(data?.interactions) ? data.interactions : [];
    const tr = Array.isArray(data?.transform) ? data.transform : [];
    if (JSON.stringify(tr) !== JSON.stringify(_transform)) {
      _transform = tr;
      _cache = new Map();
    }
    _emit();
  } catch {
  }
}

export function setAddonPanel(addonId: string, name: string, panel: AddonPanel | null): void {
  const rest = _panels.filter((p) => p.addon_id !== addonId);
  if (!panel) {
    if (rest.length === _panels.length) return;
    _panels = rest;
  } else {
    const at = _panels.findIndex((p) => p.addon_id === addonId);
    const entry = { addon_id: addonId, name, panel };
    if (at >= 0 && _panels[at].name === name
        && JSON.stringify(_panels[at].panel) === JSON.stringify(panel)) return;
    _panels = at < 0 ? [..._panels, entry] : _panels.map((p, i) => (i === at ? entry : p));
    noteWidgetChange(addonWidgetId(addonId));
  }
  _emit();
}

export async function runAddonAction(
  entry: AddonPanelEntry, action: string, args: Record<string, unknown>,
): Promise<{ notice?: string; error?: string }> {
  let r: AddonActionResult;
  try {
    r = await api.addonAction(entry.addon_id, action, args);
  } catch {
    return { error: "не удалось связаться с бэкендом" };
  }
  if (!r.ok) return { error: r.error || "действие не сработало" };
  if (r.panel !== undefined) setAddonPanel(entry.addon_id, entry.name, r.panel || null);
  void handleAddonAsks(entry.addon_id, entry.name, r);
  return { notice: r.notice || undefined };
}

export async function handleAddonAsks(addonId: string, name: string, a: AddonAsks): Promise<void> {
  if (a.sound) playAddonSound(addonId, a.sound);
  if (a.open) openAddonPanel(addonId);
  if (a.say) sendUserMessage(a.say);
  if (a.export) await _saveFile(name, a.export);
  if (a.dialog) showAddonDialog({ ...a.dialog, addonId, name });
  else if (a.import) await _openFile(addonId, name, a.import);
}

export function showAddonDialog(d: AddonDialogState): void {
  if (_dialog?.token && _dialog.token !== d.token) void _answer(_dialog.addonId, _dialog.name, { token: _dialog.token, cancel: true });
  _dialog = d;
  _emit();
}

export function answerAddonDialog(value: unknown): void {
  const d = _dialog;
  if (!d) return;
  _dialog = null;
  _emit();
  if (d.run) {
    if (value !== null) d.run();
    return;
  }
  if (!d.token) return;
  void _answer(d.addonId, d.name, value === null ? { token: d.token, cancel: true } : { token: d.token, value });
}

async function _answer(addonId: string, name: string,
                       body: Parameters<typeof api.addonAnswer>[1]): Promise<void> {
  let r: AddonActionResult;
  try {
    r = await api.addonAnswer(addonId, body);
  } catch {
    if (!body.cancel) _notice(name, "не удалось связаться с бэкендом");
    return;
  }
  if (body.cancel) return;
  if (!r.ok) {
    _notice(name, r.error || "ответ не принят");
    return;
  }
  if (r.panel !== undefined && r.panel !== null) setAddonPanel(addonId, name, r.panel);
  if (r.notice) _notice(name, r.notice);
  await handleAddonAsks(addonId, name, r);
}

const MAX_IMPORT_BYTES = 512 * 1024;

async function _saveFile(name: string, f: { name: string; text: string }): Promise<void> {
  const bridge = window.maidlink?.saveAddonFile;
  if (bridge) {
    const r = await bridge({ addonName: name, name: f.name, text: f.text }).catch(() => null);
    if (!r) _notice(name, "файл не сохранён");
    else if (!r.ok) _notice(name, `файл не сохранён: ${r.error || "ошибка"}`);
    else if (r.saved) _notice(name, `файл «${f.name}» сохранён`);
    return;
  }
  const url = URL.createObjectURL(new Blob([f.text], { type: "text/plain;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = f.name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

async function _openFile(addonId: string, name: string,
                         imp: { token: string; accept: string[]; title: string }): Promise<void> {
  const cancel = () => _answer(addonId, name, { token: imp.token, cancel: true });
  const bridge = window.maidlink?.openAddonFile;
  if (bridge) {
    const r = await bridge({ addonName: name, accept: imp.accept, title: imp.title }).catch(() => null);
    if (!r || !r.ok) {
      _notice(name, `файл не открыт: ${r?.error || "ошибка"}`);
      await cancel();
      return;
    }
    if (!r.file) {
      await cancel();
      return;
    }
    await _answer(addonId, name, { token: imp.token, file: r.file });
    return;
  }
  const input = document.createElement("input");
  input.type = "file";
  input.accept = imp.accept.map((x) => "." + x).join(",");
  input.addEventListener("cancel", () => void cancel());
  input.addEventListener("change", async () => {
    const file = input.files?.[0];
    if (!file) return void cancel();
    if (file.size > MAX_IMPORT_BYTES) {
      _notice(name, "файл больше 512 КБ");
      return void cancel();
    }
    let text = await file.text();
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    await _answer(addonId, name, { token: imp.token, file: { name: file.name, text } });
  });
  input.click();
}

function _subscribe(cb: () => void): () => void {
  _listeners.add(cb);
  return () => _listeners.delete(cb);
}

export const subscribeAddonUi = _subscribe;
export function addonPanelIds(): string[] {
  return _panels.map((p) => p.addon_id);
}

export function useAddonUi(): Snapshot {
  return useSyncExternalStore(_subscribe, () => _snapshot, () => _snapshot);
}
