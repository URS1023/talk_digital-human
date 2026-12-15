import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function FavoritesLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="favorites"
      bannerBg={YUNZHI_BG.moduleCustom}
      bannerIcon={YUNZHI_ICONS.modFavorite}
      bannerDescription="快速访问你标记收藏的精选课件、视觉画册、讲解视频与参考教材。"
      pageSize={data.pageSize || 12}
      action="浏览全部作品"
      href="/library/all"
      empty="还没有收藏的作品"
    />
  );
}
