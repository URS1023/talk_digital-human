import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function VideosLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="videos" pageSize={data.pageSize || 12}
    action="制作视频" href="/video-studio" empty="还没有制作过视频"
    statuses={['in_progress', 'completed', 'failed', 'cancelled', 'interrupted']} />;
}
