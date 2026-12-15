export const collections = {
  decks: { title: '我的课件', filter: 'decks', description: '全部 PPT 课件（矢量、2K 视觉、教材课件、导入 PPTX）' },
  courseware: { title: '常规课件', filter: 'vector', description: '从主题或文档创建的矢量课件' },
  images: { title: '2K 图像课件', filter: 'banana', description: '正在绘制的原稿和已完成的图像课件' },
  imports: { title: '导入课件', filter: 'imports', description: '从本地 PPTX 导入的课件' },
  lessons: { title: '教材课件', filter: 'lessons', description: '由教材按课次生成的课件' },
  textbooks: { title: '教材与资料', filter: 'textbooks', description: '查看原书、拆分章节、编排课次与管理资料' },
  videos: { title: '我的视频', filter: 'videos', description: '查看制作进度、重试任务或播放讲解成片' },
  favorites: { title: '我的收藏', filter: 'favorites', description: '按收藏快速查找常用作品' },
  all: { title: '全部作品', filter: 'all', description: '跨分类搜索、批量整理和移动文件夹' },
} as const;

export type Collection = keyof typeof collections;
export type Filters = { search: string; page: number; status: string; folder: string; sort: string };

export function readFilters(): Filters {
  const params = new URLSearchParams(location.search);
  const page = Number(params.get('page'));
  return {
    search: params.get('search')?.trim() || '',
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
    status: params.get('status') || '',
    folder: params.get('folder') || '',
    sort: params.get('sort') === 'updated' ? 'updated' : 'pinned',
  };
}

export function saveFilters(filters: Filters, view: 'cards' | 'list', collection?: Collection) {
  const url = new URL(location.href);
  if (collection) url.searchParams.set('collection', collection);
  const values = {
    ...filters,
    page: filters.page > 1 ? String(filters.page) : '',
    sort: filters.sort === 'pinned' ? '' : filters.sort,
    view: view === 'list' ? view : '',
  };
  Object.entries(values).forEach(([key, value]) => (value ? url.searchParams.set(key, value) : url.searchParams.delete(key)));
  history.replaceState(history.state, '', url);
}
