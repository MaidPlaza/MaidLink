import { authHeaders, wsProtocols } from "@/lib/auth";
import type { FieldLayout, WidgetMove } from "@/lib/widgetArrange";

const API_PORT = (import.meta.env.VITE_API_PORT as string | undefined) || "8001";
const API_BASE = `http://localhost:${API_PORT}`;
const WS_BASE = `ws://localhost:${API_PORT}`;

export interface CharacterResponse {
  name: string;
  core_identity: string;
  mood: string;
  action: string;
  avatar_portrait: string;
  avatar_chat: string;
  accent_color: string;
  subtitle: string;
  short_description: string;
}

export interface Statement {
  id: string;
  section?: string;
  text: string;
  source: string;
}

export interface Thought {
  text: string;
  kind: string;
  relevance: number;
}

export interface GachaState {
  tickets: number;
  cap: number;
  unlocked: number;
  total: number;
  pool: number;
  last_daily?: string;
  spheres?: number;
  rare_in?: number;
  legendary_in?: number;
  per_day?: number;
  sphere_in?: number;
  sphere_every?: number;
  achievements?: { earned: number; total: number; tickets_earned: number };
  error?: string;
}
export interface GachaAchievementRow {
  id: string; title: string; hint: string; tickets: number; earned: boolean; at?: number | null;
}
export interface GachaAchievements {
  daily: { per_day: number; cap: number; sphere_every?: number };
  tutorial: GachaAchievementRow[];
  relations: Array<{ axis: string; label: string;
    levels: Array<GachaAchievementRow & { level: number; roman: string }> }>;
  hidden: GachaAchievementRow[];
  hidden_total: number;
  earned: number;
  total: number;
  tickets_earned: number;
  error?: string;
}
export interface GestureItem { id: string; label: string; title: string; zone: string; token: string }
export interface GesturesPayload { open: string; close: string; prefix: string; gestures: GestureItem[] }
export interface GachaItem {
  tag: string;
  label: string;
  category: string;
  category_label: string;
  rarity: "common" | "rare" | "legendary";
  rarity_label: string;
  nsfw?: boolean;
  color?: string;
  color_label?: string;
  colored_tag?: string;
  new_item?: boolean;
  colors_before?: string[];
  pattern?: string;
  pattern_label?: string;
  patterns_before?: string[];
  special?: string;
  hint?: string;
  spheres?: number;
  targets?: string[];
  pity?: string;
  bonus_sphere?: GachaItem;
}
export type GachaPullResult = GachaState & { ok?: boolean; item?: GachaItem };
export type GachaBatchResult = GachaState & { ok?: boolean; items?: GachaItem[]; lines?: string[] };

export interface ModelPresetFit {
  model: string;
  model_label: string;
  available: boolean;
  cloud?: boolean;
  vision: boolean;
  experimental: boolean;
  ctx: number;
  hist: number;
  expected_tps?: number | null;
  weights_mib: number;
  kv_mib: number;
  overhead_mib: number;
  need_mib: number;
  fit: "full" | "partial" | "poor" | "none";
  note: string;
  spill_mib: number;
  reasoning_mode?: string;
  downloadable?: boolean;
  download_size?: number;
  download?: { status: string; downloaded: number; total: number; error: string };
}
export interface ModelPreset extends Partial<ModelPresetFit> {
  key: string;
  label: string;
  summary: string;
  speed?: number;
  current?: ModelPresetFit;
}
export interface ModelPresetsResponse {
  current: string;
  live?: ModelPresetFit;
  machine: { gpu: string; gpu_available: boolean; vram_mib: number; vram_free_mib: number; ram_mib: number };
  presets: ModelPreset[];
}

export interface CardTraining {
  version: string;
  level: number;
  step: number;
  letter?: string;
  label: string;
  status: "ok" | "step_behind" | "level_behind" | "newer" | string;
  required?: string;
  required_label?: string;
  message?: string;
  history?: Array<{ from: string; to: string; at: string; trainer?: string;
                    app_version?: string; notes?: string }>;
}

export interface CardEntriesSection {
  unlocked: boolean;
  tier_required: string;
  label_required: string;
  items: Array<{
    id?: string; text: string; kind?: string;
    created_at?: number; relevance?: number; importance?: number;
  }>;
}

export interface GalleryItem {
  id: string;
  url: string;
  thumb_url: string;
  source?: string;
  intent?: string;
  rating?: string;
  added_at?: number;
  created_at?: number;
  width?: number;
  height?: number;
}

export interface IdentityResponse {
  self_statements: Statement[];
  relationships: Statement[];
  thoughts: Thought[];
  master_summary: string;
  last_session: string;
  last_mood: string;
  accumulated_importance: number;
  mood_state?: string;
  mood_intensity?: number;
  mood_effective?: [string, number];
  reaction_state?: string;
  mood_live?: string;
  reaction_intensity?: number;
  reaction_reason?: string;
  axes?: Record<string, number>;
  tier?: string;
  relationship_axes?: Record<string, { value: number; text: string }>;
  active_traits?: Array<{
    trait_id: string;
    text: string;
    kind: string;
    activated_at?: number;
    source_event?: string;
  }>;
  eligible_vulns_not_active?: Array<{ id: string; text: string }>;
  eligible_strengths_not_active?: Array<{ id: string; text: string }>;
}

export interface MemoryRecord {
  type: string;
  title: string;
  details: Record<string, unknown>;
  importance: number;
}

