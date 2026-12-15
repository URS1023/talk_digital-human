import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function CoursewareLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="courseware"
      bannerBg={YUNZHI_BG.modulePpt}
      bannerVivid
      bannerIcon={YUNZHI_ICONS.wizSmart}
      bannerDescription="由主题、大纲或参考文档生成的原生可编辑矢量课件，支持 AI 逐页改写与模板切换。"
      pageSize={data.pageSize || 12}
      action="创建课件"
      href="/create"
      empty="还没有从主题或文档创建的课件"
      statuses={['completed', 'in_progress', 'draft', 'archived', 'failed']}
    />
  );
}
