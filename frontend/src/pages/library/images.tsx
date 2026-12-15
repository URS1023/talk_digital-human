import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function ImagesLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="images"
      bannerBg={YUNZHI_BG.moduleImage2k}
      bannerIcon={YUNZHI_ICONS.mod2kRedraw}
      bannerDescription="采用 2K 整页直出与局部框选重绘生成的艺术级视觉课件，可一键转入主编辑器配音制片。"
      pageSize={data.pageSize || 12}
      action="新建图像课件"
      href="/create/image2k"
      empty="还没有 2K 图像课件"
      statuses={['completed', 'in_progress', 'draft', 'failed']}
    />
  );
}