export interface MemoryResponse {
  records: MemoryRecord[];
  total: number;
}

export interface ChatStats {
  tokens?: number;
  tps?: number;
  ttft?: number;
  total?: number;
  gen?: number;
  prep_mood?: number;
  prep_recall?: number;
  cost?: number;
  ctx_tokens?: number;
  ctx_budget?: number;
  hist_tokens?: number;
  hist_budget?: number;
}

export type ModelLifecycleState = "UNLOADED" | "LOADING" | "LOADED" | "UNLOADING";

export type NotificationKind = "reminder" | "message";
export type NotificationOptions = { kind?: NotificationKind; icon?: string };

export type RoomTrustKind = "edit_user_files" | "web_with_user_files";
export type RoomDecision = "once" | "session" | "always" | "deny";
export type RoomApproval = {
  id: string; kind: RoomTrustKind; timeout?: number;
  op?: string; path?: string; old?: string; new?: string;
  files?: string[]; tool?: string; what?: string;
};
export type RoomChange = { change_id: string; op: string; path: string;
                           owner?: string; verb?: string };
export type RoomTrash = { files: number; bytes: number };
export type RoomInfo = {
  ok?: boolean; error?: string; path?: string; files?: number; available?: boolean;
  trash?: RoomTrash;
  levels?: Record<RoomTrustKind, "always" | "ask">; session?: RoomTrustKind[];
};

export type ServerMessage =
  | { type: "thinking"; text: string }
  | { type: "response"; text: string; id_mood?: number }
  | { type: "response_chunk"; text: string }
  | { type: "response_stream_reset" }
  | { type: "response_split"; text: string; id_mood?: number }
  | { type: "stats"; tokens?: number; tps?: number; ttft?: number; total?: number;
      gen?: number; prep_mood?: number; prep_recall?: number; cost?: number;
      ctx_tokens?: number; ctx_budget?: number;
      hist_tokens?: number; hist_budget?: number }
  | { type: "tool_call"; name: string; result: string }
  | { type: "detection"; matched: string[]; candidates: string[] }
  | { type: "system"; text: string }
  | { type: "image"; url: string; prompt?: string; gen_seconds?: number;
      media?: string }
  | { type: "video_embed"; video_id: string; url?: string }
  | { type: "app_status"; code?: string; text?: string }
  | { type: "session_ended"; reason: string; summary?: string; mood?: string }
  | { type: "model_state"; state: ModelLifecycleState }
  | { type: "notification"; title: string; body: string;
      kind?: NotificationKind; icon?: string }
  | {
      type: "reminder_card";
      record_id: string;
      kind: "one_shot" | "pre_event";
      title: string;
      event_at_iso?: string;
      fallback_text?: string;
    }
  | { type: "reminder_acknowledged"; record_id: string }
  | { type: "web_permission"; host: string }
  | { type: "room_approval"; id: string; kind: RoomTrustKind; timeout?: number;
      op?: string; path?: string; old?: string; new?: string;
      files?: string[]; tool?: string; what?: string }
  | { type: "room_approval_closed"; id: string; decision: RoomDecision | "timeout" }
  | { type: "room_change"; change_id: string; op: string; path: string;
      owner?: string; verb?: string }
  | { type: "addon_notice"; addon_id: string; name: string; text: string }
  | { type: "addon_panel"; addon_id: string; name: string; panel: AddonPanel | null; open?: boolean }
  | { type: "addons_changed"; addon_id?: string; reason?: string }
  | { type: "addon_sound"; addon_id: string; src: string }
  | ({ type: "base_widgets"; open?: string[] } & BaseWidgetsState)
  | { type: "widget_layout"; req: string; character: string; moves?: WidgetMove[] }
  | ({ type: "addon_command"; addon_id: string; name: string; command: string; reply: string; error?: boolean } & AddonAsks)
  | { type: "user_screen"; text: string; parts?: number }
  | {
      type: "persona_status";
      state: string | null;
      reason: string;
    }
  | {
      type: "portrait_updated";
      character_id: string;
      url: string;
    }
  | { type: "gacha_changed" }
  | { type: "debug"; tag: string; data?: unknown }
  | { type: "done" }
  | { type: "error"; text: string };

export type WidgetCounter = { id: number; title: string; value: number };
export type WidgetImage = { id: number; path: string; v?: string; missing?: boolean };
export type WidgetNote = { id: string; title: string; text: string; shared?: boolean; rev?: number };
export type WidgetTimer = { id: string; label: string; total: number; fire_at: number; done: boolean };
export type BaseWidgetsState = {
  character: string;
  counters: WidgetCounter[];
  closed: WidgetCounter[];
  images: WidgetImage[];
  notes: WidgetNote[];
  timers: WidgetTimer[];
  note_ids?: string[];
  shared_closed?: { id: string; title: string }[];
  limits?: {
    counters: number; images: number; notes?: number; title: number; min: number; max: number;
    timers?: number; timer_min?: number; timer_max?: number; timer_label?: number;
    note_text?: number;
  };
};
export type BaseWidgetsOp =
  | { op: "counter_add"; title?: string }
  | { op: "counter_step"; id: number; delta: number }
  | { op: "counter_title"; id: number; title: string }
  | { op: "counter_close"; id: number }
  | { op: "counter_restore"; id: number }
  | { op: "image_close"; id: number }
  | { op: "note_close"; id: string }
  | { op: "shared_add" }
  | { op: "shared_open"; id: string }
  | { op: "shared_edit"; id: string; text: string; base: string }
  | { op: "shared_title"; id: string; title: string }
  | { op: "timer_start"; seconds: number; label: string }
  | { op: "timer_add"; id: string }
  | { op: "timer_close"; id: string }
  | { op: "timer_again"; id: string };
