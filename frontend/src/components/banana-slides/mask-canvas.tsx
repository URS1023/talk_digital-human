import { useEffect, useState } from 'react';
import { RegionMaskOverlay } from '../region-mask-overlay';
import { Button, Space, Tag, Tooltip } from 'antd';
import {
  BorderOutlined,
  ClearOutlined,
  CloseOutlined,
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
  const [loaded, setLoaded] = useState<{ url: string; ratio: number }>();
  const [w, h] = aspectRatio.split(':').map(Number);
  const ratio = loaded?.url === imageUrl && loaded ? loaded.ratio : (w / h || 16 / 9);

  return (
    <div className="banana-canvas-shell">
      <div className="banana-canvas-toolbar">
        <Space size={8} wrap>
          <Tooltip title="拖动框选，方向键移动选区，Shift 加方向键调整大小，Delete 删除">
            <Button
              size="small"
              type={selectMode ? 'primary' : 'default'}
              aria-pressed={selectMode}
              icon={<BorderOutlined />}
              disabled={!imageUrl || busy}
              onClick={() => onToggleSelectMode(!selectMode)}
            >
              {selectMode ? '结束框选' : '框选局部区域'}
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

      <div className="banana-canvas-stage" style={{
        aspectRatio: ratio, width: 'min(100%, max(180px, calc((100dvh - 295px) * ' + ratio + ')))',
      }}>
        {imageUrl ? (
          <>
            <img src={imageUrl} alt={title} draggable={false} className="banana-canvas-img"
              onLoad={e => setLoaded({ url: imageUrl, ratio: e.currentTarget.naturalWidth / e.currentTarget.naturalHeight })} />
            <RegionMaskOverlay key={imageUrl} enabled={selectMode} disabled={busy} multiple
              regions={bboxes} onChange={onChangeBBoxes} />
          </>
        ) : (
          <div className="banana-canvas-placeholder">
            <p className="banana-canvas-placeholder-title">{title || '尚未生成图片'}</p>
            <p className="banana-canvas-placeholder-sub">选择「生成本页」绘制这一页，也可以批量绘制尚未完成的页面。</p>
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
