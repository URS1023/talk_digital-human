import type { ApiData } from '../../api';
import LibraryBrowser from './browser';

export default function LessonsLibrary({ data }: { data: ApiData }) {
  return <LibraryBrowser collection="lessons" pageSize={data.pageSize || 12}
    action="从教材备课" href="/eduslide" empty="尚未从教材生成课件"
    statuses={['completed', 'archived']} />;
}