export type BaseWidgetsResult = BaseWidgetsState & { ok: boolean; error?: string; id?: string };

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { headers: authHeaders() });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export interface CharacterListItem {
  id: string;
  baseline_id?: string;
  instance_id?: string | null;
  note?: string;
  gender?: string;
  name: string;
  core_identity: string;
  subtitle: string;
  short_description: string;
  avatar_portrait: string;
  avatar_chat: string;
  accent_color: string;
  number?: number | null;
  generation?: string;
  first_meeting_at?: number | null;
  training?: CardTraining;
  active: boolean;
  is_protected?: boolean;
  is_unlocked?: boolean;
  awaiting_unlock?: boolean;
}

export interface WardrobeOutfit {
  id: string;
  name: string;
  rating: string;
  prepared: boolean;
  queued: boolean;
  preparing: boolean;
  done: number;
  total: number;
  current: boolean;
  protected: boolean;
}

export interface WardrobeCurrentOutfit { id: string; name: string; default: boolean }

export type WardrobeStyling = GachaState & {
  worn_count: number;
  categories: Array<{
    key: string; label: string; locked: number;
    items: Array<{
      tag: string; label: string; category: string; rarity: string; rarity_label: string;
      worn: boolean; worn_as: string; source: "default" | "gacha" | "legacy";
    }>;
  }>;
};

export interface CloudEffort {
  session: string;
  reflection: string;
  other: string;
}

export interface CloudEndpoint {
  base: string;
  label: string;
  key_present: boolean;
  key_required: boolean;
  ready: boolean;
  model: string;
  profile: string;
  vision: string;
  service_thinking?: string;
  effort?: CloudEffort;
  current: boolean;
}

export interface CloudInfo {
  active: boolean;
  key_present: boolean;
  provider?: string;
  model?: string;
  key_required?: boolean;
  key_ok?: boolean;
  base?: string;
  model_id?: string;
  profile?: string;
  vision?: string;
  service_thinking?: string;
  effort?: CloudEffort;
  endpoints?: CloudEndpoint[];
  profiles?: Array<{ value: string; label: string; hint?: string }>;
  auto?: CloudAuto | null;
}

export interface CloudAuto { profile: string; vision: boolean }

