import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { CloseOutlined } from '@ant-design/icons';
import type { MaskBBox } from './banana-slides/types';
import './region-mask-overlay.css';

export type Region = MaskBBox;
export type RegionRect = { x: number; y: number; w: number; h: number };
type Point = { x: number; y: number };
type Gesture = Point & { id: number; index: number; mode: 'draw' | 'move' | 'resize'; box?: Region };
type Props = {
  enabled: boolean;
  regions: Region[];
  onChange: (regions: Region[]) => void;
  multiple?: boolean;
  disabled?: boolean;
  max?: number;
};

export const centeredRegion: Region = { x1: .25, y1: .25, x2: .75, y2: .75 };
export const asRect = ({ x1, y1, x2, y2 }: Region): RegionRect => ({ x: x1, y: y1, w: x2 - x1, h: y2 - y1 });
export const asRegion = ({ x, y, w, h }: RegionRect): Region => ({ x1: x, y1: y, x2: x + w, y2: y + h });
const clamp = (v: number, min = 0, max = 1) => Math.min(max, Math.max(min, v));
function point(event: PointerEvent<HTMLDivElement>): Point {
  const rect = event.currentTarget.getBoundingClientRect();
  return { x: clamp((event.clientX - rect.left) / rect.width), y: clamp((event.clientY - rect.top) / rect.height) };
}
function adjust(box: Region, delta: Point, resize: boolean): Region {
  if (resize) return { ...box, x2: clamp(box.x2 + delta.x, box.x1 + .02), y2: clamp(box.y2 + delta.y, box.y1 + .02) };
  const { w, h } = asRect(box);
  const x = clamp(box.x1 + delta.x, 0, 1 - w);
  const y = clamp(box.y1 + delta.y, 0, 1 - h);
  return asRegion({ x, y, w, h });
}
function preview(drag: Gesture, end: Point): Region {
  if (drag.box) return adjust(drag.box, { x: end.x - drag.x, y: end.y - drag.y }, drag.mode === 'resize');
  return { x1: Math.min(drag.x, end.x), y1: Math.min(drag.y, end.y), x2: Math.max(drag.x, end.x), y2: Math.max(drag.y, end.y) };
}

/** Place directly over the displayed pixels, never over the letterboxed stage. */
export function RegionMaskOverlay({ enabled, regions, onChange, multiple = false, disabled = false, max = 12 }: Props) {
  const gesture = useRef<Gesture | null>(null);
  const [draft, setDraft] = useState<{ box: Region; index: number }>();
  const active = enabled && !disabled;
  const cancel = () => { gesture.current = null; setDraft(undefined); };
  useEffect(() => { if (!active) cancel(); }, [active]);

  function commit(index: number, box: Region) {
    if (box.x2 - box.x1 < .01 || box.y2 - box.y1 < .01) return;
    if (!multiple) onChange([box]);
    else if (index >= 0) onChange(regions.map((r, i) => i === index ? box : r));
    else if (regions.length < max) onChange([...regions, box]);
  }

  function begin(event: PointerEvent<HTMLDivElement>) {
    if (!active || gesture.current || !event.isPrimary || event.button !== 0) return;
    const target = event.target as HTMLElement;
    if (target.closest('button')) return;
    const hit = target.closest<HTMLElement>('[data-region-index]');
    const index = hit ? Number(hit.dataset.regionIndex) : -1;
    if (!hit && multiple && regions.length >= max) return;
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    gesture.current = { ...point(event), id: event.pointerId, index, box: regions[index],
      mode: !hit ? 'draw' : target.closest('[data-resize]') ? 'resize' : 'move' };
    if (hit) hit.focus({ preventScroll: true });
    else event.currentTarget.focus({ preventScroll: true });
  }

  function key(event: KeyboardEvent<HTMLDivElement>, index: number) {
    if (!active || event.target !== event.currentTarget) return;
    const step = .01;
    const deltas: Record<string, Point> = {
      ArrowLeft: { x: -step, y: 0 }, ArrowRight: { x: step, y: 0 },
      ArrowUp: { x: 0, y: -step }, ArrowDown: { x: 0, y: step },
    };
    if (event.key === 'Escape' && gesture.current) cancel();
    else if (event.key === 'Enter' && index < 0) commit(-1, centeredRegion);
    else if (index >= 0 && ['Backspace', 'Delete'].includes(event.key)) onChange(regions.filter((_, i) => i !== index));
    else if (index >= 0 && deltas[event.key]) commit(index, adjust(regions[index], deltas[event.key], event.shiftKey));
    else return;
    event.preventDefault(); event.stopPropagation();
  }

  const boxes = draft && draft.index < 0 ? [...(multiple ? regions : []), draft.box] : regions;
  return <div className="region-mask-overlay" data-enabled={active} tabIndex={active ? 0 : -1} role="group"
    aria-label="画面选区，拖动框选或按回车创建居中选区" onKeyDown={e => key(e, -1)}
    onPointerDown={begin} onPointerMove={event => {
      const drag = gesture.current;
      if (active && drag?.id === event.pointerId) setDraft({ index: drag.index, box: preview(drag, point(event)) });
    }} onPointerUp={event => {
      const drag = gesture.current;
      if (drag?.id !== event.pointerId) return;
      if (active) commit(drag.index, preview(drag, point(event)));
      cancel();
    }} onPointerCancel={cancel} onLostPointerCapture={cancel}>
    {boxes.map((original, index) => {
      const box = draft?.index === index ? draft.box : original;
      const { x, y, w, h } = asRect(box);
      return <div key={index} data-region-index={index} className="region-mask-box" role="group"
        tabIndex={active ? 0 : -1} onKeyDown={e => key(e, index)}
        aria-label={'选区 ' + (index + 1) + '，方向键移动，按住 Shift 调整大小，Delete 移除'}
        style={{ left: x * 100 + '%', top: y * 100 + '%', width: w * 100 + '%', height: h * 100 + '%' }}>
        {multiple && <span aria-hidden>{index + 1}</span>}
        <button type="button" disabled={disabled} aria-label={'移除区域 ' + (index + 1)}
          onClick={() => onChange(regions.filter((_, i) => i !== index))}><CloseOutlined /></button>
        {active && <i data-resize aria-hidden />}
      </div>;
    })}
  </div>;
}

/** Crop the approved preview before adding an image layer, keeping HTML/SVG elsewhere editable. */
export async function cropRegion(url: string, rect: RegionRect) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement('canvas');
  const x = Math.round(rect.x * image.naturalWidth), y = Math.round(rect.y * image.naturalHeight);
  canvas.width = Math.max(1, Math.round((rect.x + rect.w) * image.naturalWidth) - x);
  canvas.height = Math.max(1, Math.round((rect.y + rect.h) * image.naturalHeight) - y);
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('无法裁剪预览，请重新打开页面。');
  ctx.drawImage(image, x, y, canvas.width, canvas.height, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/png');
}
