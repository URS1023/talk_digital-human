import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function CoursewareLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="courseware" pageSize={data.pageSize || 12}
    action="创建课件" href="/create" empty="还没有从主题或文档创建的课件"
    statuses={['completed', 'in_progress', 'draft', 'archived', 'failed']} />;
}