export const api = {
  character: () => fetchJson<CharacterResponse>("/api/character"),
  characters: () => fetchJson<{ characters: CharacterListItem[] }>("/api/characters"),
  selectCharacter: (id: string, secret?: string) =>
    postJson<{ status?: string; name?: string; error?: string;
               locked?: boolean; wrong_password?: boolean }>(
      `/api/characters/${id}/select`,
      secret ? { secret } : undefined,
    ),
  protectCharacter: (id: string, password: string) =>
    postJson<{ ok: boolean; error?: string; recovery_code?: string }>(
      `/api/characters/${id}/protect`, { password }),
  unprotectCharacter: (id: string, secret: string) =>
    postJson<{ ok: boolean; error?: string; wrong_password?: boolean }>(
      `/api/characters/${id}/unprotect`, { secret }),
  changeCharacterPassword: (id: string, oldSecret: string, newPassword: string) =>
    postJson<{ ok: boolean; error?: string; wrong_password?: boolean }>(
      `/api/characters/${id}/password`,
      { old_secret: oldSecret, new_password: newPassword }),
  setCharacterNote: (id: string, note: string) =>
    postJson<{ ok: boolean; error?: string; note?: string; max_length?: number }>(
      `/api/characters/${id}/note`, { note }),
  importCharacter: (path: string) =>
    postJson<{ ok: boolean; error?: string; id?: string; baseline_id?: string; name?: string }>(
      "/api/characters/import",
      { path },
    ),
  openCharactersFolder: () =>
    postJson<{ ok: boolean; error?: string; path?: string }>("/api/characters/open-folder", {}),
  attachDocument: (path: string, quiet = false) =>
    postJson<{ ok: boolean; error?: string; name?: string; mode?: "full" | "rag";
               tokens?: number; pages?: number; chunks?: number }>(
      "/api/document",
      { path, quiet },
    ),
  identity: () => fetchJson<IdentityResponse>("/api/identity"),
  memory: () => fetchJson<MemoryResponse>("/api/memory/records"),
  prompt: () => fetchJson<{ prompt: string; tokens_approx: number }>("/api/prompt"),
  setRelationshipAxes: (axes: Record<string, number>) =>
    postJson<{ changed: Record<string, number>; tier: string; axes: Record<string, number> }>(
      "/api/debug/set_relationship_axes",
      axes,
    ),
  loops: () =>
    fetchJson<{
      open_loops: Array<{
        title: string;
        kind?: string;
        subject?: string;
        salience?: number;
        my_opinion?: string;
      }>;
    }>("/api/debug/loops"),
  profile: () =>
    fetchJson<{ summary: string; preferences: string[]; rules: string[] }>(
      "/api/debug/profile",
    ),
  drawingStyles: () =>
    fetchJson<{
      active: string;
      character_override: string | null;
      renderer_id: string;
      styles: Array<{
        id: string;
        name: string;
        description: string;
        renderer_id: string;
        tags: string[];
        source: string;
      }>;
    }>("/api/debug/drawing/styles"),
  deleteDrawingStyle: (styleId: string) =>
    postJson<{ ok?: boolean; removed?: string; error?: string }>(
      "/api/debug/drawing/delete-style", { style_id: styleId }),
  getSettings: () =>
    fetchJson<Record<string, boolean | number | string>>("/api/settings"),
  updateSettings: (patch: Record<string, boolean | number | string>) =>
    postJson<Record<string, boolean | number | string>>("/api/settings", patch),
  models: () =>
    fetchJson<{
      current: string;
      models: Array<{
        key: string;
        label: string;
        available: boolean;
        cloud?: boolean;
        ctx_steps?: Array<{ ctx: number; hist: number }>;
        ctx_current?: number;
        ctx_default?: number;
        downloadable?: boolean;
        download_size?: number;
        download?: { status: string; downloaded: number; total: number; error: string };
      }>;
    }>("/api/models"),
  downloadModel: (choice: string) =>
    postJson<{ queued?: string[]; note?: string; error?: string }>(
      "/api/models/download",
      { choice },
    ),
  characterTheme: () =>
    fetchJson<{ theme: Record<string, string> | null }>("/api/character/theme"),
  characterUiStructure: (id: string, dark = false) =>
    fetchJson<{ structure: Record<string, unknown> | null }>(
      `/api/characters/${encodeURIComponent(id)}/ui/structure${dark ? "?dark=1" : ""}`,
    ),
  characterInfo: () =>
    fetchJson<{
      id?: string; name?: string; version?: string; lore?: string;
      relations?: Record<string, { lastProgress: number; newProgress: number; tier: string; label: string }>;
      ctx_fill?: number; error?: string;
      stats?: {
        days: number; first_meeting_at?: number | null; since?: number | null;
        sessions: number; messages: number; messages_user: number;
        messages_assistant: number; images: number;
        longest_messages?: number; longest_minutes?: number; talk_minutes?: number;
        streak_days?: number; best_streak_days?: number;
        proactive_sent?: number; proactive_answered?: number;
        moods_top?: Array<[string, number]>;
      };
      thoughts?: CardEntriesSection;
      diary?: CardEntriesSection;
      training?: CardTraining | null;
      character_tab?: {
        unlocked: boolean; tier_required: string; label_required: string;
        goal_rate?: number; goal_stage?: number | null; goal_stage_label?: string;
        goal_override?: boolean;
        axes: Array<{ key: string; label: string; left: string; right: string; value: number;
                      norm?: number; band_lo?: number; band_hi?: number;
                      goal?: number; goal_label?: string;
                      wish_down?: string; wish_up?: string;
                      hint_down?: string; hint_up?: string }>;
        traits: Array<{ id: string; text: string; description?: string; hook?: string;
                        kind: string; innate?: boolean; special?: boolean;
                        activated_at?: number; source_event?: string;
                        charge?: number; charge_max?: number; weak?: boolean;
                        grew_from?: string; excess?: boolean;
                        struck?: { left: number; source: string } }>;
        emerging?: Array<{ id: string; kind?: string; text: string; hook?: string;
                           special?: boolean; marks: number; need: number;
                           ready?: boolean }>;
      };
    }>("/api/character/info"),
  characterInfoSeen: () => postJson<{ ok?: boolean }>("/api/character/info/seen", {}),
  setAxisGoal: (axis: string, dir: number) =>
    postJson<{ axis?: string; goal?: number; goal_label?: string; changed?: boolean;
               goals?: Record<string, number>; cleared?: string[]; error?: string }>(
      "/api/character/axis_goal", { axis, dir }),
  gallery: () =>
    fetchJson<{ items: GalleryItem[]; count: number; max: number; error?: string }>("/api/gallery"),
  galleryAdd: (url: string) =>
    postJson<{ ok?: boolean; item?: GalleryItem; error?: string }>("/api/gallery/add", { url }),
  galleryRemove: (id: string) =>
    postJson<{ ok?: boolean; error?: string }>("/api/gallery/remove", { id }),
  gacha: () => fetchJson<GachaState>("/api/gacha"),
  gachaPull: () => postJson<GachaPullResult>("/api/gacha/pull", {}),
  gachaPullBatch: (count = 10) =>
    postJson<GachaBatchResult>("/api/gacha/pull-batch", { count }),
  webPermission: (host: string, allow: boolean) =>
    postJson<{ host?: string; allowed?: boolean; error?: string }>(
      "/api/web/permission", { host, allow }),
  roomApproval: (id: string, decision: RoomDecision) =>
    postJson<{ ok?: boolean; error?: string }>("/api/room/approval", { id, decision }),
  roomUndo: (change_id: string) =>
    postJson<{ ok?: boolean; done?: string; error?: string }>("/api/room/undo", { change_id }),
  characterRoom: (id: string) =>
    fetchJson<RoomInfo>(`/api/characters/${encodeURIComponent(id)}/room`),
  openCharacterRoom: (id: string) =>
    postJson<{ ok?: boolean; error?: string; path?: string }>(
      `/api/characters/${encodeURIComponent(id)}/room/open`, {}),
  setRoomTrust: (id: string, kind: RoomTrustKind, level: "always" | "ask") =>
    postJson<RoomInfo>(`/api/characters/${encodeURIComponent(id)}/room/trust`, { kind, level }),
  emptyRoomTrash: (id: string) =>
    postJson<{ ok?: boolean; error?: string; removed?: number; left?: number;
               trash?: RoomTrash }>(
      `/api/characters/${encodeURIComponent(id)}/room/trash/empty`, {}),
  gachaSphere: (tag: string, color: string, pattern = "") =>
    postJson<{ ok?: boolean; tag?: string; color?: string; pattern?: string; spheres?: number;
               styling?: any; error?: string }>("/api/gacha/sphere", { tag, color, pattern }),
  gachaAchievements: () => fetchJson<GachaAchievements>("/api/gacha/achievements"),
  gestures: () => fetchJson<GesturesPayload>("/api/gestures"),
  switchModel: (choice: string) =>
    postJson<{ ok?: boolean; current?: string; label?: string; note?: string; error?: string }>(
      "/api/model",
      { choice },
    ),
  modelPresets: () => fetchJson<ModelPresetsResponse>("/api/models/presets"),
  applyModelPreset: (preset: string) =>
    postJson<{ ok?: boolean; current?: string; label?: string; model_label?: string; restart?: boolean; error?: string }>(
      "/api/model/preset",
      { preset },
    ),
  setModelCtx: (ctx: number, choice?: string) =>
    postJson<{ ok?: boolean; choice?: string; ctx?: number; hist?: number; note?: string; error?: string }>(
      "/api/model/ctx",
      choice ? { ctx, choice } : { ctx },
    ),
  polishGrammar: (text: string, messages?: Array<{ role: string; content: string }>) =>
    postJson<{ original: string; corrected: string; error?: string }>(
      "/api/debug/grammar",
      { text, messages },
    ),
  capabilities: () =>
    fetchJson<{ drawing: boolean; vision: boolean }>("/api/capabilities"),
  wardrobe: () =>
    fetchJson<{
      outfits: WardrobeOutfit[]; preparing: string | null;
      current_outfit: WardrobeCurrentOutfit | null; styling: WardrobeStyling | null;
    }>("/api/wardrobe"),
  prepareOutfit: (outfit_id: string) =>
    postJson<{ status?: string; error?: string; busy_with?: string } & Partial<WardrobeOutfit>>(
      "/api/wardrobe/prepare",
      { outfit_id },
    ),
  regenerateOutfit: (outfit_id: string) =>
    postJson<{ status?: string; error?: string; busy_with?: string; worn_reset?: boolean } & Partial<WardrobeOutfit>>(
      "/api/wardrobe/regenerate",
      { outfit_id },
    ),
  migrationStatus: () =>
    fetchJson<{ migrating: boolean; done: number; total: number }>("/api/migration"),
  setupStatus: () =>
    fetchJson<{
      needs_setup: boolean;
      agreement_ok?: boolean;
      terms_version?: string;
      gpu: { has_gpu: boolean; name: string; vram_gb: number };
      recommended_quant: string;
      choice?: string;
      presets?: Array<{
        key: string; label: string; hint: string; size: number; missing_size: number;
        vision: boolean; vram_gb: number; current: boolean;
      }>;
      models: Array<{
        key: string; role: string; quant: string;
        filename: string; size: number; present: boolean; has_url: boolean;
      }>;
      missing: string[];
      downloading: boolean;
      progress: Array<{
        key: string; status: string; downloaded: number; total: number; error: string;
      }>;
      cloud?: CloudInfo;
      user_gender?: string;
    }>("/api/setup/status"),
  cloudInfo: () => fetchJson<CloudInfo>("/api/cloud"),
  cloudProfile: (model: string, base: string) =>
    fetchJson<{ auto: CloudAuto | null }>(
      `/api/cloud/profile?model=${encodeURIComponent(model)}&base=${encodeURIComponent(base)}`),
  cloudModels: (base: string, key?: string) =>
    postJson<{ ok?: boolean; models?: string[];
               recommended?: Array<{ id: string; label: string; hint: string }>;
               field?: string; error?: string }>(
      "/api/cloud/models", key ? { base, key } : { base }),
  cloudConnect: (form: { base: string; model: string; key?: string;
                         profile?: string; vision?: string;
                         service_thinking?: string; effort?: CloudEffort }) =>
    postJson<{ ok?: boolean; choice?: string; label?: string; verified?: boolean;
               warning?: string; field?: string; error?: string }>(
      "/api/cloud/connect", form),
  cloudOptions: (patch: { service_thinking?: string; effort?: Partial<CloudEffort> }) =>
    postJson<{ ok?: boolean; service_thinking?: string; effort?: CloudEffort; error?: string }>(
      "/api/cloud/options", patch),
  cloudForget: (base: string) =>
    postJson<{ ok?: boolean; endpoints?: CloudEndpoint[]; error?: string }>(
      "/api/cloud/forget", { base }),
  charactersMock: (count: number) =>
    postJson<{ count: number }>("/api/characters/mock", { count }),
  setupMock: (on: boolean, vram?: number, termsOnly?: boolean, keyOnly?: boolean) =>
    postJson<{ on: boolean; vram: number }>("/api/setup/mock",
      { on, vram, terms_only: !!termsOnly, key_only: !!keyOnly }),
  setupStart: (preset?: string, userGender?: string) =>
    postJson<{ started?: boolean; queued?: string[]; choice?: string; error?: string }>(
      "/api/setup/start", {
        ...(preset ? { preset } : {}),
        ...(userGender ? { user_gender: userGender } : {}),
      }),
  setupAgreement: () =>
    postJson<{ ok?: boolean; version?: string; error?: string }>(
      "/api/setup/agreement", { adult: true }),
  imagegenStatus: () =>
    fetchJson<{
      installed: boolean;
      drawing_available: boolean;
      drawing_state?: string;
      drawing_message?: string;
      drawing_detail?: string;
      components: Array<{
        key: string; title: string; license: string; agpl: boolean; present: boolean;
        user_provided?: boolean; optional?: boolean; broken?: boolean; error?: string;
      }>;
      missing: string[];
      broken?: string[];
      agpl_components: string[];
      missing_nodes?: string[];
      installing: boolean;
      progress: Array<{ key: string; status: string; downloaded: number; total: number; error: string }>;
      install_log?: string;
    }>("/api/imagegen/status"),
  imagegenInstall: (agplConsent: boolean) =>
    postJson<{
      started: boolean; error?: string; queued?: string[]; agpl_components?: string[];
      busy_with?: string;
    }>(
      "/api/imagegen/install",
      { agpl_consent: agplConsent },
    ),
  imagegenRestart: () =>
    postJson<{ ok: boolean; error?: string; busy_with?: string }>("/api/imagegen/restart", {}),
  imagegenInstallNonAgpl: () =>
    postJson<{ started: boolean; queued?: string[] }>(
      "/api/imagegen/install",
      { non_agpl_only: true },
    ),
  imagegenCheckpoint: (path: string) =>
    postJson<{
      ok: boolean; error?: string; copying?: boolean;
      pipeline?: { id: string; name: string; workflow: string };
    }>(
      "/api/imagegen/checkpoint",
      { path },
    ),
  addons: () =>
    fetchJson<{ addons: AddonInfo[]; allow_dangerous?: boolean }>("/api/addons"),
  setAddon: (id: string, enabled: boolean, accept?: string[], risksAck?: boolean) =>
    postJson<AddonToggleResult>(`/api/addons/${id}`, accept
      ? { enabled, accept, ...(risksAck ? { risks_ack: true } : {}) }
      : { enabled }),
  setAddonPolicy: (allowDangerous: boolean) =>
    postJson<{ ok: boolean; allow_dangerous: boolean }>("/api/addons/policy",
      { allow_dangerous: allowDangerous }),
  installAddon: (path: string) =>
    postJson<{
      ok: boolean; error?: string; replaced?: string | null;
      needs_consent?: boolean; permissions?: AddonPermission[];
      addon?: { id: string; name: string; description: string };
    }>(
      "/api/addons/install",
      { path },
    ),
  addonUi: () =>
    fetchJson<{ markup: AddonMarkupRule[]; panels: AddonPanelEntry[]; commands?: AddonCommand[];
               transform?: AddonTransform[];
               interactions?: AddonInteraction[] }>(
      "/api/addons/ui"),
  addonLog: (id: string, lines = 200) =>
    fetchJson<{ ok: boolean; lines?: string[]; error?: string }>(
      `/api/addons/${id}/log?lines=${lines}`),
  widgetField: (body: { character: string; open: string[]; expanded: boolean }) =>
    postJson<{ ok: boolean; error?: string }>("/api/widgets/field", body),
  widgetLayout: (body: { req: string; character: string } & Partial<FieldLayout>) =>
    postJson<{ ok: boolean; error?: string }>("/api/widgets/layout", body),
  baseWidgets: () => fetchJson<BaseWidgetsResult>("/api/widgets/base"),
  baseWidgetsChange: (character: string, change: BaseWidgetsOp) =>
    postJson<BaseWidgetsResult>("/api/widgets/base", { character, ...change }),
  addonAction: (id: string, action: string, args?: Record<string, unknown>) =>
    postJson<AddonActionResult>(`/api/addons/${id}/action`, { action, args: args || {} }),
  addonAnswer: (id: string, body: { token: string; value?: unknown;
                                    file?: { name: string; text: string }; cancel?: boolean }) =>
    postJson<AddonActionResult>(`/api/addons/${id}/answer`, body),
  setAddonSettings: (id: string, values: Record<string, boolean | string | number>) =>
    postJson<{ ok: boolean; error?: string; values?: Record<string, boolean | string | number> }>(
      `/api/addons/${id}/settings`,
      { values },
    ),
};

