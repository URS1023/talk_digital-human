import { lazy, Suspense } from 'react';
import { Button } from 'antd';
import { ArrowRightOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import { YUNZHI_ASSETS } from '../components/yunzhi-assets';
import '../components/ambient-wizard.css';
import './creation/creation.css';

const TopicPage = lazy(() => import('./creation/topic'));
const DocumentPage = lazy(() => import('./creation/document'));
const ImagePage = lazy(() => import('./creation/image'));
const UploadPage = lazy(() => import('./creation/pptx'));

type CreationChoice = {
  key: string;
  title: string;
  description: string;
  badge?: { text: string; tone: 'new' | 'hot' | 'indigo' };
  accent: string;
  image: string;
  href: string;
  Page?: typeof TopicPage;
};

const choices: CreationChoice[] = [
  {
    key: 'topic',
    title: '主题一键生成',
    description: '输入主题、受众与教学目标，AI 自动规划大纲并生成可编辑矢量课件。',
    accent: 'var(--ac-pastel-indigo)',
    image: YUNZHI_ASSETS.modeTopic,
    href: '/create/topic',
    Page: TopicPage,
  },
  {
    key: 'image2k',
    title: '2K 视觉生图 PPT',
    description: '先确认逐页结构与多套视觉风格预设，再生成高清整页图片，支持局部重绘。',
    badge: { text: '上新', tone: 'new' },
    accent: 'var(--ac-pastel-violet)',
    image: YUNZHI_ASSETS.modeImage2k,
    href: '/create/image2k',
    Page: ImagePage,
  },
  {
    key: 'textbook',
    title: '教材 PDF 深度拆章',
    description: '自动识别长教材章节并裁剪保留原书高清插图，按课次批量备课并登记主课件。',
    badge: { text: '热门', tone: 'hot' },
    accent: 'var(--ac-pastel-cream)',
    image: YUNZHI_ASSETS.modeTextbook,
    href: '/eduslide',
  },
  {
    key: 'document',
    title: '导入文档 / 文本',
    description: '上传 Word、PDF、Markdown 或粘贴长文与网页资料，智能提炼页面内容。',
    accent: 'var(--ac-pastel-mint)',
    image: YUNZHI_ASSETS.modeDocument,
    href: '/create/document',
    Page: DocumentPage,
  },
  {
    key: 'pptx',
    title: '导入已有 PPTX',
    description: '保留原始可见页画面与演讲者备注讲稿，自动跳过隐藏页，继续精修或配音制片。',
    accent: 'var(--ac-pastel-sky)',
    image: YUNZHI_ASSETS.modePptx,
    href: '/create/pptx',
    Page: UploadPage,
  },
  {
    key: 'video',
    title: 'PPT 转数字人视频',
    description: '直接选择已有课件或自由口播，双轨切换极速 2D / 真人绿幕并叠加智能指针。',
    badge: { text: '双轨', tone: 'indigo' },
    accent: 'var(--ac-pastel-azure)',
    image: YUNZHI_ASSETS.modeVideo,
    href: '/video-studio',
  },
];

export default function CreateProject({ data }: { data: ApiData }) {
  const choice = choices.find(item => item.key === data.creationMode);
  const Page = choice?.Page;

  return (
    <div className="create-project-page ac-wizard-wrap">
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>

      <div className="page-heading ac-wizard-hero">
        <div>
          <h1>{choice?.title || '选择创作方式'}</h1>
          <p>{choice?.description || '根据手头素材选择对应引擎，每项任务都在独立纯净向导中完成。'}</p>
        </div>
        {Page ? (
          <Button size="large" href="/create">更换创作方式</Button>
        ) : (
          <Button size="large" href="/projects">查看我的课件</Button>
        )}
      </div>

      {Page ? (
        <Suspense fallback={<p role="status">正在加载创作工作台…</p>}>
          <Page data={data} />
        </Suspense>
      ) : (
        <>
          <div className="ac-guide-bubble">
            <span className="ac-guide-bubble__dot" aria-hidden="true" />
            <span>请选择一项创作引擎，我将在独立配置向导中带你快速成稿并直达 AI 编辑器。</span>
          </div>
          <div className="creation-options ac-stagger" aria-label="选择创建方式">
            {choices.map(({ key, title, description, badge, accent, image, href }) => (
              <a className="creation-option" href={href} key={key}>
                <div className="creation-option__cover" style={{ background: accent }}>
                  <img className="creation-option__img ac-3d-icon ac-3d-icon--lg" src={image} alt="" loading="lazy" />
                  {badge && <span className={`ac-badge ac-badge--${badge.tone}`}>{badge.text}</span>}
                </div>
                <div className="creation-option__body">
                  <div className="creation-option__title-row">
                    <strong>{title}</strong>
                  </div>
                  <p className="creation-option__desc">{description}</p>
                  <div className="creation-option__cta">
                    <span>立即创作</span>
                    <ArrowRightOutlined aria-hidden />
                  </div>
                </div>
              </a>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
