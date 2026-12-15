import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function AllLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="all" pageSize={data.pageSize || 12}
    action="新建作品" href="/create" empty="还没有作品" />;
}