export interface AddonPermission {
  id: string;
  label: string;
  detail: string;
  loud: boolean;
  danger?: boolean;
  risks?: string[];
  note?: string;
}

export interface AddonInteraction {
  addon_id: string;
  addon_name: string;
  id: string;
  title: string;
  label: string;
  token: string;
}

export interface AddonSettingDesc {
  key: string;
  type: "toggle" | "select" | "range";
  label: string;
  default: boolean | string | number;
  options?: { value: string; label: string }[];
  min?: number;
  max?: number;
  step?: number;
}

export interface AddonInfo {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
  switched_on?: boolean;
  capabilities: string[];
  permissions?: AddonPermission[];
  needs_consent?: boolean;
  errors?: string[];
  disabled_reason?: string | null;
  danger?: boolean;
  danger_reason?: string | null;
  has_code?: boolean;
  tools?: string[];
  commands?: string[];
  settings?: AddonSettingDesc[];
  setting_values?: Record<string, boolean | string | number>;
}

export type AddonToggleResult = {
  ok: boolean;
  addon: string;
  enabled?: boolean;
  needs_consent?: boolean;
  dangerous_off?: boolean;
  permissions?: AddonPermission[];
  errors?: string[];
  error?: string;
};

export interface AddonMarkupRule {
  marker: string;
  close?: string;
  color?: string;
  weight?: number;
  italic?: boolean;
  effect?: string;
  font?: string;
  addon_id: string;
}

