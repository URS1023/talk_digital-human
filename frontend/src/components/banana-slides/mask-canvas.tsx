import { useEffect, useRef, useState, type PointerEvent } from 'react';
import { Button, Space, Tag, Tooltip } from 'antd';
import {
  BorderOutlined,
  ClearOutlined,
  CloseOutlined,
  DeleteOutlined,
  FullscreenOutlined,
  LeftOutlined,
  RightOutlined,
} from '@ant-design/icons';
import type { BananaPageItem, MaskBBox } from './types';

interface MaskCanvasProps {
  imageUrl: string | null;
  title: string;
  aspectRatio: string;
  selectMode: boolean;
  onToggleSelectMode: (enabled: boolean) => void;
  bboxes: MaskBBox[];
  onChangeBBoxes: (next: MaskBBox[]) => void;
  busy?: boolean;
  onOpenFullscreen?: () => void;
}

export function MaskCanvas({
  imageUrl,
  title,
  aspectRatio,
  selectMode,
  onToggleSelectMode,
  bboxes,
  onChangeBBoxes,
  busy,
  onOpenFullscreen,
}: MaskCanvasProps) {
  const stageRef = useRef<HTMLDivElement>(null);
  const [draft, setDraft] = useState<MaskBBox | null>(null);
  const startPt = useRef<{ x: number; y: number } | null>(null);

  const toNormalized = (event: PointerEvent<HTMLDivElement>) => {
    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return { x: 0, y: 0 };
    const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
    return { x, y };
  };

  const handlePointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (!selectMode || !imageUrl || busy) return;
    if ((event.target as HTMLElement).closest('button')) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const pt = toNormalized(event);
    startPt.current = pt;
    setDraft({ x1: pt.x, y1: pt.y, x2: pt.x, y2: pt.y });
  };

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!startPt.current) return;
    const pt = toNormalized(event);
    setDraft({
      x1: Math.min(startPt.current.x, pt.x),
      y1: Math.min(startPt.current.y, pt.y),
      x2: Math.max(startPt.current.x, pt.x),
      y2: Math.max(startPt.current.y, pt.y),
    });
  };

  const handlePointerUp = () => {
    if (!startPt.current) return;
    if (draft && draft.x2 - draft.x1 >= 0.02 && draft.y2 - draft.y1 >= 0.02) {
      onChangeBBoxes([...bboxes, draft]);
    }
    startPt.current = null;
    setDraft(null);
  };

  const cssRatio = aspectRatio.replace(':', ' / ');

  return (
    <div className="banana-canvas-shell">
      <div className="banana-canvas-toolbar">
        <Space size={8} wrap>
          <Tooltip title="开启后可直接在幻灯片上拖拽红框，指定局部重绘或擦除区域">
            <Button
              size="small"
              type={selectMode ? 'primary' : 'default'}
              icon={<BorderOutlined />}
              disabled={!imageUrl || busy}
              onClick={() => onToggleSelectMode(!selectMode)}
            >
              {selectMode ? '框选模式：已开启（拖拽画框）' : '框选局部区域'}
            </Button>
          </Tooltip>
          {bboxes.length > 0 && (
            <>
              <Tag color="gold">已框选 {bboxes.length} 处区域</Tag>
              <Button
                size="small"
                icon={<ClearOutlined />}
                disabled={busy}
                onClick={() => onChangeBBoxes([])}
              >
                清空框选
              </Button>
            </>
          )}
        </Space>
        <Space size={8}>
          {imageUrl && onOpenFullscreen && (
            <Button size="small" icon={<FullscreenOutlined />} onClick={onOpenFullscreen}>
              全屏放映
            </Button>
          )}
        </Space>
      </div>

      <div
        ref={stageRef}
        className={`banana-canvas-stage${selectMode && imageUrl ? ' is-selecting' : ''}`}
        style={{ aspectRatio: cssRatio }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
      >
        {imageUrl ? (
          <>
            <img src={imageUrl} alt={title} draggable={false} className="banana-canvas-img" />
            {bboxes.map((box, idx) => (
              <div
                key={`${box.x1}-${box.y1}-${idx}`}
                className="banana-mask-box"
                style={{
                  left: `${box.x1 * 100}%`,
                  top: `${box.y1 * 100}%`,
                  width: `${(box.x2 - box.x1) * 100}%`,
                  height: `${(box.y2 - box.y1) * 100}%`,
                }}
              >
                <span className="banana-mask-badge">区域 {idx + 1}</span>
                <button
                  type="button"
                  className="banana-mask-remove"
                  aria-label={`移除区域 ${idx + 1}`}
                  onClick={() => onChangeBBoxes(bboxes.filter((_, i) => i !== idx))}
                >
                  <DeleteOutlined />
                </button>
              </div>
            ))}
            {draft && (
              <div
                className="banana-mask-box is-draft"
                style={{
                  left: `${draft.x1 * 100}%`,
                  top: `${draft.y1 * 100}%`,
                  width: `${(draft.x2 - draft.x1) * 100}%`,
                  height: `${(draft.y2 - draft.y1) * 100}%`,
                }}
              />
            )}
          </>
        ) : (
          <div className="banana-canvas-placeholder">
            <p className="banana-canvas-placeholder-title">{title || '尚未生成图片'}</p>
            <p className="banana-canvas-placeholder-sub">点击「生成本页」或「一键并发生成全部」由 GPT-Image 直接渲染整页幻灯片</p>
          </div>
        )}
      </div>
    </div>
  );
}

interface SlideshowOverlayProps {
  open: boolean;
  pages: BananaPageItem[];
  initialIndex: number;
  onClose: () => void;
}

export function SlideshowOverlay({ open, pages, initialIndex, onClose }: SlideshowOverlayProps) {
  const readyPages = pages.filter(p => Boolean(p.image_url));
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (!open) return;
    const targetPage = pages[initialIndex];
    const found = targetPage ? readyPages.findIndex(p => p.id === targetPage.id) : 0;
    setIndex(found >= 0 ? found : 0);
  }, [open, initialIndex]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      else if (event.key === 'ArrowRight' || event.key === ' ' || event.key === 'PageDown') {
        event.preventDefault();
        setIndex(prev => Math.min(readyPages.length - 1, prev + 1));
      } else if (event.key === 'ArrowLeft' || event.key === 'PageUp') {
        event.preventDefault();
        setIndex(prev => Math.max(0, prev - 1));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, readyPages.length, onClose]);

  if (!open || !readyPages.length) return null;
  const active = readyPages[Math.min(index, readyPages.length - 1)];

  return (
    <div className="banana-slideshow-overlay" role="dialog" aria-modal="true" aria-label="全屏放映">
      <div className="banana-slideshow-bar">
        <span className="banana-slideshow-counter">
          {index + 1} / {readyPages.length} · {active.title}
        </span>
        <Space>
          <Button
            size="small"
            icon={<LeftOutlined />}
            disabled={index <= 0}
            onClick={() => setIndex(i => Math.max(0, i - 1))}
          >
            上一页
          </Button>
          <Button
            size="small"
            icon={<RightOutlined />}
            disabled={index >= readyPages.length - 1}
            onClick={() => setIndex(i => Math.min(readyPages.length - 1, i + 1))}
          >
            下一页
          </Button>
          <Button size="small" icon={<CloseOutlined />} onClick={onClose}>
            退出 (ESC)
          </Button>
        </Space>
      </div>
      <div className="banana-slideshow-stage" onClick={() => setIndex(i => (i < readyPages.length - 1 ? i + 1 : i))}>
        <img src={active.image_url!} alt={active.title} />
      </div>
    </div>
  );
}
