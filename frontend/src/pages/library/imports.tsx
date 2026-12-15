import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function ImportsLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="imports" pageSize={data.pageSize || 12}
    action="导入 PPTX" href="/create/pptx" empty="还没有导入的 PPTX 课件"
    statuses={['completed', 'archived']} />;
}