export interface AddonCommand {
  name: string;
  description: string;
  usage: string;
  addon_id: string;
  addon_name: string;
}

export type AddonPanelItem =
  | { type: "text"; text: string }
  | { type: "stat"; label: string; value: string }
  | { type: "bar"; label: string; value: number; max: number }
  | { type: "list"; items: string[] }
  | { type: "button"; label: string; action: string; args: Record<string, unknown>; confirm?: string }
  | { type: "image"; src: string; alt: string; width?: number; height?: number }
  | { type: "board"; cols: number; cells: AddonBoardCell[]; action?: string;
      args?: Record<string, unknown> }
  | { type: "row"; items: AddonPanelItem[] };

export interface AddonBoardCell {
  text: string;
  tone?: "a" | "b";
  mark?: boolean;
  off?: boolean;
}

export interface AddonPanel {
  title?: string;
  width?: number;
  items: AddonPanelItem[];
}

export interface AddonPanelEntry {
  addon_id: string;
  name: string;
  panel: AddonPanel;
}

export interface AddonTransform {
  addon_id: string;
  clean: string[];
  replace: { from: string; to: string }[];
}

export interface AddonDialogAsk {
  token: string;
  kind: "confirm" | "input" | "choice";
  title: string;
  text: string;
  ok: string;
  input?: { placeholder: string; value: string; max: number };
  choices?: { label: string; value: string }[];
}

