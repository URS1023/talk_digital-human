import { lazy, Suspense } from 'react';
import { Button } from 'antd';
import { ArrowRightOutlined, BookOutlined, FilePptOutlined, FileTextOutlined, PictureOutlined, RocketOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import '../components/ambient-wizard.css';
import './creation/creation.css';

const TopicPage = lazy(() => import('./creation/topic'));
const DocumentPage = lazy(() => import('./creation/document'));
const ImagePage = lazy(() => import('./creation/image'));
const UploadPage = lazy(() => import('./creation/pptx'));

const choices = [
  { key: 'topic', title: '从主题创建', description: '给出主题和教学目标，生成大纲与可编辑页面。', Icon: RocketOutlined, href: '/create/topic', Page: TopicPage },
  { key: 'document', title: '导入文档', description: '从 Word、PDF、文本或网页中提取内容，重新编排。', Icon: FileTextOutlined, href: '/create/document', Page: DocumentPage },
  { key: 'image2k', title: '创建视觉课件', description: '确认逐页内容和画面风格后，生成 2K 图片页。', Icon: PictureOutlined, href: '/create/image2k', Page: ImagePage },
  { key: 'textbook', title: '教材拆章', description: '根据 PDF 章节或页码划分课次，保留原书插图。', Icon: BookOutlined, href: '/eduslide' },
  { key: 'pptx', title: '导入已有 PPTX', description: '保留原页和备注讲稿，继续编辑或制作讲解视频。', Icon: FilePptOutlined, href: '/create/pptx', Page: UploadPage },
];

export default function CreateProject({ data }: { data: ApiData }) {
  const choice = choices.find(item => item.key === data.creationMode);
  const Page = choice?.Page;
  return <div className="create-project-page ac-wizard-wrap">
    <div className="ac-ambient-bg" aria-hidden="true">
      <div className="ac-ambient-blob ac-ambient-blob--blue" />
      <div className="ac-ambient-blob ac-ambient-blob--pink" />
    </div>
    <div className="page-heading ac-wizard-hero">
      <div>
        <h1>{choice?.title || '创建课件'}</h1>
        <p>{choice?.description || '选择手头的内容，开始一份新课件。'}</p>
      </div>
      {Page && <Button href="/create">更换创建方式</Button>}
    </div>
    {Page ? <Suspense fallback={<p role="status">正在加载…</p>}><Page data={data} /></Suspense> :
      <div className="creation-options" aria-label="选择创建方式">
        {choices.map(({ key, title, description, Icon, href }) =>
          <a className="creation-option" href={href} key={key}>
            <span className="creation-icon"><Icon aria-hidden /></span>
            <span><strong>{title}</strong><span>{description}</span></span>
            <ArrowRightOutlined aria-hidden />
          </a>)}
      </div>}
  </div>;
}
