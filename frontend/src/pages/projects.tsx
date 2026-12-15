import type { ApiData } from '../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../components/yunzhi-assets';
import LibraryBrowser, { type QuickActionCard, type SubFilterOption } from './library/browser';

const PPT_QUICK_ACTIONS: QuickActionCard[] = [
  { title: 'AI 生成 PPT', sub: '输入主题生成矢量大纲', href: '/create/topic', bg: 'var(--ac-pastel-indigo)', vectorIcon: YUNZHI_ICONS.wizSmart },
  { title: '2K 视觉生图', sub: '高清整页 · 框选重绘', href: '/create/image2k', bg: 'var(--ac-pastel-violet)', badge: { text: '上新', tone: 'new' }, vectorIcon: YUNZHI_ICONS.mod2kRedraw },
  { title: '教材 PDF 拆章', sub: '保留原书插图分课', href: '/eduslide', bg: 'var(--ac-pastel-cream)', badge: { text: '热门', tone: 'hot' }, vectorIcon: YUNZHI_ICONS.modChapterSplit },
  { title: '导入文档生成', sub: 'Word / PDF / Markdown', href: '/create/document', bg: 'var(--ac-pastel-mint)', vectorIcon: YUNZHI_ICONS.wizUpload },
  { title: '导入已有 PPTX', sub: '保留原页与演讲备注', href: '/create/pptx', bg: 'var(--ac-pastel-sky)', vectorIcon: YUNZHI_ICONS.actExportPptx },
];

const PPT_SUB_FILTERS: SubFilterOption[] = [
  { collection: 'decks', label: '全部课件', countKey: 'decks' },
  { collection: 'courseware', label: '矢量课件', countKey: 'vector' },
  { collection: 'images', label: '2K 视觉', countKey: 'banana' },
  { collection: 'lessons', label: '教材课件', countKey: 'lessons' },
  { collection: 'imports', label: '导入 PPTX', countKey: 'imports' },
  { collection: 'favorites', label: '我的收藏', countKey: 'favorites' },
];

export default function Projects({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="decks"
      titleOverride="我的课件"
      bannerBg={YUNZHI_BG.modulePpt}
      bannerVivid
      bannerIcon={YUNZHI_ICONS.navDecks}
      bannerDescription="统一管理矢量课件、2K 视觉原稿、教材分课与导入 PPTX 作品，随时进入 AI 编辑、数字人制片与分享。"
      pageSize={data.pageSize || 12}
      action="新建课件"
      href="/create"
      empty="还没有创建任何课件，点击上方快捷入口开始吧"
      statuses={['completed', 'in_progress', 'draft', 'archived', 'failed']}
      quickActions={PPT_QUICK_ACTIONS}
      subFilters={PPT_SUB_FILTERS}
    />
  );
}
