import { api } from "./api";
import { widgetsNow } from "./widgets";

export type WidgetMove = { id: string; x?: number; y?: number; w?: number };
export type CellRect = { x: number; y: number; w: number; h: number };
export type FieldLayout = {
  field: { w: number; h: number; open: boolean };
  widgets: (CellRect & { id: string; z: number; placed: boolean; min?: number; max?: number })[];
  blocked: CellRect[];
  portrait: CellRect | null;
};

type Handler = (moves: WidgetMove[], reply: (layout: FieldLayout) => void) => void;
let _handler: Handler | null = null;

export function onFieldAsk(handler: Handler): () => void {
  _handler = handler;
  return () => { if (_handler === handler) _handler = null; };
}

export function askField(req: string, character: string, moves: WidgetMove[]): void {
  const answer = (layout: FieldLayout | null) => {
    void api.widgetLayout({ req, character: widgetsNow().character, ...layout }).catch(() => {
    });
  };
  if (!_handler || widgetsNow().character !== character) answer(null);
  else _handler(moves, answer);
}
