import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function AllLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="all"
      bannerBg={YUNZHI_BG.modulePpt}
      bannerVivid
      bannerIcon={YUNZHI_ICONS.navWorkspace}
      bannerDescription="一站式浏览所有矢量课件、2K 视觉画册、讲解视频与教材资料作品。"
      pageSize={data.pageSize || 12}
      action="新建作品"
      href="/create"
      empty="还没有作品"
    />
  );
}
