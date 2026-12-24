import { api } from "./api";
import { addonPanelIds, subscribeAddonUi } from "./addonUi";
import { VIDEO_WIDGET_ID, baseInstanceIds, subscribeBaseWidgets } from "./baseWidgets";
import { addonWidgetId, subscribeWidgets, widgetsNow } from "./widgets";

const SETTLE_MS = 60;

let _sent = "";
let _timer: ReturnType<typeof setTimeout> | null = null;
let _force = false;
let _started = false;

function _summary(): { character: string; open: string[]; expanded: boolean } | null {
  const w = widgetsNow();
  if (!w.character) return null;
  const open = [...addonPanelIds().map(addonWidgetId), VIDEO_WIDGET_ID]
    .filter((id) => w.layout[id]?.open);
  open.push(...baseInstanceIds());
  return { character: w.character, open, expanded: w.fieldOpen };
}

async function _flush(): Promise<void> {
  _timer = null;
  const force = _force;
  _force = false;
  const body = _summary();
  if (!body) return;
  const key = JSON.stringify(body);
  if (!force && key === _sent) return;
  _sent = key;
  try {
    await api.widgetField(body);
  } catch {
    if (_sent === key) _sent = "";
  }
}

export function reportWidgetField(force = false): void {
  if (force) _force = true;
  if (_timer !== null) return;
  _timer = setTimeout(() => { void _flush(); }, SETTLE_MS);
}

export function startWidgetReport(): void {
  if (_started) return;
  _started = true;
  subscribeWidgets(() => reportWidgetField());
  subscribeAddonUi(() => reportWidgetField());
  subscribeBaseWidgets(() => reportWidgetField());
  reportWidgetField(true);
}