export interface AddonAsks {
  sound?: string;
  open?: boolean;
  dialog?: AddonDialogAsk;
  export?: { name: string; text: string };
  import?: { token: string; accept: string[]; title: string };
  say?: string;
}

export interface AddonActionResult extends AddonAsks {
  ok: boolean;
  error?: string;
  notice?: string | null;
  panel?: AddonPanel | null;
}

export type ChatCallbacks = {
  onThinking?: (text: string) => void;
  onResponse?: (text: string, id_mood?: number) => void;
  onResponseChunk?: (text: string) => void;
  onStreamReset?: () => void;
  onResponseSplit?: (text: string, id_mood?: number) => void;
  onStats?: (stats: ChatStats) => void;
  onToolCall?: (name: string, result: string) => void;
  onDetection?: (matched: string[], candidates: string[]) => void;
  onSystem?: (text: string) => void;
  onImage?: (url: string, prompt?: string, gen_seconds?: number,
             media?: string) => void;
  onVideoEmbed?: (videoId: string, url?: string) => void;
  onAppStatus?: (text: string, code?: string) => void;
  onSessionEnded?: (reason: string, summary?: string, mood?: string) => void;
  onModelState?: (state: ModelLifecycleState) => void;
  onNotification?: (title: string, body: string, opts?: NotificationOptions) => void;
  onReminderCard?: (card: {
    record_id: string;
    kind: "one_shot" | "pre_event";
    title: string;
    event_at_iso?: string;
    fallback_text?: string;
  }) => void;
  onReminderAcknowledged?: (record_id: string) => void;
  onWebPermission?: (host: string) => void;
  onRoomApproval?: (req: RoomApproval) => void;
  onRoomApprovalClosed?: (id: string, decision: RoomDecision | "timeout") => void;
  onRoomChange?: (change: RoomChange) => void;
  onAddonNotice?: (addonId: string, name: string, text: string) => void;
  onAddonPanel?: (addonId: string, name: string, panel: AddonPanel | null, open?: boolean) => void;
  onAddonsChanged?: (addonId?: string, reason?: string) => void;
  onAddonSound?: (addonId: string, src: string) => void;
  onBaseWidgets?: (state: BaseWidgetsState, open: string[]) => void;
  onWidgetLayout?: (req: string, character: string, moves: WidgetMove[]) => void;
  onAddonCommand?: (msg: { addon_id: string; name: string; command: string; reply: string; error?: boolean } & AddonAsks) => void;
  onUserScreen?: (text: string, parts: number) => void;
  onPersonaStatus?: (state: string | null, reason: string) => void;
  onPortraitUpdated?: (character_id: string, url: string) => void;
  onGachaChanged?: () => void;
  onDebug?: (tag: string, data?: unknown) => void;
  onDone?: () => void;
  onError?: (text: string) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
};

export class ChatSocket {
  private ws: WebSocket | null = null;
  private callbacks: ChatCallbacks;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(callbacks: ChatCallbacks) {
    this.callbacks = callbacks;
  }

