import { ArrowRightOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import './dashboard.css';

const presenters = [
  { title: '数字人形象', note: '查看形象与动作预览', path: '/avatars', icon: YUNZHI_ICONS.navAvatars },
  { title: '音色库', note: '试听讲解声音', path: '/voices', icon: YUNZHI_ICONS.navVoices },
  { title: '我的定制', note: '管理专属形象与声音', path: '/my-customizations', icon: YUNZHI_ICONS.navCustom },
];
const resources = [
  { title: '课件模板', note: '管理可复用的版式', path: '/global-master-templates', icon: YUNZHI_ICONS.navTemplates },
  { title: '模板包', note: '导入、维护整套模板', path: '/template-packages', icon: YUNZHI_ICONS.wizPackage },
  { title: 'AI 生图台', note: '用文字或参考图绘制插图', path: '/image-studio', icon: YUNZHI_ICONS.actAiMagic },
  { title: '素材图库', note: '查找或上传插图', path: '/image-gallery', icon: YUNZHI_ICONS.modImageGallery },
  { title: '项目资料', note: '管理课件的参考文档与网页', path: '/project-sources', icon: YUNZHI_ICONS.modProjectSources },
  { title: '导出文件', note: '查看已保存的文稿与音视频', path: '/exports', icon: YUNZHI_ICONS.modExports },
];

export default function ToolDirectory({ data }: { data: ApiData }) {
  const people = data.page === 'presenters';
  return (
    <div className="cw-hub">
      <header
        className={`ac-module-banner${people ? ' is-vivid' : ''}`}
        style={{ backgroundImage: `url(${people ? YUNZHI_BG.moduleAvatar : YUNZHI_BG.moduleTemplates})` }}
      >
        <div className="ac-module-banner__lead">
          <div className="ac-module-banner__badge">
            <YunzhiIcon src={people ? YUNZHI_ICONS.navAvatars : YUNZHI_ICONS.navTemplates} size={38} />
          </div>
          <div className="ac-module-banner__copy">
            <h1>{people ? '数字人与声音' : '设计与资料'}</h1>
            <p>{people ? '挑选数字人演播形象、试听自然讲解音色并定制专属数字分身。' : '集中管理课件模板、企业模板包、本地图床、项目资料与导出归档。'}</p>
          </div>
        </div>
      </header>
      <nav className="cw-destinations ac-stagger" aria-label="选择工具">
        {(people ? presenters : resources).map(({ path, title, note, icon }) => (
          <a key={path} href={path}>
            <span className="cw-destination-icon"><YunzhiIcon src={icon} size={30} /></span>
            <div><strong>{title}</strong><span>{note}</span></div>
            <ArrowRightOutlined aria-hidden />
          </a>
        ))}
      </nav>
    </div>
  );
}
