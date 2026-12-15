import { BookOutlined, FileImageOutlined, FolderOpenOutlined, PictureOutlined, ReadOutlined } from '@ant-design/icons';
import type { ApiData } from '../../api';
import LibraryBrowser, { type QuickActionCard } from './browser';

const RESOURCE_QUICK_ACTIONS: QuickActionCard[] = [
  { title: '上传教材 PDF', sub: '深度解析章节与原书插图', href: '/eduslide', bg: 'var(--ac-pastel-cream)', badge: { text: '热门', tone: 'hot' }, icon: <BookOutlined /> },
  { title: '素材图库', sub: '浏览与上传课件配图素材', href: '/image-gallery', bg: 'var(--ac-pastel-indigo)', icon: <PictureOutlined /> },
  { title: '项目资料', sub: '参考文档、网页摘录与源码', href: '/project-sources', bg: 'var(--ac-pastel-mint)', icon: <ReadOutlined /> },
  { title: '导出文件', sub: '已导出的 PPTX / PDF / 音视频', href: '/exports', bg: 'var(--ac-pastel-sky)', icon: <FolderOpenOutlined /> },
  { title: '企业模板包', sub: '导入与管理成套母版规范', href: '/template-packages', bg: 'var(--ac-pastel-violet)', icon: <FileImageOutlined /> },
];

export default function TextbooksLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="textbooks"
      titleOverride="教材与资料"
      pageSize={data.pageSize || 12}
      action="上传教材"
      href="/eduslide"
      empty="还没有上传 PDF 教材，点击上方「上传教材 PDF」开始拆章备课"
      statuses={['draft', 'completed', 'in_progress', 'failed', 'interrupted', 'cancelled']}
      quickActions={RESOURCE_QUICK_ACTIONS}
    />
  );
}
