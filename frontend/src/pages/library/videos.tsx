import type { ApiData } from '../../api';
import { YUNZHI_BG, YUNZHI_ICONS } from '../../components/yunzhi-assets';
import LibraryBrowser, { type QuickActionCard } from './browser';

const VIDEO_QUICK_ACTIONS: QuickActionCard[] = [
  { title: '课件转数字人视频', sub: '2D 极速 / 真人绿幕 + 智能指针', href: '/video-studio', bg: 'var(--ac-pastel-azure)', badge: { text: '推荐', tone: 'indigo' }, vectorIcon: YUNZHI_ICONS.modPptVideo },
  { title: '导入 PPTX 配讲解', sub: '保留原页与备注一键制片', href: '/create/pptx', bg: 'var(--ac-pastel-sky)', vectorIcon: YUNZHI_ICONS.actExportPptx },
  { title: '数字人形象库', sub: '挑选演播室绿幕与照片形象', href: '/avatars', bg: 'var(--ac-pastel-violet)', vectorIcon: YUNZHI_ICONS.navAvatars },
  { title: '音色工坊', sub: '试听 Qwen3 / MiMo 与自定义音色', href: '/voices', bg: 'var(--ac-pastel-cream)', vectorIcon: YUNZHI_ICONS.navVoices },
];

export default function VideosLibrary({ data }: { data: ApiData }) {
  return (
    <LibraryBrowser
      collection="videos"
      titleOverride="我的视频"
      bannerBg={YUNZHI_BG.moduleVideo}
      bannerVivid
      bannerIcon={YUNZHI_ICONS.navVideos}
      bannerDescription="查看 2D 极速与真人数字人讲解视频合成进度与成片，一键播放、下载或分发课程双链。"
      pageSize={data.pageSize || 12}
      action="制作新视频"
      href="/video-studio"
      empty="还没有制作过讲解视频，去视频制片台生成第一部成片吧"
      statuses={['in_progress', 'completed', 'failed', 'cancelled', 'interrupted']}
      quickActions={VIDEO_QUICK_ACTIONS}
    />
  );
}
