import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser from './browser';

export default function LessonsLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="lessons"
      bannerBg={YUNZHI_BG.moduleTextbook}
      bannerIcon={YUNZHI_ICONS.modChapterSplit}
      bannerDescription="从教材 PDF 自动拆章、保留原书插图并按课次编排生成的教学课件。"
      pageSize={data.pageSize || 12}
      action="从教材备课"
      href="/eduslide"
      empty="尚未从教材生成课件"
      statuses={['completed', 'archived']}
    />
  );
}
