import { useSyncExternalStore } from "react";
import { api, type AddonInfo, type AddonPermission } from "./api";
import { registerSettings, seedSettingValues, type SettingDescriptor } from "./settings";
import { refreshAddonUi } from "./addonUi";

export type { AddonInfo, AddonPermission };

let _addons: AddonInfo[] = [];
let _allowDangerous = false;
let _listSnapshot: AddonInfo[] = [];
const _listeners = new Set<() => void>();

function _emit(): void {
  _listSnapshot = _addons.slice();
  _listeners.forEach((l) => l());
}

export function addonSettingId(addonId: string, key: string): string {
  return `addon.${addonId}.${key}`;
}

function _registerAddonSettings(list: AddonInfo[]): void {
  const ds: SettingDescriptor[] = [];
  const values: Record<string, boolean | string> = {};
  for (const a of list) {
    for (const s of a.settings || []) {
      const id = addonSettingId(a.id, s.key);
      const d: SettingDescriptor = {
        id, section: a.name || a.id, label: s.label || s.key, type: s.type,
        default: s.type === "toggle" ? Boolean(s.default) : String(s.default),
        persist: "addon", addon: a.id, sectionOrder: 900,
      };
      if (s.type === "select") d.options = s.options || [];
      if (s.type === "range") { d.min = s.min; d.max = s.max; d.step = s.step; }
      ds.push(d);
      const v = a.setting_values?.[s.key];
      if (v !== undefined) values[id] = s.type === "toggle" ? Boolean(v) : String(v);
    }
  }
  if (ds.length) registerSettings(ds);
  seedSettingValues(values);
}

export async function refreshAddons(retries = 10, delayMs = 1500): Promise<void> {
  for (let attempt = 0; attempt < retries; attempt++) {
    try {
      const data = await api.addons();
      _addons = Array.isArray(data?.addons) ? data.addons : [];
      _allowDangerous = Boolean(data?.allow_dangerous);
      _registerAddonSettings(_addons);
      _emit();
      void refreshAddonUi();
      return;
    } catch {
      await new Promise((r) => setTimeout(r, delayMs));
    }
  }
}

export type AddonToggleOutcome =
  | { ok: true }
  | { ok: false; needsConsent: true; permissions: AddonPermission[] }
  | { ok: false; needsConsent?: false; error: string };

export async function setAddonEnabled(
  id: string, enabled: boolean, accept?: string[], risksAck?: boolean,
): Promise<AddonToggleOutcome> {
  if (!enabled) {
    _addons = _addons.map((a) => (a.id === id ? { ...a, enabled: false, switched_on: false } : a));
    _emit();
  }
  try {
    const r = await api.setAddon(id, enabled, accept, risksAck);
    if (!r.ok) {
      await refreshAddons(1);
      if (r.needs_consent) return { ok: false, needsConsent: true, permissions: r.permissions || [] };
      return { ok: false, error: r.error || (r.errors || []).join("; ") || "аддон не включился" };
    }
  } catch (e) {
    console.warn(`[addons] не удалось переключить «${id}»:`, e);
    await refreshAddons(1);
    return { ok: false, error: "не удалось связаться с бэкендом" };
  }
  await refreshAddons(1);
  return { ok: true };
}

function _subscribe(cb: () => void): () => void {
  _listeners.add(cb);
  return () => _listeners.delete(cb);
}

export function useAddons(): AddonInfo[] {
  return useSyncExternalStore(_subscribe, () => _listSnapshot, () => _listSnapshot);
}

export async function setDangerousAllowed(allow: boolean): Promise<boolean> {
  _allowDangerous = allow;
  _emit();
  try {
    const r = await api.setAddonPolicy(allow);
    _allowDangerous = Boolean(r?.allow_dangerous);
  } catch (e) {
    console.warn("[addons] переключатель опасных разрешений не сохранён:", e);
  }
  await refreshAddons(1);
  return _allowDangerous;
}

export function useAllowDangerous(): boolean {
  return useSyncExternalStore(_subscribe, () => _allowDangerous, () => _allowDangerous);
}
