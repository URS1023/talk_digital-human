import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function ImagesLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="images" pageSize={data.pageSize || 12}
    action="新建图像课件" href="/create/image2k" empty="还没有 2K 图像课件"
    statuses={['completed', 'in_progress', 'draft', 'failed']} />;
}
