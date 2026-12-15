import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function ImportsLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="imports"
      bannerBg={YUNZHI_BG.moduleTemplates}
      bannerIcon={YUNZHI_ICONS.actExportPptx}
      bannerDescription="保留原有版面与演讲者备注的本地导入 PPTX 课件，可直接配音制片或在线分享。"
      pageSize={data.pageSize || 12}
      action="导入 PPTX"
      href="/create/pptx"
      empty="还没有导入的 PPTX 课件"
      statuses={['completed', 'archived']}
    />
  );
}
