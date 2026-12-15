import type { MouseEvent } from 'react';
import { Button, Checkbox, Tag, Tooltip, type MenuProps } from 'antd';
import {
  PlayCircleOutlined,
  PushpinFilled,
  PushpinOutlined,
  ShareAltOutlined,
  StarFilled,
  StarOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { ProjectCover, ProjectStatus, projectDestination, type Project } from '../../components/projects';
import { MoreMenu } from '../../components/more-menu';
import type { openImageDeck } from '../../components/courseware/import-pptx';

export interface Asset extends Project {
  source_kind?: string; source_id?: string;
  plan_href?: string; job_href?: string; retry_href?: string; recoverable_lesson?: number;
  pending_registration?: number; job_unavailable?: boolean;
  id: string; kind: 'landppt' | 'banana' | 'video' | 'textbook'; href: string; updated_at: number; folder: string;
  pages?: number; chapters?: number; ready_pages?: number; page_count?: number; finished?: number; total?: number; video_url?: string;
}
export const assetKey = (item: Asset) => item.kind + ':' + item.id;
export const extraStatuses: Record<string, string> = { failed: '失败', cancelled: '已取消', interrupted: '已中断' };
type MenuItems = NonNullable<MenuProps['items']>;
type CardProps = {
  item: Asset; cards: boolean; checked: boolean; saving: boolean; opening: string;
  toggle: (value: boolean) => void;
  organize: (fields: Record<string, boolean>) => void;
  projectMenu: (project: Project) => MenuProps['items'];
  openImage: (id: string, target: Parameters<typeof openImageDeck>[1]) => void;
};

function badgeText(row: Asset): string {
  if (row.kind === 'video') return '讲解视频';
  if (row.kind === 'textbook') return '教材原书';
  if (row.kind === 'banana' || row.source_kind === 'banana') return '2K 视觉';
  if (row.source_kind === 'textbook') return '教材课件';
  if (row.source_kind === 'pptx') return '导入 PPTX';
  return '矢量课件';
}

function details(row: Asset) {
  switch (row.kind) {
    case 'textbook': {
      if (row.job_unavailable) return '最新生成记录暂时不可用 · 可继续编排课次';
      if (row.job_href && row.href === row.job_href) {
        const completed = '已生成 ' + row.finished + ' / ' + row.total + ' 课';
        if (row.pending_registration) return completed + ' · ' + row.pending_registration + ' 课待入库';
        if (row.recoverable_lesson) return completed + ' · 第 ' + row.recoverable_lesson + ' 课可恢复';
        return completed + ' · 教材 ' + row.pages + ' 页';
      }
      return '教材 · ' + row.pages + ' 页 · ' + row.chapters + ' 章节或课次';
    }
    case 'banana': return '已出图 ' + row.ready_pages + ' / ' + row.page_count + ' 页';
    case 'video': return '已合成 ' + row.finished + ' / ' + row.total + ' 页';
    default: {
      const context = row.topic !== row.title && row.topic ? row.topic : row.page_count ? row.page_count + ' 页' : '';
      return context || '可编辑课件';
    }
  }
}

function bookAction(row: Asset) {
  if (!row.job_href || row.href !== row.job_href) {
    if (row.status === 'in_progress') return '查看解析进度';
    if (!row.job_unavailable && (row.status === 'failed' || row.status === 'interrupted')) return '检查教材解析';
    return '编排课次';
  }
  if (row.status === 'in_progress') return '查看生成进度';
  if (row.recoverable_lesson) return '查看恢复方案';
  if (row.pending_registration) return '查看待入库课件';
  return '查看生成记录';
}

export function AssetCard({ item, cards, checked, saving, opening, toggle, organize, projectMenu, openImage }: CardProps) {
  const project = { ...item, project_id: item.id };
  const encoded = encodeURIComponent(item.id);
  const deck = item.kind === 'landppt' && item.status === 'completed';
  const completeImage = item.kind === 'banana' && item.status === 'completed' && !!item.ready_pages && item.ready_pages === item.page_count;
  const href = item.kind === 'landppt' ? projectDestination(project) : item.href;
  const primary = deck || completeImage ? '编辑课件' : item.kind === 'banana' ? '继续制作' : item.kind === 'video' ?
    (item.video_url ? '播放 / 查看' : '查看任务') : item.kind === 'textbook' ? bookAction(item) : item.status === 'in_progress' ? '查看进度' : '打开课件';

  const open = (event: MouseEvent<HTMLElement>) => {
    if (!completeImage || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    if (!opening) openImage(item.id, 'edit_url');
  };

  const items: MenuItems = [];
  if (item.kind === 'textbook') {
    if (item.plan_href && item.plan_href !== href) items.push({ key: 'plan', label: <a href={item.plan_href}>编排课次</a> });
    if (item.job_href && item.job_href !== href) items.push({ key: 'history', label: <a href={item.job_href}>查看生成记录</a> });
    if (item.retry_href && item.total) items.push({ key: 'retry', label: <a href={item.retry_href}>核对剩余 {item.total - (item.finished || 0)} 课</a> });
  }
  if (deck || completeImage) {
    const video = '/video-studio?source=landppt&project=' + encoded;
    items.push({
      key: 'video',
      icon: <VideoCameraOutlined aria-hidden />,
      label: deck ? <a href={video}>制作视频</a> : '制作视频',
      onClick: completeImage ? () => openImage(item.id, 'video_url') : undefined,
    });
  }
  if (item.video_url) {
    items.push({ key: 'play', icon: <PlayCircleOutlined aria-hidden />, label: <a href={item.video_url} target="_blank" rel="noopener">播放视频</a> });
  }
  if (deck || completeImage || item.video_url) {
    items.push({
      key: 'publish',
      icon: <ShareAltOutlined aria-hidden />,
      label: completeImage ? '发布与分享' : <a href={'/distribution?kind=' + item.kind + '&id=' + encoded}>发布与分享</a>,
      onClick: completeImage ? () => openImage(item.id, 'publish_url') : undefined,
    });
  }
  if (items.length) items.push({ type: 'divider' });
  if (item.kind === 'landppt') items.push(...(projectMenu(project) || []));
  else {
    items.push(
      {
        key: 'favorite',
        icon: item.is_favorite ? <StarFilled aria-hidden /> : <StarOutlined aria-hidden />,
        label: item.is_favorite ? '取消收藏' : '收藏',
        onClick: () => organize({ is_favorite: !item.is_favorite }),
      },
      {
        key: 'pin',
        icon: item.is_pinned ? <PushpinFilled aria-hidden /> : <PushpinOutlined aria-hidden />,
        label: item.is_pinned ? '取消置顶' : '置顶',
        onClick: () => organize({ is_pinned: !item.is_pinned }),
      },
    );
  }

  const projectSaving = items.some(option => option && 'disabled' in option && option.disabled);
  const description = [details(item), item.folder].filter(Boolean).join(' · ');
  const videoRunning = item.kind === 'video' && item.status === 'in_progress';
  const videoPct = item.total ? Math.round(((item.finished || 0) / item.total) * 100) : 15;

  return (
    <article className={'cw-asset ac-media-card project-library-card' + (checked ? ' cw-asset-selected' : '')}>
      {cards && (
        <div className="cw-asset-thumb-wrap">
          <a className="project-cover-link" href={href} onClick={open} aria-label={'打开项目 ' + item.title}>
            <ProjectCover project={project} />
          </a>
          <div className="ac-media-badges">
            <span className="ac-chip-glass">{badgeText(item)}</span>
          </div>
          {videoRunning && (
            <div className="ac-stream-bar">
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>正在合成 1080p 视频…</span>
                <span>{videoPct}%</span>
              </div>
              <div className="ac-stream-track">
                <div className="ac-stream-fill" style={{ width: `${Math.max(15, videoPct)}%` }} />
              </div>
            </div>
          )}
        </div>
      )}

      <div className="cw-info">
        <div className="cw-title">
          <Checkbox
            aria-label={'选择 ' + item.title}
            checked={checked}
            disabled={saving}
            onChange={event => toggle(event.target.checked)}
          />
          <a className="project-title" title={item.title} href={href} onClick={open}>{item.title}</a>
          {item.is_pinned && <Tooltip title="已置顶"><PushpinFilled aria-label="已置顶" /></Tooltip>}
          {item.is_favorite && <Tooltip title="已收藏"><StarFilled aria-label="已收藏" /></Tooltip>}
        </div>
        <div className="cw-detail subtle" title={description}>{description}</div>
        <div className="cw-status">
          {extraStatuses[item.status] ? (
            <Tag color="warning" style={{ margin: 0 }}>{extraStatuses[item.status]}</Tag>
          ) : (
            <ProjectStatus project={project} />
          )}
          <time className="subtle">{new Date(item.updated_at * 1000).toLocaleDateString()}</time>
        </div>
      </div>

      <div className="cw-actions">
        <Button
          size="small"
          type="link"
          href={href}
          onClick={open}
          loading={completeImage && opening === item.id}
          disabled={completeImage && !!opening}
        >
          {primary}
        </Button>
        <MoreMenu label={item.title + ' 更多操作'} type="text" items={items} disabled={saving || projectSaving || !!opening} />
      </div>
    </article>
  );
}