  connect() {
    if (this.ws?.readyState === WebSocket.OPEN) return;

    this.ws = new WebSocket(`${WS_BASE}/api/chat`, wsProtocols());

    this.ws.onopen = () => {
      this.callbacks.onConnect?.();
    };

    this.ws.onmessage = (event) => {
      try {
        const msg: ServerMessage = JSON.parse(event.data);
        switch (msg.type) {
          case "thinking":
            this.callbacks.onThinking?.(msg.text);
            break;
          case "response":
            this.callbacks.onResponse?.(msg.text, msg.id_mood);
            break;
          case "response_chunk":
            this.callbacks.onResponseChunk?.(msg.text);
            break;
          case "response_stream_reset":
            this.callbacks.onStreamReset?.();
            break;
          case "response_split":
            this.callbacks.onResponseSplit?.(msg.text, msg.id_mood);
            break;
          case "stats":
            this.callbacks.onStats?.({ tokens: msg.tokens, tps: msg.tps, ttft: msg.ttft, total: msg.total,
                                       gen: msg.gen, prep_mood: msg.prep_mood,
                                       prep_recall: msg.prep_recall,
                                       cost: msg.cost,
                                       ctx_tokens: msg.ctx_tokens, ctx_budget: msg.ctx_budget,
                                       hist_tokens: msg.hist_tokens, hist_budget: msg.hist_budget });
            break;
          case "tool_call":
            this.callbacks.onToolCall?.(msg.name, msg.result);
            break;
          case "detection":
            this.callbacks.onDetection?.(msg.matched, msg.candidates);
            break;
          case "system":
            this.callbacks.onSystem?.(msg.text);
            break;
          case "image":
            this.callbacks.onImage?.(msg.url, msg.prompt, msg.gen_seconds, msg.media);
            break;
          case "video_embed":
            this.callbacks.onVideoEmbed?.(msg.video_id, msg.url);
            break;
          case "app_status":
            this.callbacks.onAppStatus?.(msg.text || "", msg.code);
            break;
          case "session_ended":
            this.callbacks.onSessionEnded?.(msg.reason, msg.summary, msg.mood);
            break;
          case "model_state":
            this.callbacks.onModelState?.(msg.state);
            break;
          case "notification":
            this.callbacks.onNotification?.(msg.title, msg.body,
                                            { kind: msg.kind, icon: msg.icon });
            break;
          case "reminder_card":
            this.callbacks.onReminderCard?.({
              record_id: msg.record_id,
              kind: msg.kind,
              title: msg.title,
              event_at_iso: msg.event_at_iso,
              fallback_text: msg.fallback_text,
            });
            break;
          case "reminder_acknowledged":
            this.callbacks.onReminderAcknowledged?.(msg.record_id);
            break;
          case "web_permission":
            if (msg.host) this.callbacks.onWebPermission?.(msg.host);
            break;
          case "room_approval": {
            const { type: _t, ...req } = msg;
            if (req.id) this.callbacks.onRoomApproval?.(req);
            break;
          }
          case "room_approval_closed":
            this.callbacks.onRoomApprovalClosed?.(msg.id, msg.decision);
            break;
          case "room_change": {
            const { type: _t, ...change } = msg;
            if (change.path) this.callbacks.onRoomChange?.(change);
            break;
          }
          case "addon_notice":
            if (msg.text) this.callbacks.onAddonNotice?.(msg.addon_id, msg.name, msg.text);
            break;
          case "addon_panel":
            this.callbacks.onAddonPanel?.(msg.addon_id, msg.name, msg.panel, msg.open);
            break;
          case "addons_changed":
            this.callbacks.onAddonsChanged?.(msg.addon_id, msg.reason);
            break;
          case "addon_sound":
            if (msg.src) this.callbacks.onAddonSound?.(msg.addon_id, msg.src);
            break;
          case "base_widgets": {
            const { type: _t, open, ...state } = msg;
            this.callbacks.onBaseWidgets?.(state, Array.isArray(open) ? open : []);
            break;
          }
          case "widget_layout":
            this.callbacks.onWidgetLayout?.(msg.req, msg.character,
              Array.isArray(msg.moves) ? msg.moves : []);
            break;
          case "addon_command":
            this.callbacks.onAddonCommand?.(msg);
            break;
          case "user_screen":
            this.callbacks.onUserScreen?.(msg.text, Math.max(1, Number(msg.parts) || 1));
            break;
          case "persona_status":
            this.callbacks.onPersonaStatus?.(msg.state, msg.reason);
            break;
          case "portrait_updated":
            this.callbacks.onPortraitUpdated?.(msg.character_id, msg.url);
            break;
          case "gacha_changed":
            this.callbacks.onGachaChanged?.();
            break;
          case "debug":
            this.callbacks.onDebug?.(msg.tag, msg.data);
            break;
          case "done":
            this.callbacks.onDone?.();
            break;
          case "error":
            this.callbacks.onError?.(msg.text);
            break;
        }
      } catch {
      }
    };

    this.ws.onclose = () => {
      this.callbacks.onDisconnect?.();
      this.reconnectTimer = setTimeout(() => this.connect(), 3000);
    };

    this.ws.onerror = () => {
    };
  }

  send(text: string, image?: string, origin?: "app") {
    if (this.ws?.readyState === WebSocket.OPEN) {
      const msg: { type: string; text: string; image?: string; origin?: string } = { type: "message", text };
      if (image) msg.image = image;
      if (origin) msg.origin = origin;
      this.ws.send(JSON.stringify(msg));
    }
  }

  keystroke() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "keystroke" }));
    }
  }

  typing() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "typing" }));
    }
  }

  acknowledgeReminder(record_id: string) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: "acknowledge_reminder",
        record_id,
      }));
    }
  }

  endSession() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "end_session" }));
    }
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.ws?.close();
    this.ws = null;
  }

  get connected() {
    return this.ws?.readyState === WebSocket.OPEN;
  }
}
