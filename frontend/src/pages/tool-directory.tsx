import { ArrowRightOutlined, AudioOutlined, FileImageOutlined, FolderOpenOutlined, IdcardOutlined, LayoutOutlined, PictureOutlined, ReadOutlined, TeamOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import './dashboard.css';

const presenters = [
  { title: '数字人形象', note: '查看形象与动作预览', path: '/avatars', icon: TeamOutlined },
  { title: '音色库', note: '试听讲解声音', path: '/voices', icon: AudioOutlined },
  { title: '我的定制', note: '管理专属形象与声音', path: '/my-customizations', icon: IdcardOutlined },
];
const resources = [
  { title: '课件模板', note: '管理可复用的版式', path: '/global-master-templates', icon: LayoutOutlined },
  { title: '模板包', note: '导入、维护整套模板', path: '/template-packages', icon: FileImageOutlined },
  { title: '素材图库', note: '查找或上传插图', path: '/image-gallery', icon: PictureOutlined },
  { title: '项目资料', note: '管理课件的参考文档与网页', path: '/project-sources', icon: ReadOutlined },
  { title: '导出文件', note: '查看已保存的文稿与音视频', path: '/exports', icon: FolderOpenOutlined },
];

export default function ToolDirectory({ data }: { data: ApiData }) {
  const people = data.page === 'presenters';
  return <div className="cw-hub">
    <h1>{people ? '数字人与声音' : '设计与资料'}</h1>
    <nav className="cw-destinations" aria-label="选择工具">
      {(people ? presenters : resources).map(({ path, title, note, icon: Icon }) => <a key={path} href={path}>
        <span className="cw-destination-icon"><Icon aria-hidden /></span>
        <div><strong>{title}</strong><span>{note}</span></div><ArrowRightOutlined aria-hidden />
      </a>)}
    </nav>
  </div>;
}
