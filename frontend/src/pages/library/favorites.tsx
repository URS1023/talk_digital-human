import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function FavoritesLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="favorites" pageSize={data.pageSize || 12}
    action="浏览全部作品" href="/library/all" empty="还没有收藏的作品" />;
}
