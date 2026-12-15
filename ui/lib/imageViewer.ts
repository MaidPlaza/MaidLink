import { API_BASE } from "@/lib/url";

export type ViewerRequest = {
  id: string;
  url: string;
  width?: number;
  height?: number;
  mode?: "gallery" | "chat";
  title?: string;
  intent?: string;
  added_at?: number;
};

export function viewerTheme(): { bar?: string; fg?: string; stage?: string } {
  try {
    const cs = getComputedStyle(document.documentElement);
    const v = (n: string) => cs.getPropertyValue(n).trim();
    return {
      bar: v("--chat-character-information-gallery-viewer-bar-background") || "",
      fg: v("--chat-character-information-gallery-viewer-font-color") || "",
      stage: v("--chat-character-information-gallery-viewer-stage-background") || "",
    };
  } catch {
    return {};
  }
}

export function openInViewer(req: ViewerRequest): boolean {
  const bridge = (window as unknown as {
    maidlink?: { openImageViewer?: (payload: unknown) => unknown };
  }).maidlink;
  if (!bridge || typeof bridge.openImageViewer !== "function") return false;
  bridge.openImageViewer({ ...req, api: API_BASE, theme: viewerTheme() });
  return true;
}
