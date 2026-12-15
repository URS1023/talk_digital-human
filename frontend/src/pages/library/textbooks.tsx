import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function TextbooksLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="textbooks" pageSize={data.pageSize || 12}
    action="上传教材" href="/eduslide" empty="还没有上传教材"
    statuses={['draft', 'completed', 'in_progress', 'failed', 'interrupted', 'cancelled']} />;
}
